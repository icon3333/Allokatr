"""Capital plans for Plan and Review. Allocate in cents; expose amounts in EUR."""
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction

VALID_MODES = ('existing-only', 'new-only', 'new-with-sells')


def _cents(value):
    return int((Decimal(str(value or 0)) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def _split(amount, weights):
    """Largest remainder, with stable input order breaking ties."""
    total = sum(weights)
    if not total or not amount:
        return [0] * len(weights)
    shares = [Fraction(amount * w, total) for w in weights]
    cents = [int(x) for x in shares]
    order = sorted(range(len(weights)), key=lambda i: shares[i] - cents[i], reverse=True)
    for i in order[:amount - sum(cents)]:
        cents[i] += 1
    return cents


def calculate_rebalancing(portfolios, mode, investment_amount):
    """Desired portfolio budgets before checking position-level feasibility."""
    active = [dict(p) for p in portfolios if (p.get('targetWeight') or 0) > 0]
    cash = 0 if mode == 'existing-only' else _cents(investment_amount)
    current = [_cents(p['currentValue']) for p in active]
    weights = [Fraction(str(p['targetWeight'])) for p in active]
    targets = _split(sum(current) + cash, weights)
    gaps = [target - value for target, value in zip(targets, current)]
    budgets = _split(cash, [max(0, gap) for gap in gaps]) if mode == 'new-only' else gaps
    total_weight = sum(weights)
    for p, weight, target, gap, budget in zip(active, weights, targets, gaps, budgets):
        p.update(targetValue=target / 100, discrepancy=gap / 100, action=budget / 100,
                 targetWeight=float(100 * weight / total_weight))
    return active


def _position_targets(portfolio, positions, budget):
    """Use frozen capped proportions, never normalize away an unfilled share."""
    if portfolio.get('zeroTarget'):
        return [0] * len(positions)
    builder = {item.get('companyName'): item.get('weight') or 0
               for item in portfolio.get('builderPositions') or []}
    basis = portfolio.get('targetAllocation_portfolio')
    constrained = any(p.get('targetValue') is not None for p in positions)
    weights = []
    for p in positions:
        weight = p.get('constrainedWeight')
        if weight is None:
            if basis and p.get('targetValue') is not None:
                # Snapshots captured before constrainedWeight was persisted.
                weight = p['targetValue'] / basis * 100
            elif basis is None and p.get('targetValue') is not None and budget:
                weight = p['targetValue'] * 10000 / budget
            else:
                weight = p.get('targetAllocation') or builder.get(p.get('name'), 0)
        weights.append(Fraction(str(max(0, weight))))

    total = sum(weights)
    if (constrained or 0 in weights) and total < 100:
        # Include the unused share in rounding, not in the buy candidates.
        weights.append(100 - total)
    targets = _split(budget, weights)
    for i, p in enumerate(positions):
        cap = p.get('capWeight')
        if cap is None and p.get('is_capped'):
            cap = weights[i]
        if cap is not None:
            targets[i] = min(targets[i], budget * Fraction(str(cap)) // 100)
    return targets[:len(positions)]


def _distribute(positions, amount, sign):
    shares = _split(amount, [abs(_cents(p['gap'])) for p in positions])
    for p, share in zip(positions, shares):
        p['action'] = sign * share / 100


def _summarize(detail):
    buys = sells = 0
    for sector in detail['sectors']:
        net = 0
        for p in sector['positions']:
            action = _cents(p['action'])
            buys += max(0, action)
            sells += max(0, -action)
            net += action
            p['valueAfter'] = (_cents(p['currentValue']) + action) / 100
            p['remainingGap'] = (_cents(p['gap']) - action) / 100
        sector['actionSum'] = net / 100
        sector['valueAfterSum'] = (_cents(sector['currentValue']) + net) / 100
    after = _cents(detail['totalCurrentValue']) + buys - sells
    detail.update(totalBuys=buys / 100, totalSells=sells / 100,
                  totalAction=(buys - sells) / 100, totalValueAfter=after / 100,
                  remainingGap=(_cents(detail['portfolioTargetValue']) - after) / 100)


def calculate_detailed_rebalancing(portfolio, portfolio_action_amount, mode):
    """Propose trades within this portfolio's signed transfer budget."""
    current = _cents(portfolio['currentValue'])
    transfer = _cents(portfolio_action_amount)
    budget = _cents(portfolio['targetValue']) if 'targetValue' in portfolio else current + transfer
    sectors = [dict(s, positions=[dict(p) for p in s.get('positions') or []])
               for s in portfolio.get('sectors') or []]
    positions = [p for s in sectors for p in s['positions']]
    targets = _position_targets(portfolio, positions, budget)
    for p, target in zip(positions, targets):
        value = _cents(p.get('currentValue'))
        p.update(currentValue=value / 100, calculatedTargetValue=target / 100,
                 targetValue=target / 100, gap=(target - value) / 100, action=0)
        if 'constrained_target_value' in p:
            p['constrained_target_value'] = target / 100
            p['unconstrained_target_value'] = budget * p['targetAllocation'] / 10000

    buys, sells = [], []
    for sector in sectors:
        rows = sector['positions']
        value = sum(_cents(p['currentValue']) for p in rows)
        target = sum(_cents(p['targetValue']) for p in rows)
        sector.update(currentValue=value / 100, calculatedTargetValue=target / 100,
                      targetValue=target / 100, targetAllocation=100 * target / budget if budget else 0)
        for p in rows:
            gap = p['gap']
            if portfolio.get('zeroTarget'):
                p['excludedReason'] = 'zero_target'
                p['gap'] = 0
            elif sector.get('isPlaceholder') or p.get('isPlaceholder'):
                p['excludedReason'] = 'placeholder_target'
            elif ('investment_type' in p and not p['investment_type']) or (
                    'identifier' in p and not p['identifier']):
                p['excludedReason'] = 'missing_position_data'
            elif (p.get('targetAllocation') == 0 or p.get('capWeight') == 0) and not p['targetValue']:
                p['excludedReason'] = 'zero_target'
            elif not gap:
                p['excludedReason'] = 'at_target'
            elif gap > 0 and target <= value:
                p['excludedReason'] = 'sector_above_target'
            elif gap < 0 and mode == 'new-only':
                p['excludedReason'] = 'at_or_above_target'
            else:
                (buys if gap > 0 else sells).append(p)

    buy = sum(_cents(p['gap']) for p in buys)
    sell = sum(-_cents(p['gap']) for p in sells)
    if mode == 'existing-only':
        sell = min(sell, max(0, buy - transfer))
    buy = min(buy, max(0, sell + transfer))
    _distribute(buys, buy, 1)
    _distribute(sells, sell, -1)
    detail = dict(sectors=sectors, totalCurrentValue=current / 100,
                  portfolioTargetValue=budget / 100,
                  unassignedTarget=(budget - sum(targets)) / 100,
                  shouldShowMissingPositions=any(s.get('isPlaceholder') for s in sectors))
    _summarize(detail)
    if portfolio.get('zeroTarget'):
        detail['remainingGap'] = 0
    return detail


def _exclude_trades(portfolio, trade_exclusion):
    detail = portfolio['detailed']
    for sector in detail['sectors']:
        for pos in sector['positions']:
            if not pos['action']:
                continue
            reason = trade_exclusion(portfolio['name'], pos)
            if reason:
                pos.update(excludedReason=reason, skippedAction=pos['action'], action=0)
    _summarize(detail)


def calculate_plan(portfolios, mode, investment_amount, *, trade_exclusion=None):
    """Reconcile transfers across portfolios after caps and exclusions."""
    # Round each holding once, so sector, portfolio and account totals agree.
    inputs = []
    for p in portfolios:
        value = sum(_cents(pos.get('currentValue')) for s in p['sectors'] for pos in s['positions'])
        inputs.append(dict(p, currentValue=value / 100))
    active = calculate_rebalancing(inputs, mode, investment_amount)
    inactive = [dict(p, targetValue=0, discrepancy=0, action=0, zeroTarget=True)
                for p in inputs if (p.get('targetWeight') or 0) <= 0]
    entries = active + inactive
    for p in entries:
        p['detailed'] = calculate_detailed_rebalancing(p, p['action'], mode)

    cash = 0 if mode == 'existing-only' else _cents(investment_amount)
    _balance_transfers(active, cash, match_sales=mode == 'existing-only')
    if trade_exclusion:
        # A draft needs a frozen unit price. Skipped buys leave cash; skipped
        # sales can no longer finance purchases elsewhere in the plan.
        for p in active:
            _exclude_trades(p, trade_exclusion)
        _balance_transfers(active, cash, match_sales=False)

    for p in entries:
        p['action'] = p['detailed']['totalAction']
        p['remainingGap'] = p['detailed']['remainingGap']
        p['sectors'] = p['detailed']['sectors']
    buys = sum(_cents(p['detailed']['totalBuys']) for p in active)
    sells = sum(_cents(p['detailed']['totalSells']) for p in active)
    current = sum(_cents(p['currentValue']) for p in active)
    summary = dict(totalCurrentValue=current / 100, totalBuys=buys / 100, totalSells=sells / 100,
                   totalValueAfter=(current + buys - sells) / 100, unallocated=(cash + sells - buys) / 100)
    return {'rebalanced': entries, 'summary': summary}


def _balance_transfers(active, cash, *, match_sales):
    net = sum(_cents(p['detailed']['totalAction']) for p in active)
    # A blocked transfer must not cause an unfunded buy or an unnecessary
    # existing-only sale. Preserve each portfolio's internally funded trades.
    if net > cash or (match_sales and net < 0):
        sign = 1 if net > cash else -1
        transfers = [max(0, sign * _cents(p['detailed']['totalAction'])) for p in active]
        for p, cut in zip(active, _split(abs(net - cash), transfers)):
            if not cut:
                continue
            detail = p['detailed']
            rows = [pos for s in detail['sectors'] for pos in s['positions'] if sign * pos['action'] > 0]
            _distribute(rows, sum(abs(_cents(pos['action'])) for pos in rows) - cut, sign)
            _summarize(detail)
