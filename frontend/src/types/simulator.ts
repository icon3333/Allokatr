export type SimulatorMode = "overlay" | "portfolio";
export type SimulatorScope = "global" | "portfolio";
export type ItemSource = "ticker" | "sector" | "thesis" | "country";
export type CategoryMode = "sector" | "thesis";
export type AutoSaveStatus = "idle" | "saving" | "saved" | "error";

/** Data about the matching real portfolio position (from ticker lookup). */
export interface PortfolioPositionData {
  value: number;
  id?: number;
  name?: string;
}

export interface SimulatorItem {
  id: string;
  ticker: string;
  name: string;
  sector: string;
  thesis: string;
  country: string;
  value: number;
  targetPercent: number;
  valueMode?: "absolute" | "percentage";
  source: ItemSource;
  portfolio_id: number | null;
  existsInPortfolio?: boolean;
  portfolioData?: PortfolioPositionData | null;
  targetWarning?: string | null;
}

export interface SimulationSummary {
  id: number;
  name: string;
  type: "overlay" | "portfolio";
  scope: string;
  portfolio_id: number | null;
  item_count: number;
  created_at: string;
  updated_at: string;
}

export interface SimulationFull extends SimulationSummary {
  items: SimulatorItem[];
  global_value_mode: string;
  total_amount: number;
  cloned_from_portfolio_id: number | null;
  cloned_from_name: string | null;
}

export interface PortfolioOption {
  id: number;
  name: string;
  total_value?: number;
}

export interface BaselineDimension {
  name: string;
  value: number;
}

export interface BaselinePosition {
  id?: number;
  ticker?: string;
  identifier?: string;
  name: string;
  value: number;
  country?: string;
  sector?: string;
  thesis?: string;
  portfolio_id?: number;
}

export interface PortfolioData {
  countries: BaselineDimension[];
  sectors: BaselineDimension[];
  theses: BaselineDimension[];
  positions: BaselinePosition[];
  total_value: number;
  portfolio_total: number;
  cash?: number;
  investmentTargets?: InvestmentTargets | null;
}

export interface InvestmentTargets {
  targetAmount: number;
  portfolioName?: string;
  allocationPercent?: number;
}

export interface CombinedAllocations {
  byCountry: Record<string, number>;
  bySector: Record<string, number>;
  byThesis: Record<string, number>;
  baselineByCountry: Record<string, number>;
  baselineBySector: Record<string, number>;
  baselineByThesis: Record<string, number>;
  combinedTotal: number;
  baselineTotal: number;
  simulatedTotal: number;
}

export interface AllocationSummary {
  totalPercent: number;
  status: "under" | "full" | "over";
  totalEur: number;
}

export interface PositionDetail {
  ticker: string;
  name: string;
  value: number;
  source: "portfolio" | "simulated";
}

export interface PersistedState {
  mode: SimulatorMode;
  scope: SimulatorScope;
  portfolioId: number | null;
  overlaySimulationId: number | null;
  portfolioSimulationId: number | null;
}

export interface TickerLookupResult {
  ticker: string;
  name: string;
  sector: string;
  thesis: string;
  country: string;
  existsInPortfolio: boolean;
  portfolioData: PortfolioPositionData | null;
}

export interface SearchResult {
  ticker: string;
  name: string;
  sector?: string;
  thesis?: string;
  country?: string;
}
