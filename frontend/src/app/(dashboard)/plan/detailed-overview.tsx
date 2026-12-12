"use client";

import { useState } from "react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { SensitiveValue } from "@/components/domain/anonymous-mode";
import { cn } from "@/lib/utils";
import type {
  PortfolioData,
  RebalancedPortfolio,
  DetailedSector,
  PortfolioPosition,
} from "@/types/portfolio";
import { rebalancerFmt as fmt, formatAction } from "@/lib/format";
import { computePositionDeviation } from "@/lib/builder-calc";

interface DetailedOverviewProps {
  portfolioData: PortfolioData | null;
  rebalanced: RebalancedPortfolio[];
  selectedPortfolio: string;
}

export function DetailedOverview({
  portfolioData,
  rebalanced,
  selectedPortfolio,
}: DetailedOverviewProps) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const selected = portfolioData?.portfolios.find(
    (p) => p.name === selectedPortfolio
  );

  // The position-level plan arrives precomputed from the server
  // (rebalance_service) on the matching rebalanced portfolio.
  const rebalancedPortfolio = rebalanced.find(
    (p) => p.name === selectedPortfolio
  );
  const detailed = rebalancedPortfolio?.detailed ?? null;

  const sectors = detailed?.sectors ?? [];

  // Over-target cue: mirror the rebalance table's surplus dot, computed from the
  // same `rebalanced[]` entry so the two always agree by construction (plan U1).
  const desired =
    rebalancedPortfolio?.desiredPositions ??
    rebalancedPortfolio?.minPositions ??
    0;
  const currentRealPositions = (rebalancedPortfolio?.sectors ?? [])
    .filter((s) => s.name !== "Missing Positions")
    .reduce((sum, s) => sum + (s.positions?.length ?? s.positionCount ?? 0), 0);
  const { surplus } = computePositionDeviation(desired, currentRealPositions);
  const showSurplus =
    surplus > 0 && (rebalancedPortfolio?.currentValue ?? 0) > 0;

  const toggleSector = (name: string) =>
    setExpanded((prev) => ({ ...prev, [name]: !(prev[name] ?? true) }));

  const expandAll = () =>
    setExpanded(Object.fromEntries(sectors.map((s) => [s.name, true])));

  const collapseAll = () =>
    setExpanded(Object.fromEntries(sectors.map((s) => [s.name, false])));

  return (
    <TooltipProvider>
      <div className="space-y-4">
        {!selectedPortfolio && (
          <p className="text-sm text-muted-foreground">
            Pick a portfolio from the header dropdown to see its detailed
            rebalancing breakdown.
          </p>
        )}
        {rebalancedPortfolio?.zeroTarget && (
          <p className="text-sm text-muted-foreground">No target allocation. Excluded from trading.</p>
        )}
        {detailed && detailed.unassignedTarget > 0 && (
          <p className="text-sm text-amber">
            Target without a position after limits:{" "}
            <SensitiveValue>{fmt.currency.format(detailed.unassignedTarget)}</SensitiveValue>
          </p>
        )}

        {sectors.length > 0 && (
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={expandAll}>
              Expand All
            </Button>
            <Button variant="outline" size="sm" onClick={collapseAll}>
              Collapse All
            </Button>
          </div>
        )}

        {selected && sectors.length > 0 && detailed ? (
          <>
            {showSurplus && (
              <p className="text-sm text-amber">
                <span aria-hidden>⚠</span> {surplus} position
                {surplus > 1 ? "s" : ""} over target
              </p>
            )}
            <div className="border border-border overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="bg-muted hover:bg-muted">
                  <TableHead className="text-xs font-semibold uppercase tracking-wider">
                    Position
                  </TableHead>
                  <TableHead className="text-right text-xs font-semibold uppercase tracking-wider">
                    Type
                  </TableHead>
                  <TableHead className="text-right text-xs font-semibold uppercase tracking-wider">
                    Current
                  </TableHead>
                  <TableHead className="text-right text-xs font-semibold uppercase tracking-wider">
                    Current %
                  </TableHead>
                  <TableHead className="text-right text-xs font-semibold uppercase tracking-wider">
                    Target %
                  </TableHead>
                  <TableHead className="text-right text-xs font-semibold uppercase tracking-wider">
                    Target
                  </TableHead>
                  <TableHead className="text-right text-xs font-semibold uppercase tracking-wider">
                    Action
                  </TableHead>
                  <TableHead className="text-right text-xs font-semibold uppercase tracking-wider">
                    After
                  </TableHead>
                  <TableHead className="text-right text-xs font-semibold uppercase tracking-wider">
                    After %
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sectors.map((sector) => {
                  const isExpanded = expanded[sector.name] ?? true;
                  return (
                    <SectorGroup
                      key={sector.name}
                      sector={sector}
                      isExpanded={isExpanded}
                      onToggle={() => toggleSector(sector.name)}
                      totalCurrentValue={detailed.totalCurrentValue}
                      portfolioTargetValue={detailed.portfolioTargetValue}
                      totalValueAfter={detailed.totalValueAfter}
                    />
                  );
                })}

                {/* Portfolio Total Row */}
                <TableRow className="bg-muted/50 font-semibold">
                  <TableCell>Total</TableCell>
                  <TableCell />
                  <TableCell className="text-right">
                    <SensitiveValue>
                      {fmt.currency.format(detailed.totalCurrentValue)}
                    </SensitiveValue>
                  </TableCell>
                  <TableCell className="text-right">{detailed.totalCurrentValue ? "100%" : "—"}</TableCell>
                  <TableCell className="text-right">{detailed.portfolioTargetValue ? "100%" : "—"}</TableCell>
                  <TableCell className="text-right">
                    <SensitiveValue>
                      {fmt.currency.format(detailed.portfolioTargetValue)}
                    </SensitiveValue>
                  </TableCell>
                  <TableCell className="text-right text-xs">
                    {detailed.totalBuys > 0 && (
                      <span className="text-green">
                        Buy:{" "}
                        <SensitiveValue>
                          {fmt.currency.format(detailed.totalBuys)}
                        </SensitiveValue>
                      </span>
                    )}
                    {detailed.totalBuys > 0 && detailed.totalSells > 0 && (
                      <br />
                    )}
                    {detailed.totalSells > 0 && (
                      <span className="text-red">
                        Sell:{" "}
                        <SensitiveValue>
                          {fmt.currency.format(detailed.totalSells)}
                        </SensitiveValue>
                      </span>
                    )}
                    {detailed.totalBuys === 0 && detailed.totalSells === 0 && (
                      <span className="text-muted-foreground">No action</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    <SensitiveValue>
                      {fmt.currency.format(detailed.totalValueAfter)}
                    </SensitiveValue>
                  </TableCell>
                  <TableCell className="text-right">{detailed.totalValueAfter ? "100%" : "—"}</TableCell>
                </TableRow>
              </TableBody>
            </Table>
            </div>
          </>
        ) : selected ? (
          <p className="text-sm text-muted-foreground">
            No positions in this portfolio.
          </p>
        ) : null}
      </div>
    </TooltipProvider>
  );
}

