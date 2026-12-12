import type {
  ReviewAction,
  ReviewBreach,
  ReviewCashSummary,
  ReviewDecision,
  ReviewNotice,
} from "@/types/monthly-review";

const DECISIONS: ReviewDecision[] = [
  "undecided",
  "accepted",
  "adjusted",
  "deferred",
  "dismissed",
];

export function reviewBlocked(blocking: ReviewNotice[], override: boolean) {
  return blocking.length > 0 && override !== true;
}

export function reviewActionValues(action: ReviewAction) {
  const adjusted = action.decision === "adjusted";
  const amount = adjusted ? action.adjusted_amount : action.amount_eur;
  const price = action.snapshot_price_eur;
  const validPrice = typeof price === "number" && Number.isFinite(price) && price > 0 ? price : null;
  return {
    amount,
    price: validPrice,
    units: adjusted
      ? validPrice && amount != null ? amount / validPrice : null
      : action.estimated_units,
    allocation: action.final_allocation,
  };
}

export function firstUndecidedActionKey(actions: ReviewAction[]): string | null {
  return actions.find((action) => action.decision === "undecided")?.key ?? null;
}

export function groupReviewPresentation({
  breaches,
  actions,
  cash,
}: {
  breaches: ReviewBreach[];
  actions: ReviewAction[];
  cash: ReviewCashSummary;
}) {
  const decisions = Object.fromEntries(DECISIONS.map((decision) => [decision, 0])) as Record<
    ReviewDecision,
    number
  >;
  for (const action of actions) decisions[action.decision]++;

  return {
    breaches: [...breaches].sort(
      (a, b) =>
        b.excess_percentage_points - a.excess_percentage_points ||
        a.name.localeCompare(b.name) ||
        a.key.localeCompare(b.key),
    ),
    actions: [...actions].sort(
      (a, b) =>
        (reviewActionValues(b).amount ?? 0) - (reviewActionValues(a).amount ?? 0) ||
        a.security.localeCompare(b.security) ||
        a.portfolio.localeCompare(b.portfolio) ||
        a.side.localeCompare(b.side) ||
        a.key.localeCompare(b.key),
    ),
    decisions,
    // Server totals are deliberately passed through unchanged. The client is
    // presentation-only and never creates a second source of portfolio math.
    cash,
  };
}
