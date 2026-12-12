import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import ReviewPage from "@/app/(dashboard)/review/page";

vi.mock("next/navigation", () => ({
  useRouter: () => ({}),
  useSearchParams: () => new URLSearchParams(),
}));
vi.mock("@/hooks/use-monthly-review", () => ({
  useMonthlyReview: () => ({ review, reviews: [review], isSaving: false }),
}));

const review = {
  id: 12, status: "draft", period: "2026-12", version: 5,
  payload: {
    snapshot: {
      readiness: { blocking: [{ code: "missing", message: "Missing quote" }], warnings: [] },
      breaches: [],
    },
    inputs: { mode: "new-only", contribution: 0, readiness_override: false },
    cash_summary: { current_cash: 100, contribution: 0, accepted_sales: 0, accepted_buys: 60, remaining_cash: 40 },
    comparison: {
      baseline: false, added: [], closed: [], moved: [], share_changes: [], allocation_changes: [],
      value_changes: [{ name: "Alpha", portfolio: "Core", from: 50, to: 100 }],
      renamed: [{ identifier: "AAA", from: "Old name", to: "Alpha" }], cash_change: 0,
      new_breaches: [{ key: "sector:x", name: "Energy", kind: "sector", percentage: 40, limit: 30 }],
      resolved_breaches: [],
    },
    reconciliation: { items: [{ action_key: "old", security: "Beta", status: "ambiguous", reason: "portfolio_moved" }] },
    recommendations: {
      unresolved_gaps: [],
      actions: [{
        key: "buy", security: "Alpha", portfolio: "Core", side: "buy", decision: "adjusted",
        amount_eur: 100, adjusted_amount: 60, estimated_units: 5, snapshot_price_eur: 20,
        snapshot_price_time: "2026-12-01", final_allocation: 16,
      }],
    },
  },
};

it("renders saved decisions and follow-up, gating the checklist on the saved override", () => {
  const render = () => renderToStaticMarkup(createElement(ReviewPage));
  const blocked = render();
  for (const label of ["accepted", "adjusted", "Save row", "Complete review", "Export persisted decisions"]) {
    expect(blocked).toMatch(new RegExp(`<button[^>]* disabled=""[^>]*>${label}</button>`));
  }
  expect(blocked).toContain("Est. 3 units");
  expect(blocked).toContain("€60.00");
  expect(blocked).toContain("16% of portfolio");
  expect(blocked).toContain("Old name → Alpha");
  expect(blocked).toContain("Alpha · Core: €50.00 → €100.00");
  expect(blocked).toContain("Energy · sector");
  expect(blocked).toContain("portfolio moved; confirm manually");
  review.payload.inputs.readiness_override = true;
  review.status = "completed";
  const completed = render();
  expect(completed).toContain("read-only");
  expect(completed).toMatch(/<button(?![^>]* disabled="")[^>]*>Export persisted decisions<\/button>/);
});
