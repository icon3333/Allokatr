import type { BaselinePosition, SimulatorItem } from "@/types/simulator";
import type { BuilderPortfolio, BuilderRealPosition } from "@/types/builder";

/**
 * Pure logic for the simulator's "Apply to Plan" action: turn a sandbox
 * simulation's EUR values into builder position weights and splice them
 * into the persisted builder `portfolios` state.
 */

/**
 * Resolve the single target portfolio a sandbox simulation applies to.
 * `cloned_from_portfolio_id` wins; otherwise all items must share the same
 * non-null `portfolio_id`. Mixed or missing → null (not applicable).
 */
export function resolveTargetPortfolioId(
  clonedFromPortfolioId: number | null | undefined,
  items: Pick<SimulatorItem, "portfolio_id">[]
): number | null {
  if (clonedFromPortfolioId != null) return clonedFromPortfolioId;
  if (items.length === 0) return null;
  const first = items[0].portfolio_id;
  if (first == null) return null;
  return items.every((i) => i.portfolio_id === first) ? first : null;
}

interface AppliedPosition {
  companyId: number;
  companyName: string;
  weight: number;
}

type PlanItem = Pick<SimulatorItem, "name" | "value" | "portfolioData" | "existsInPortfolio">
  & { ticker?: string };

/**
 * Map simulation items to builder positions. Weight = item value as a share
 * of the sum of positive values, in percent, rounded to 2 decimals. Items
 * with non-positive value are skipped.
 */
export function previewPositions(items: PlanItem[]) {
  const positive = items.filter((i) => (i.value || 0) > 0);
  const skipped = items
    .filter((i) => (i.value || 0) <= 0)
    .map((i) => i.name);
  const total = positive.reduce((sum, i) => sum + i.value, 0);
  const rows = positive.map((item) => ({
    item,
    companyName: item.name || item.ticker || "Unnamed position",
    weight: Math.round((item.value / total) * 10000) / 100,
    unheld: !item.existsInPortfolio && item.portfolioData?.id == null,
  }));
  return { rows, skipped };
}

export function computeAppliedPositions(items: PlanItem[], holdings: BaselinePosition[]) {
  const { rows, skipped } = previewPositions(items);
  const applied: AppliedPosition[] = [];
  const unsupported: string[] = [];
  const seen = new Set<number>();
  for (const { item, companyName, weight, unheld } of rows) {
    // Clones have no company ID. Resolve only an unambiguous match in the
    // current target portfolio, never a saved lookup from another portfolio.
    const id = item.portfolioData?.id;
    const ticker = item.ticker === "—" ? null : item.ticker?.toUpperCase();
    const matches = holdings.filter(p => {
      if (id != null && p.id !== id) return false;
      if (ticker) return p.ticker?.toUpperCase() === ticker;
      return p.name === item.name;
    });
    const match = matches.length === 1 ? matches[0] : null;
    if (unheld || !match?.id || match.id < 0 || seen.has(match.id)) {
      unsupported.push(`${companyName} (${weight.toFixed(2)}%)`);
      continue;
    }
    seen.add(match.id);
    applied.push({ companyId: match.id, companyName: match.name, weight });
  }
  return { applied: unsupported.length ? [] : applied, skipped, unsupported };
}

/**
 * Replace the positions of the builder portfolio matching `targetPortfolioId`
 * (loose id comparison — builder ids are strings, portfolio ids numbers) in
 * the persisted `portfolios` JSON. Returns the re-serialized JSON, or null if
 * the JSON is missing/invalid or no portfolio matches.
 */
export function applyPositionsToBuilderPortfolios(
  portfoliosJson: string | undefined | null,
  targetPortfolioId: number,
  applied: AppliedPosition[]
): string | null {
  if (!portfoliosJson || !applied.length) return null;
  let portfolios: BuilderPortfolio[];
  try {
    portfolios = JSON.parse(portfoliosJson);
  } catch {
    return null;
  }
  if (!Array.isArray(portfolios)) return null;

  const idx = portfolios.findIndex(
    (p) => String(p.id) === String(targetPortfolioId)
  );
  if (idx === -1) return null;

  const positions: BuilderRealPosition[] = applied.map((a) => ({
    companyId: a.companyId,
    companyName: a.companyName,
    weight: a.weight,
    isPlaceholder: false as const,
  }));

  portfolios[idx] = {
    ...portfolios[idx],
    positions,
    evenSplit: false,
    desiredPositions: applied.length,
  };
  return JSON.stringify(portfolios);
}