function SectorGroup({
  sector,
  isExpanded,
  onToggle,
  totalCurrentValue,
  portfolioTargetValue,
  totalValueAfter,
}: {
  sector: DetailedSector;
  isExpanded: boolean;
  onToggle: () => void;
  totalCurrentValue: number;
  portfolioTargetValue: number;
  totalValueAfter: number;
}) {
  const isMissing = sector.name === "Missing Positions";
  const sectorCurrentPct =
    totalCurrentValue > 0
      ? sector.currentValue / totalCurrentValue
      : 0;
  const sectorTargetPct =
    portfolioTargetValue > 0
      ? sector.calculatedTargetValue / portfolioTargetValue
      : 0;
  const sectorAfterPct =
    totalValueAfter > 0 ? sector.valueAfterSum / totalValueAfter : 0;
  const { text: actionText, className: actionClass } = formatAction(
    sector.actionSum
  );

  return (
    <>
      {/* Sector header row */}
      <TableRow
        className={cn(
          "bg-muted/50 cursor-pointer hover:bg-muted",
          isMissing && "border-l-2 border-l-amber-500"
        )}
        onClick={onToggle}
      >
        <TableCell className="font-medium">
          <span className="flex items-center gap-1">
            <span aria-hidden className="text-ink-2 leading-none w-3 inline-block">
              {isExpanded ? "▴" : "▾"}
            </span>
            {sector.name}
            <span className="text-xs text-muted-foreground ml-1">
              ({sector.positions.length})
            </span>
          </span>
        </TableCell>
        <TableCell />
        <TableCell className="text-right text-sm">
          <SensitiveValue>
            {fmt.currency.format(sector.currentValue)}
          </SensitiveValue>
        </TableCell>
        <TableCell className="text-right text-sm">
          {fmt.percent.format(sectorCurrentPct)}
        </TableCell>
        <TableCell className="text-right text-sm">
          {fmt.percent.format(sectorTargetPct)}
        </TableCell>
        <TableCell className="text-right text-sm">
          <SensitiveValue>
            {fmt.currency.format(sector.calculatedTargetValue)}
          </SensitiveValue>
        </TableCell>
        <TableCell className={cn("text-right text-sm", actionClass)}>
          <SensitiveValue>{actionText}</SensitiveValue>
        </TableCell>
        <TableCell className="text-right text-sm">
          <SensitiveValue>
            {fmt.currency.format(sector.valueAfterSum)}
          </SensitiveValue>
        </TableCell>
        <TableCell className="text-right text-sm">
          {fmt.percent.format(sectorAfterPct)}
        </TableCell>
      </TableRow>

      {/* Position rows */}
      {isExpanded &&
        sector.positions.map((pos, idx) => (
          <PositionRow
            key={pos.name + idx}
            position={pos}
            totalCurrentValue={totalCurrentValue}
            portfolioTargetValue={portfolioTargetValue}
            totalValueAfter={totalValueAfter}
          />
        ))}
    </>
  );
}

