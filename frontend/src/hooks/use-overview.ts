"use client";

import { useMemo } from "react";
import { useApiQuery } from "@/lib/api-cache";
import {
  computeMetricsFromItems,
  calculateViolations,
  getHealthStatus,
  hydrateAllocationRules,
  extractPositionDeviations,
  largestAllocationGap,
} from "@/lib/overview-calc";
import type {
  PortfolioMetrics,
  AllocationRules,
  PortfolioDataItem,
  RebalancerData,
} from "@/types/overview";
import type { PortfolioOption } from "@/types/performance";

export function useOverview() {
  // Shared cached reads — instant render when another page already loaded
  // them, revalidated in the background.
  const itemsQuery = useApiQuery<PortfolioDataItem[]>("/portfolio_data");
  const portfoliosQuery = useApiQuery<PortfolioOption[]>(
    "/portfolios?include_ids=true&has_companies=true"
  );
  const cashQuery = useApiQuery<{ cash: number }>("/account/cash");
  const stateQuery = useApiQuery<{ rules?: string }>("/state?page=builder");
  const rebalQuery = useApiQuery<RebalancerData>("/simulator/portfolio-data");

  const isLoading =
    itemsQuery.isLoading ||
    portfoliosQuery.isLoading ||
    cashQuery.isLoading ||
    stateQuery.isLoading ||
    rebalQuery.isLoading;

  const error = portfoliosQuery.error || itemsQuery.error || stateQuery.error;

  const portfolioItems = useMemo(() => itemsQuery.data ?? [], [itemsQuery.data]);
  const portfolios = useMemo(() => portfoliosQuery.data ?? [], [portfoliosQuery.data]);
  const cashBalance = cashQuery.data?.cash ?? 0;
  const rebalancerData = rebalQuery.data ?? null;

  const metrics = useMemo<PortfolioMetrics | null>(
    () => (isLoading ? null : computeMetricsFromItems(portfolioItems)),
    [isLoading, portfolioItems]
  );

  const rules = useMemo<AllocationRules | null>(() => {
    if (!stateQuery.data?.rules) return null;
    try {
      return hydrateAllocationRules(JSON.parse(stateQuery.data.rules));
    } catch {
      return null; // Invalid JSON
    }
  }, [stateQuery.data]);

  const violations = useMemo(
    () => calculateViolations(portfolioItems, rules),
    [portfolioItems, rules]
  );

  const healthStatus = useMemo(
    () => getHealthStatus(violations, rules, metrics?.missing_prices),
    [violations, rules, metrics?.missing_prices]
  );

  const allocationGap = metrics?.missing_prices === 0 && !rebalQuery.error
    ? largestAllocationGap(rebalancerData)
    : null;

  const offTargetPortfolios = useMemo(
    () => extractPositionDeviations(rebalancerData),
    [rebalancerData]
  );

  const positionViolations = useMemo(
    () => violations.filter((v) => v.type === "position"),
    [violations]
  );
  const sectorViolations = useMemo(
    () => violations.filter((v) => v.type === "sector"),
    [violations]
  );
  const countryViolations = useMemo(
    () => violations.filter((v) => v.type === "country"),
    [violations]
  );

  return {
    metrics,
    portfolios,
    cashBalance,
    isLoading,
    error,
    violations,
    healthStatus,
    allocationGap,
    offTargetPortfolios,
    positionViolations,
    sectorViolations,
    countryViolations,
    rules,
  };
}
