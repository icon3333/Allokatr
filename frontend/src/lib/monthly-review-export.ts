import type { ReviewAction, ReviewNotice } from "@/types/monthly-review";
import { reviewActionValues, reviewBlocked } from "@/lib/monthly-review-calc";

const FORMULA_PREFIX = /^[=+\-@\t\r]/;

function safeText(value: string | null | undefined): string {
  const text = value ?? "";
  return FORMULA_PREFIX.test(text) ? `'${text}` : text;
}

function csvCell(value: string): string {
  return /[",\r\n]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value;
}

function finite(value: unknown, label: string): number {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`${label} must be a finite number before export`);
  }
  return value;
}

export function serializeReviewCsv({ id, actions, blocking, readiness_override }: {
  id: number;
  actions: ReviewAction[];
  blocking: ReviewNotice[];
  readiness_override: boolean;
}): string {
  if (reviewBlocked(blocking, readiness_override)) {
    throw new Error("Save a readiness override before exporting");
  }
  const header = [
    "portfolio",
    "security",
    "identifier",
    "side",
    "decision",
    "amount_eur",
    "estimated_units",
    "snapshot_price_eur",
    "snapshot_price_time",
    "post_action_allocation",
    "review_id",
    "note",
  ];
  const rows = actions
    .filter((action) => action.decision === "accepted" || action.decision === "adjusted")
    .map((action) => {
      const { amount, units, price, allocation } = reviewActionValues(action);
      return [
        safeText(action.portfolio),
        safeText(action.security),
        safeText(action.identifier),
        safeText(action.side),
        safeText(action.decision),
        finite(amount, action.decision === "adjusted" ? "Adjusted amount" : "Amount").toFixed(2),
        units == null ? "" : finite(units, "Estimated units").toString(),
        price?.toString() ?? "",
        safeText(action.snapshot_price_time),
        allocation == null ? "" : finite(allocation, "Allocation").toString(),
        finite(id, "Review ID").toString(),
        safeText(action.note),
      ];
    });

  return [header, ...rows].map((row) => row.map(csvCell).join(",")).join("\n");
}