function PositionRow({
  position,
  totalCurrentValue,
  portfolioTargetValue,
  totalValueAfter,
}: {
  position: PortfolioPosition;
  totalCurrentValue: number;
  portfolioTargetValue: number;
  totalValueAfter: number;
}) {
  const isPlaceholder = position.isPlaceholder;
  const posCurrentValue = position.currentValue || 0;
  const posTargetValue = position.calculatedTargetValue || 0;
  const posAction = position.action ?? 0;
  const posValueAfter = position.valueAfter ?? posCurrentValue;

  const currentPct =
    totalCurrentValue > 0 ? posCurrentValue / totalCurrentValue : 0;
  const targetPct =
    portfolioTargetValue > 0 ? posTargetValue / portfolioTargetValue : 0;
  const afterPct = totalValueAfter > 0 ? posValueAfter / totalValueAfter : 0;

  const { text: actionText, className: actionClass } = formatAction(posAction);

  const typeColors: Record<string, string> = {
    ETF: "text-cyan",
    Crypto: "text-red",
    Stock: "",
  };

  return (
    <TableRow
      className={cn(isPlaceholder && "italic text-muted-foreground")}
    >
      <TableCell className="pl-8">
        <span className="flex items-center gap-1.5">
          {isPlaceholder && <span aria-hidden className="text-ink-2 leading-none">+</span>}
          <span>{position.name}</span>
          {position.is_capped && (
            <Tooltip>
              <TooltipTrigger>
                <span className="inline-block w-1.5 h-1.5 rounded-full bg-amber align-middle shrink-0" aria-hidden />
              </TooltipTrigger>
              <TooltipContent>
                <p>
                  Capped by {position.applicable_rule ?? "type"} rule.
                  {position.unconstrained_target_value != null && (
                    <>
                      {" "}
                      Unconstrained:{" "}
                      {fmt.percent.format(
                        portfolioTargetValue > 0
                          ? position.unconstrained_target_value /
                              portfolioTargetValue
                          : 0
                      )}
                    </>
                  )}
                </p>
              </TooltipContent>
            </Tooltip>
          )}
        </span>
      </TableCell>
      <TableCell
        className={cn(
          "text-right text-xs",
          typeColors[position.investment_type] ?? ""
        )}
      >
        {position.investment_type}
      </TableCell>
      <TableCell className="text-right">
        <SensitiveValue>
          {fmt.currency.format(posCurrentValue)}
        </SensitiveValue>
      </TableCell>
      <TableCell className="text-right">
        {fmt.percent.format(currentPct)}
      </TableCell>
      <TableCell className="text-right">
        {fmt.percent.format(targetPct)}
      </TableCell>
      <TableCell className="text-right">
        <SensitiveValue>
          {fmt.currency.format(posTargetValue)}
        </SensitiveValue>
      </TableCell>
      <TableCell className={cn("text-right", actionClass)}>
        <SensitiveValue>{actionText}</SensitiveValue>
        {!!position.remainingGap && (
          <div className="text-xs text-muted-foreground">
            {position.excludedReason === "sector_above_target" && "Sector at or above target · "}
            {position.excludedReason === "missing_position_data" && "Missing position data · "}
            {position.remainingGap > 0 ? "Below" : "Above"} target:{" "}
            <SensitiveValue>{fmt.currency.format(Math.abs(position.remainingGap))}</SensitiveValue>
          </div>
        )}
      </TableCell>
      <TableCell className="text-right">
        <SensitiveValue>
          {fmt.currency.format(posValueAfter)}
        </SensitiveValue>
      </TableCell>
      <TableCell className="text-right">
        {fmt.percent.format(afterPct)}
      </TableCell>
    </TableRow>
  );
}
