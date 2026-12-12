"""Pure snapshot identity, comparison, reconciliation, and recommendation logic."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.services.rebalance_service import (
    VALID_MODES,
    calculate_plan,
)


class ReviewValidationError(ValueError):
    """A review request is structurally valid JSON but invalid for the domain."""


class ReviewConflictError(RuntimeError):
    """A draft changed, completed, or became stale before the requested write."""


def _finite_number(value: Any, field: str, minimum: Optional[float] = None) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ReviewValidationError(f"{field} must be a valid number") from exc
    if not math.isfinite(result):
        raise ReviewValidationError(f"{field} must be a finite number")
    if minimum is not None and result < minimum:
        raise ReviewValidationError(f"{field} must be at least {minimum:g}")
    return result


def _normalized_identifier(item: Dict[str, Any]) -> str:
    identifier = item.get("override_identifier") or item.get("identifier") or ""
    return "".join(str(identifier).upper().split())


def _portfolio(item: Dict[str, Any]) -> str:
    return str(item.get("portfolio") or item.get("portfolio_name") or "").strip().casefold()


def stable_identity(item: Dict[str, Any], include_portfolio: bool = True) -> str:
    """Return the deterministic snapshot identity used for actions/fingerprints."""
    identifier = _normalized_identifier(item)
    if identifier:
        base = f"id:{identifier}"
    else:
        source = str(item.get("source") or "unknown").strip().lower()
        name = str(item.get("company") or item.get("name") or item.get("security") or "").strip().casefold()
        base = f"fallback:{source}:{name}"
    return f"{_portfolio(item)}|{base}" if include_portfolio else base


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def mutable_input_fingerprint(
    holdings: Iterable[Dict[str, Any]],
    targets: Any,
    rules: Any,
    cash: Any,
) -> str:
    """Hash mutable recommendation inputs while intentionally excluding prices/FX."""
    effective = [
        {
            "identity": stable_identity(item),
            "shares": float(item.get("effective_shares") or 0),
            "investment_type": item.get("investment_type"),
            "sector": item.get("sector"),
            "country": item.get("effective_country"),
            **({"custom_eur": item.get("current_value"), "custom_date": item.get("custom_value_date")}
               if item.get("value_source") == "custom" else {}),
        }
        for item in holdings
        if float(item.get("effective_shares") or 0) > 0
    ]
    effective.sort(key=lambda item: item["identity"])
    return _canonical_hash(
        {
            "holdings": effective,
            "targets": targets or [],
            "rules": rules or {},
            "cash": _finite_number(cash or 0, "cash", 0),
        }
    )


def _parse_time(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _age_days(value: Any, now: datetime) -> Optional[float]:
    parsed = _parse_time(value)
    if parsed is None:
        return None
    return max(0.0, (now - parsed).total_seconds() / 86400)


def valuation_timestamp(holding: Dict[str, Any]) -> Optional[str]:
    field = "custom_value_date" if holding.get("value_source") == "custom" else "last_updated"
    parsed = _parse_time(holding.get(field))
    return parsed.isoformat() if parsed else None


def evaluate_readiness(
    holdings: List[Dict[str, Any]],
    allocation_tree: Dict[str, Any],
    fx_provenance: Dict[str, Dict[str, Any]],
    now: Optional[datetime] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Derive actionable blockers and stale-data warnings from frozen inputs."""
    now = now or datetime.now(timezone.utc)
    blockers: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    positive = [h for h in holdings if float(h.get("effective_shares") or 0) > 0]

    if not positive:
        blockers.append({"code": "no_positive_holdings", "message": "No positive holdings"})
    if not any(
        float(portfolio.get("targetWeight") or 0) > 0
        for portfolio in allocation_tree.get("portfolios") or []
    ):
        blockers.append({"code": "no_usable_targets", "message": "No usable portfolio targets"})

    for holding in positive:
        name = holding.get("company") or holding.get("name") or "Unknown holding"
        if holding.get("value_source") == "none" or float(holding.get("current_value") or 0) <= 0:
            blockers.append(
                {"code": "missing_valuation", "holding": name, "message": f"{name} has no authoritative valuation"}
            )
            continue

        timestamp = valuation_timestamp(holding)
        age = _age_days(timestamp, now)
        if age is None:
            warnings.append(
                {"code": "unknown_price_age", "holding": name, "message": f"{name} has no valuation timestamp"}
            )
        elif age > 180:
            blockers.append(
                {"code": "expired_price", "holding": name, "age_days": round(age, 1), "message": f"{name}'s valuation is older than 180 days"}
            )
        elif age >= 90:
            warnings.append(
                {"code": "stale_price", "holding": name, "age_days": round(age, 1), "message": f"{name}'s valuation is at least 90 days old"}
            )

        if holding.get("value_source") == "custom":
            continue
        currency = str(holding.get("currency") or "EUR").upper()
        provenance = fx_provenance.get(currency) or {"source": "missing"}
        if currency != "EUR" and provenance.get("source") in ("missing", "approximate"):
            blockers.append(
                {
                    "code": "approximate_fx" if provenance.get("source") == "approximate" else "missing_fx",
                    "holding": name,
                    "currency": currency,
                    "message": f"{name} requires a non-authoritative {currency}/EUR rate",
                }
            )
        fx_age = _age_days(provenance.get("last_updated"), now)
        if currency != "EUR" and fx_age is not None:
            target = blockers if fx_age > 180 else warnings if fx_age >= 90 else None
            if target is not None:
                target.append(
                    {
                        "code": "expired_fx" if fx_age > 180 else "stale_fx",
                        "currency": currency,
                        "age_days": round(fx_age, 1),
                        "message": f"{currency}/EUR rate is {'older than 180' if fx_age > 180 else 'at least 90'} days old",
                    }
                )

    def dedupe(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        seen = set()
        result = []
        for item in items:
            key = (item.get("code"), item.get("holding"), item.get("currency"))
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    return {"blocking": dedupe(blockers), "warnings": dedupe(warnings)}


def calculate_breaches(
    holdings: List[Dict[str, Any]], rules: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Calculate invested-value concentration breaches and largest contributors."""
    positive = [h for h in holdings if float(h.get("current_value") or 0) > 0]
    total = sum(float(h.get("current_value") or 0) for h in positive)
    if total <= 0:
        return []

    breaches: List[Dict[str, Any]] = []

    def cap_for(item: Dict[str, Any]) -> Optional[float]:
        kind = str(item.get("investment_type") or "Stock").lower()
        key = "maxPerETF" if kind == "etf" else "maxPerCrypto" if kind == "crypto" else "maxPerStock"
        value = rules.get(key)
        return float(value) if value is not None else None

    for item in positive:
        cap = cap_for(item)
        percentage = float(item.get("current_value") or 0) / total * 100
        if cap is not None and percentage > cap:
            name = item.get("company") or item.get("name") or "Unknown"
            breaches.append(
                {
                    "key": f"position:{stable_identity(item)}",
                    "kind": "position",
                    "name": name,
                    "percentage": percentage,
                    "limit": cap,
                    "excess_percentage_points": percentage - cap,
                    "contributors": [{"name": name, "value": float(item.get("current_value") or 0)}],
                }
            )

    def grouped(kind: str, rule_key: str, field: str, fallback: str) -> None:
        raw_limit = rules.get(rule_key)
        if raw_limit is None:
            return
        limit = float(raw_limit)
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for item in positive:
            label = str(item.get(field) or fallback)
            groups.setdefault(label, []).append(item)
        for label, members in groups.items():
            value = sum(float(item.get("current_value") or 0) for item in members)
            percentage = value / total * 100
            if percentage <= limit:
                continue
            contributors = sorted(
                (
                    {
                        "name": item.get("company") or item.get("name") or "Unknown",
                        "value": float(item.get("current_value") or 0),
                    }
                    for item in members
                ),
                key=lambda item: (-item["value"], item["name"].casefold()),
            )
            breaches.append(
                {
                    "key": f"{kind}:{label.casefold()}",
                    "kind": kind,
                    "name": label,
                    "percentage": percentage,
                    "limit": limit,
                    "excess_percentage_points": percentage - limit,
                    "contributors": contributors,
                }
            )

    grouped("sector", "maxPerCategory", "sector", "Uncategorized")
    grouped("country", "maxPerCountry", "effective_country", "Unknown")
    breaches.sort(
        key=lambda item: (-item["excess_percentage_points"], item["name"].casefold())
    )
    return breaches


def _action_key(portfolio: str, identifier: str, security: str, side: str) -> str:
    security_key = identifier or security.casefold()
    return f"{portfolio.casefold()}|{security_key}|{side}"


def build_recommendations(
    allocation_tree: Dict[str, Any],
    mode: str,
    deployable_cash: Any,
    holdings: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Flatten the shared capital plan into executable review rows."""
    if mode not in VALID_MODES:
        raise ReviewValidationError(f"Invalid capital mode: {mode}")
    amount = _finite_number(deployable_cash, "deployable cash", 0)
    actions: List[Dict[str, Any]] = []
    gaps: List[Dict[str, Any]] = []
    prices = {
        stable_identity(item): item for item in (holdings or [])
    }

    def trade_exclusion(name, position):
        if not str(position.get("name") or "").strip():
            return "missing_security"
        identifier = _normalized_identifier(position)
        holding = prices.get(stable_identity({"portfolio": name, "identifier": identifier})) if identifier else None
        if holdings is not None and (
            not holding or float(holding.get("effective_shares") or 0) <= 0
            or float(holding.get("current_value") or 0) <= 0
        ):
            return "missing_executable_price"
        return None

    plan = calculate_plan(allocation_tree.get("portfolios") or [], mode, amount,
                          trade_exclusion=trade_exclusion)
    for portfolio in plan["rebalanced"]:
        if portfolio.get("zeroTarget"):
            continue
        name = str(portfolio.get("name") or "")
        detailed = portfolio["detailed"]
        if detailed["unassignedTarget"]:
            gaps.append({"portfolio": name, "reason": "unassigned_target",
                         "amount_eur": detailed["unassignedTarget"]})
        for sector in detailed.get("sectors") or []:
            for position in sector.get("positions") or []:
                reason = position.get("excludedReason")
                if reason in ("placeholder_target", "sector_above_target", "missing_position_data",
                              "missing_security", "missing_executable_price"):
                    gaps.append({"portfolio": name, "sector": sector.get("name"),
                                 "security": position.get("name"), "identifier": position.get("identifier"),
                                 "reason": reason, "amount_eur": position.get("skippedAction", position["gap"])})
                    continue
                action = float(position.get("action") or 0)
                if not action:
                    continue
                security = str(position.get("name") or "").strip()
                identifier = _normalized_identifier(position)
                side = "buy" if action > 0 else "sell"
                holding = prices.get(stable_identity({"portfolio": name, "identifier": identifier})) if identifier else None
                unit_price = None
                if holding and float(holding.get("effective_shares") or 0) > 0:
                    unit_price = float(holding.get("current_value") or 0) / float(holding["effective_shares"])
                amount_eur = abs(action)
                actions.append(
                    {
                        "key": _action_key(name, identifier, security, side),
                        "portfolio": name,
                        "security": security,
                        "identifier": identifier or None,
                        "side": side,
                        "amount_eur": amount_eur,
                        "estimated_units": amount_eur / unit_price if unit_price and unit_price > 0 else None,
                        "snapshot_price_eur": unit_price,
                        "snapshot_price_time": valuation_timestamp(holding) if holding else None,
                        "post_action_allocation": (
                            float(position.get("valueAfter") or 0)
                            / float(detailed.get("portfolioTargetValue") or 1)
                            * 100
                        ),
                        "decision": "undecided",
                        "note": "",
                    }
                )

    actions.sort(
        key=lambda item: (
            -item["amount_eur"],
            item["security"].casefold(),
            item["portfolio"].casefold(),
            item["side"],
        )
    )
    return {"mode": mode, "actions": actions, "unresolved_gaps": gaps,
            "unallocated": plan["summary"]["unallocated"]}


def preserve_decisions(
    actions: List[Dict[str, Any]], previous: Optional[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    previous_by_key = {
        item.get("key"): item for item in ((previous or {}).get("actions") or [])
    }
    result = []
    for item in actions:
        updated = dict(item)
        old = previous_by_key.get(item.get("key"))
        unchanged = (
            old
            and old.get("side") == item.get("side")
            and round(float(old.get("amount_eur") or 0), 2)
            == round(float(item.get("amount_eur") or 0), 2)
        )
        if unchanged:
            for field in ("decision", "adjusted_amount", "note"):
                if field in old:
                    updated[field] = old[field]
        else:
            updated.update({"decision": "undecided", "note": ""})
            updated.pop("adjusted_amount", None)
        result.append(updated)
    return result


def apply_action_decision(
    actions: List[Dict[str, Any]], change: Dict[str, Any]
) -> List[Dict[str, Any]]:
    key = change.get("key")
    decision = change.get("decision")
    if decision not in {"accepted", "deferred", "dismissed", "adjusted"}:
        raise ReviewValidationError("Invalid action decision")
    note = str(change.get("note") or "")
    if len(note) > 1000:
        raise ReviewValidationError("Action note is too long")
    found = False
    result = []
    for item in actions:
        updated = dict(item)
        if item.get("key") == key:
            found = True
            updated["decision"] = decision
            updated["note"] = note
            updated.pop("adjusted_amount", None)
            if decision == "adjusted":
                updated["adjusted_amount"] = _finite_number(
                    change.get("adjusted_amount"), "adjusted amount", 0
                )
        result.append(updated)
    if not found:
        raise ReviewValidationError("Unknown action key")
    return result


def _decision_amount(action: Dict[str, Any]) -> float:
    field = "adjusted_amount" if action["decision"] == "adjusted" else "amount_eur"
    return _finite_number(action.get(field), "action amount", 0)


def reconcile_cash(
    current_cash: Any, contribution: Any, actions: List[Dict[str, Any]],
    mode: str = "new-with-sells",
) -> Dict[str, float]:
    cash = _finite_number(current_cash or 0, "current cash", 0)
    extra = _finite_number(contribution or 0, "contribution", 0)
    buys = 0.0
    sales = 0.0
    for item in actions:
        if item.get("decision") not in {"accepted", "adjusted"}:
            continue
        amount = _decision_amount(item)
        if item.get("side") == "sell":
            sales += amount
        elif item.get("side") == "buy":
            buys += amount
    return {
        "current_cash": cash,
        "contribution": extra,
        "accepted_sales": sales,
        "accepted_buys": buys,
        "remaining_cash": (0 if mode == "existing-only" else cash + extra) + sales - buys,
    }


def reconcile_decisions(payload: Dict[str, Any]) -> None:
    """Rebuild funding and portfolio weights from frozen values and saved trades."""
    snapshot, inputs = payload["snapshot"], payload["inputs"]
    actions = payload["recommendations"]["actions"]
    mode = inputs["mode"]
    cash = reconcile_cash(snapshot["cash"], inputs["contribution"], actions, mode)
    if mode == "new-only" and cash["accepted_sales"]:
        raise ReviewValidationError("New-only mode does not allow sales")
    if cash["remaining_cash"] < -0.005:
        raise ReviewValidationError("Insufficient funds: accept a sale first or reduce purchases")

    totals: Dict[str, float] = {}
    values: Dict[str, float] = {}
    for holding in snapshot["holdings"]:
        portfolio = _portfolio(holding)
        value = float(holding.get("current_value") or 0)
        totals[portfolio] = totals.get(portfolio, 0) + value
        identity = stable_identity(holding)
        values[identity] = values.get(identity, 0) + value

    purchases: Dict[str, float] = {}
    for action in actions:
        action.pop("final_allocation", None)
        if action["decision"] not in {"accepted", "adjusted"}:
            continue
        identity, portfolio = stable_identity(action), _portfolio(action)
        amount = _decision_amount(action)
        if action["side"] == "sell":
            if amount > values.get(identity, 0) + 1e-8:
                raise ReviewValidationError("Sale exceeds the frozen holding value")
            values[identity] = values.get(identity, 0) - amount
            amount = -amount
        else:
            purchases[identity] = purchases.get(identity, 0) + amount
        totals[portfolio] = totals.get(portfolio, 0) + amount
    for action in actions:
        if action["decision"] not in {"accepted", "adjusted"}:
            continue
        identity = stable_identity(action)
        total = totals[_portfolio(action)]
        value = values.get(identity, 0) + purchases.get(identity, 0)
        action["final_allocation"] = max(0, value) / total * 100 if total > 1e-8 else 0
    payload["cash_summary"] = cash


def _group_by_identity(items: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for item in items:
        groups.setdefault(stable_identity(item, include_portfolio=False), []).append(item)
    return groups


def _by_portfolio(group: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {_portfolio(item): item for item in group}


def compare_snapshots(
    current: Dict[str, Any], previous: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """Best-effort snapshot comparison; never claims transaction attribution."""
    if not previous:
        return {
            "baseline": True,
            "disclaimer": "Best-effort snapshot analysis, not transaction or tax accounting.",
            "added": [], "closed": [], "renamed": [], "moved": [], "ambiguous": [],
            "share_changes": [], "value_changes": [], "allocation_changes": [],
            "cash_change": 0, "rules_changed": False, "targets_changed": False,
            "new_breaches": [], "resolved_breaches": [],
        }

    current_holdings = current.get("holdings") or []
    previous_holdings = previous.get("holdings") or []
    current_groups = _group_by_identity(current_holdings)
    previous_groups = _group_by_identity(previous_holdings)

    def compact(item: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "identifier": _normalized_identifier(item) or None,
            "name": item.get("company") or item.get("name"),
            "portfolio": item.get("portfolio") or item.get("portfolio_name"),
        }

    added, closed, ambiguous, pairs = [], [], [], []
    for key in sorted(current_groups.keys() | previous_groups.keys()):
        old, new = previous_groups.get(key, []), current_groups.get(key, [])
        if not old:
            added.extend(map(compact, new))
        elif not new:
            closed.extend(map(compact, old))
        elif len(old) == len(new) == 1 and key.startswith("id:"):
            pairs.append((old[0], new[0]))
        else:
            left, right = _by_portfolio(old), _by_portfolio(new)
            if len(left) != len(old) or len(right) != len(new):
                ambiguous.extend(map(compact, old + new))
                continue
            pairs.extend((left[p], right[p]) for p in sorted(left.keys() & right.keys()))
            ambiguous.extend(compact(left[p]) for p in sorted(left.keys() - right.keys()))
            ambiguous.extend(compact(right[p]) for p in sorted(right.keys() - left.keys()))
    renamed = []
    moved = []
    share_changes = []
    value_changes = []
    allocation_changes = []
    current_total = sum(float(item.get("current_value") or 0) for item in current_holdings)
    previous_total = sum(float(item.get("current_value") or 0) for item in previous_holdings)

    for before, after in pairs:
        identity = compact(after)
        before_name = before.get("company") or before.get("name")
        after_name = after.get("company") or after.get("name")
        if before_name != after_name:
            renamed.append({**identity, "from": before_name, "to": after_name})
        before_portfolio = before.get("portfolio") or before.get("portfolio_name")
        after_portfolio = after.get("portfolio") or after.get("portfolio_name")
        if before_portfolio != after_portfolio:
            moved.append({**identity, "from": before_portfolio, "to": after_portfolio})
        before_shares = float(before.get("effective_shares") or 0)
        after_shares = float(after.get("effective_shares") or 0)
        if before_shares != after_shares:
            share_changes.append({**identity, "from": before_shares, "to": after_shares})
        before_value = float(before.get("current_value") or 0)
        after_value = float(after.get("current_value") or 0)
        if before_value != after_value:
            value_changes.append({**identity, "from": before_value, "to": after_value})
        before_pct = before_value / previous_total * 100 if previous_total else 0
        after_pct = after_value / current_total * 100 if current_total else 0
        if round(before_pct, 8) != round(after_pct, 8):
            allocation_changes.append({**identity, "from": before_pct, "to": after_pct})

    current_breaches = {item.get("key"): item for item in current.get("breaches") or []}
    previous_breaches = {item.get("key"): item for item in previous.get("breaches") or []}
    return {
        "baseline": False,
        "disclaimer": "Best-effort snapshot analysis, not transaction or tax accounting.",
        "added": added,
        "closed": closed,
        "ambiguous": ambiguous,
        "renamed": renamed,
        "moved": moved,
        "share_changes": share_changes,
        "value_changes": value_changes,
        "allocation_changes": allocation_changes,
        "cash_change": float(current.get("cash") or 0) - float(previous.get("cash") or 0),
        "rules_changed": current.get("rules") != previous.get("rules"),
        "targets_changed": current.get("targets") != previous.get("targets"),
        "new_breaches": [current_breaches[key] for key in sorted(set(current_breaches) - set(previous_breaches))],
        "resolved_breaches": [previous_breaches[key] for key in sorted(set(previous_breaches) - set(current_breaches))],
    }


def reconcile_previous_actions(
    previous: Optional[Dict[str, Any]], current_snapshot: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Advisory-only observation of prior decisions from effective-share movement."""
    if not previous:
        return []

    previous_payload = previous.get("payload") or {}
    previous_holdings = (previous_payload.get("snapshot") or {}).get("holdings") or []
    current_holdings = current_snapshot.get("holdings") or []

    before_groups = _group_by_identity(previous_holdings)
    after_groups = _group_by_identity(current_holdings)
    reconciled: List[Dict[str, Any]] = []
    actions = (previous_payload.get("recommendations") or {}).get("actions") or []
    for action in actions:
        decision = action.get("decision")
        if decision not in {"accepted", "adjusted", "deferred"}:
            continue
        item = {
            "action_key": action.get("key"),
            "security": action.get("security"),
            "identifier": action.get("identifier"),
            "portfolio": action.get("portfolio"),
            "side": action.get("side"),
            "decision": decision,
            "advisory": True,
        }
        if decision == "deferred":
            item["status"] = "deferred"
            reconciled.append(item)
            continue

        expected_units = action.get("estimated_units")
        if decision == "adjusted":
            price = float(action.get("snapshot_price_eur") or 0)
            amount = float(action.get("adjusted_amount") or 0)
            expected_units = amount / price if price > 0 else None
        try:
            expected = float(expected_units)
        except (TypeError, ValueError):
            expected = 0
        if not math.isfinite(expected) or expected <= 0:
            item.update(status="ambiguous", reason="missing_estimated_units")
            reconciled.append(item)
            continue

        identity = stable_identity(action, include_portfolio=False)
        before_matches = before_groups.get(identity) or []
        after_matches = after_groups.get(identity) or []
        left, right = _by_portfolio(before_matches), _by_portfolio(after_matches)
        portfolio = _portfolio(action)
        if not _normalized_identifier(action) and not (
            action.get("source") and action.get("security") and portfolio and after_matches
        ):
            item.update(status="ambiguous", reason="missing_identity")
            reconciled.append(item)
            continue
        if (len(left) != len(before_matches) or len(right) != len(after_matches)
                or (max(len(left), len(right)) > 1 and left.keys() != right.keys())):
            item.update(status="ambiguous", reason="duplicate_identity")
            reconciled.append(item)
            continue
        if not before_matches:
            item.update(status="ambiguous", reason="missing_baseline")
            reconciled.append(item)
            continue

        before, after = left.get(portfolio), right.get(portfolio)
        if not before or (right and not after):
            item.update(status="ambiguous", reason="portfolio_moved")
            reconciled.append(item)
            continue

        before_shares = float(before.get("effective_shares") or 0)
        after_shares = float(after.get("effective_shares") or 0) if after else 0.0
        observed = after_shares - before_shares
        directional = observed if action.get("side") == "buy" else -observed
        tolerance = max(1e-6, expected * 0.05)
        if directional <= tolerance:
            status = "pending"
        elif directional + tolerance < expected:
            status = "partial"
        else:
            status = "observed"
        item.update(
            status=status,
            expected_units=expected,
            observed_units=max(0.0, directional),
        )
        reconciled.append(item)
    return reconciled
