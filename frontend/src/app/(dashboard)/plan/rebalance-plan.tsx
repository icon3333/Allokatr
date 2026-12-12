"use client";

import { useState } from "react";
import { PlanLink as Link } from "@/components/shell/plan-link";
import { useRebalancer } from "@/hooks/use-rebalancer";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { SensitiveValue } from "@/components/domain/anonymous-mode";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { RebalanceMode, RebalancedPortfolio, RebalanceSummary } from "@/types/portfolio";
import { rebalancerFmt as fmt, formatAction } from "@/lib/format";
import { computePositionDeviation } from "@/lib/builder-calc";
import { DetailedOverview } from "./detailed-overview";
import { SummaryFooter } from "./summary-footer";

/**
 * The rebalance plan for the saved targets on the Plan page.
 * Targets come from Builder state; the buy/sell math is computed server-side
 * by rebalance_service and re-fetched after successful builder writes.
 */
export function RebalancePlan({ hasPortfolios }: { hasPortfolios: boolean }) {
  const {
    portfolioData,
    rebalanced,
    mode,
    setMode,
    investmentAmount,
    setInvestmentAmount,
    recalculating,
    isSaving,
    saveFailed,
    retry,
    selectedPortfolio,
    isLoading,
    error,
  } = useRebalancer();

  const [activeTab, setActiveTab] = useState("global");

  if (isLoading) return <RebalancePlanSkeleton />;

  // zeroTarget entries exist only to feed the Detailed tab — the plan table
  // and totals cover portfolios with a target allocation.
  const active = rebalanced.filter((p) => !p.zeroTarget);

  const summary = portfolioData?.summary;

  return (
    <section className="space-y-4">
      <h2 className="font-mono text-micro font-medium uppercase tracking-[0.1em] text-ink">
        Rebalance Plan
      </h2>
      {isSaving && <p role="status">Saving capital settings…</p>}
      {saveFailed && <p role="alert">Capital settings were not saved. <button className="underline" onClick={retry}>Retry saving capital</button></p>}
      <p className="text-sm text-muted-foreground" role="status">
        {recalculating ? "Recalculating proposal… Previous figures may change." :
          mode === "new-only" ? "New money only. No sales or orders." : "This proposal may include sales. No orders are placed."}
        {selectedPortfolio && ` Global totals cover all portfolios. Detailed Overview focuses on ${selectedPortfolio}.`}
      </p>

      <Tabs value={activeTab} onValueChange={(v) => setActiveTab(String(v))}>
        <TabsList>
          <TabsTrigger value="global">Global Overview</TabsTrigger>
          <TabsTrigger value="detailed">Detailed Overview</TabsTrigger>
        </TabsList>

        <TabsContent value="global" className="space-y-4">
          {/* Rebalance Controls */}
          <div className="flex flex-wrap items-end gap-6 border border-border bg-card p-4">
            <RadioGroup
              value={mode}
              onValueChange={(v) => setMode(v as RebalanceMode)}
              className="flex flex-wrap gap-4"
            >
              <label className="flex items-center gap-2 text-sm cursor-pointer">
                <RadioGroupItem value="existing-only" />
                Rebalance Existing Capital
              </label>
              <label className="flex items-center gap-2 text-sm cursor-pointer">
                <RadioGroupItem value="new-only" />
                New Capital Only
              </label>
              <label className="flex items-center gap-2 text-sm cursor-pointer">
                <RadioGroupItem value="new-with-sells" />
                New Capital (with sales)
              </label>
            </RadioGroup>

            {mode !== "existing-only" && (
              <div className="flex items-center gap-2">
                <span className="text-sm text-muted-foreground">
                  Investment:
                </span>
                <div className="relative">
                  <span className="absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">
                    &euro;
                  </span>
                  <Input
                    aria-label="Investment in euros"
                    type="number"
                    min={0}
                    step={0.01}
                    value={investmentAmount || ""}
                    onChange={(e) =>
                      setInvestmentAmount(parseFloat(e.target.value) || 0)
                    }
                    className="w-40 pl-7 sensitive-value"
                    placeholder="0"
                  />
                </div>
              </div>
            )}
          </div>

          {/* Portfolio Table */}
          {error ? (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : active.length === 0 ? (
            <Alert>
              <AlertDescription>
                {hasPortfolios ? <>No trade proposal yet. <a className="underline" href="#targets">Check saved targets</a> and <Link className="underline" href="/enrich">assign holdings to portfolios</Link>.</>
                  : <>To allocate money, <Link className="underline" href="/enrich?addPortfolio=1">create a portfolio</Link>, assign holdings and set targets.</>}
              </AlertDescription>
            </Alert>
          ) : summary && (
            <PortfolioTable portfolios={active} summary={summary} />
          )}
          {!error && summary && <SummaryFooter summary={summary} />}
        </TabsContent>

        <TabsContent value="detailed">
          {error ? <p role="alert">{error}</p> : <DetailedOverview
            portfolioData={portfolioData}
            rebalanced={rebalanced}
            selectedPortfolio={selectedPortfolio}
          />}
        </TabsContent>
      </Tabs>
    </section>
  );
}

function PortfolioTable({
  portfolios,
  summary,
}: {
  portfolios: RebalancedPortfolio[];
  summary: RebalanceSummary;
}) {
  const { totalBuys, totalSells, totalCurrentValue, totalValueAfter: newTotalValue } = summary;

  return (
    <TooltipProvider>
    <div className="border border-border overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow className="bg-muted hover:bg-muted">
            <TableHead className="text-xs font-semibold uppercase tracking-wider">
              Portfolio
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
              Net action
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
          {portfolios.map((p) => {
            const currentPct =
              totalCurrentValue > 0
                ? p.currentValue / totalCurrentValue
                : 0;
            const valueAfter = p.detailed?.totalValueAfter ?? p.currentValue + p.action;
            const afterPct =
              newTotalValue > 0 ? valueAfter / newTotalValue : 0;
            const { text, className } = formatAction(p.action);

            const desired = p.desiredPositions ?? p.minPositions ?? 0;
            const currentPositions = p.sectors
              ?.filter((s) => s.name !== "Missing Positions")
              .reduce((sum, s) => sum + (s.positions?.length ?? s.positionCount ?? 0), 0) ?? 0;
            const { deficit, surplus } = computePositionDeviation(
              desired,
              currentPositions
            );

            return (
              <TableRow
                key={p.name}
                className={cn(
                  (deficit > 0 || surplus > 0) && "border-l-2 border-l-amber-500"
                )}
              >
                <TableCell className="font-medium">
                  <span className="flex items-center gap-1.5">
                    {p.name}
                    {(p.currentValue || 0) === 0 && (
                      <span className="text-xs text-cyan">
                        Empty - Needs Positions
                      </span>
                    )}
                    {deficit > 0 && (p.currentValue || 0) > 0 && (
                      <Tooltip>
                        <TooltipTrigger>
                          <span className="inline-block w-1.5 h-1.5 rounded-full bg-amber align-middle shrink-0" aria-hidden />
                        </TooltipTrigger>
                        <TooltipContent>
                          Needs {deficit} more position{deficit > 1 ? "s" : ""}
                        </TooltipContent>
                      </Tooltip>
                    )}
                    {surplus > 0 && (p.currentValue || 0) > 0 && (
                      <Tooltip>
                        <TooltipTrigger>
                          <span className="inline-block w-1.5 h-1.5 rounded-full bg-amber align-middle shrink-0" aria-hidden />
                        </TooltipTrigger>
                        <TooltipContent>
                          {surplus} over target
                        </TooltipContent>
                      </Tooltip>
                    )}
                  </span>
                </TableCell>
                <TableCell className="text-right">
                  <SensitiveValue>
                    {fmt.currency.format(p.currentValue || 0)}
                  </SensitiveValue>
                </TableCell>
                <TableCell className="text-right">
                  {fmt.percent.format(currentPct)}
                </TableCell>
                <TableCell className="text-right">
                  {fmt.percent.format((p.targetWeight || 0) / 100)}
                </TableCell>
                <TableCell className="text-right">
                  <SensitiveValue>
                    {fmt.currency.format(p.targetValue)}
                  </SensitiveValue>
                </TableCell>
                <TableCell className={`text-right ${className}`}>
                  <SensitiveValue>{text}</SensitiveValue>
                  {p.remainingGap !== 0 && (
                    <div className="text-xs text-muted-foreground">
                      {p.remainingGap > 0 ? "Below" : "Above"} target:{" "}
                      <SensitiveValue>{fmt.currency.format(Math.abs(p.remainingGap))}</SensitiveValue>
                    </div>
                  )}
                </TableCell>
                <TableCell className="text-right">
                  <SensitiveValue>
                    {fmt.currency.format(valueAfter)}
                  </SensitiveValue>
                </TableCell>
                <TableCell className="text-right">
                  {fmt.percent.format(afterPct)}
                </TableCell>
              </TableRow>
            );
          })}

          {/* Totals row */}
          <TableRow className="bg-muted/50 font-semibold">
            <TableCell>Total</TableCell>
            <TableCell className="text-right">
              <SensitiveValue>
                {fmt.currency.format(totalCurrentValue)}
              </SensitiveValue>
            </TableCell>
            <TableCell className="text-right">100%</TableCell>
            <TableCell className="text-right">100%</TableCell>
            <TableCell className="text-right">
              <SensitiveValue>
                {fmt.currency.format(
                  portfolios.reduce((s, p) => s + p.targetValue, 0)
                )}
              </SensitiveValue>
            </TableCell>
            <TableCell className="text-right text-xs">
              {totalBuys > 0 && (
                <span className="text-green">
                  Buy:{" "}
                  <SensitiveValue>
                    {fmt.currency.format(totalBuys)}
                  </SensitiveValue>
                </span>
              )}
              {totalBuys > 0 && totalSells > 0 && <br />}
              {totalSells > 0 && (
                <span className="text-red">
                  Sell:{" "}
                  <SensitiveValue>
                    {fmt.currency.format(totalSells)}
                  </SensitiveValue>
                </span>
              )}
              {totalBuys === 0 && totalSells === 0 && (
                <span className="text-muted-foreground">No action</span>
              )}
            </TableCell>
            <TableCell className="text-right">
              <SensitiveValue>
                {fmt.currency.format(newTotalValue)}
              </SensitiveValue>
            </TableCell>
            <TableCell className="text-right">100%</TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </div>
    </TooltipProvider>
  );
}

function RebalancePlanSkeleton() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-10 w-80" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}
