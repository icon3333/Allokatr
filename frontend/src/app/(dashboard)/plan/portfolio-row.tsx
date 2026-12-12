"use client";

import React, { useMemo } from "react";
import { NumberInput } from "@/components/ui/number-input";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { SensitiveValue } from "@/components/domain/anonymous-mode";
import {
  computePortfolioAmount,
  computeEvenSplitWeight,
  computePositionDeviation,
  formatCurrencyRaw,
} from "@/lib/builder-calc";
import { PositionTable } from "./position-table";
import type {
  BuilderPortfolio,
  BuilderRealPosition,
  BuilderPlaceholderPosition,
  PortfolioCompany,
  SortOptions,
} from "@/types/builder";

interface PortfolioRowProps {
  portfolio: BuilderPortfolio;
  expanded: boolean;
  onToggleExpanded: () => void;
  totalInvestableCapital: number;
  minPositions: number;
  effectivePositions: number;
  currentPositions: number;
  placeholder: BuilderPlaceholderPosition | null;
  availableCompanies: PortfolioCompany[];
  sortOptions: SortOptions;
  onSortChange: (opts: SortOptions) => void;
  onSetAllocation: (value: number) => void;
  onSetDesiredPositions: (value: number) => void;
  onSetEvenSplit: (value: boolean) => void;
  onAddPosition: () => void;
  onRemovePosition: (companyId: number) => void;
  onSetPositionWeight: (companyId: number, weight: number) => void;
  onSetSelectedPosition: (value: string) => void;
}

export const PortfolioRow = React.memo(function PortfolioRow({
  portfolio,
  expanded,
  onToggleExpanded,
  totalInvestableCapital,
  minPositions,
  effectivePositions,
  currentPositions,
  placeholder,
  availableCompanies,
  sortOptions,
  onSortChange,
  onSetAllocation,
  onSetDesiredPositions,
  onSetEvenSplit,
  onAddPosition,
  onRemovePosition,
  onSetPositionWeight,
  onSetSelectedPosition,
}: PortfolioRowProps) {
  const selectedCompany = portfolio.selectedPosition ?? "";
  const portfolioAmount = computePortfolioAmount(
    portfolio.allocation,
    totalInvestableCapital
  );

  const desiredBelow = (portfolio.desiredPositions ?? minPositions) < minPositions;
  const currentOffTarget = computePositionDeviation(
    effectivePositions,
    currentPositions
  ).offTarget;

  const realPositions = useMemo(
    () =>
      portfolio.positions.filter(
        (p): p is BuilderRealPosition => !p.isPlaceholder
      ),
    [portfolio.positions]
  );

  return (
    <div className="border border-border bg-card overflow-hidden">
      {/* Collapsed strip */}
      <div className="flex flex-wrap items-center gap-3 px-4 py-3">
      <button
        type="button"
        aria-expanded={expanded}
        onClick={onToggleExpanded}
        className="flex flex-1 items-center gap-3 text-left hover:bg-muted/50 transition-colors"
      >
        <span aria-hidden className="text-ink-2 leading-none w-3 inline-block shrink-0">
          {expanded ? "▴" : "▾"}
        </span>
        <span className="flex-1 font-medium text-sm">{portfolio.name}</span>
      </button>

        <div className="flex flex-wrap items-center gap-4 text-sm tabular-nums">
          {/* Allocation % */}
          <div
            className="flex items-center gap-1"
            onClick={(e) => e.stopPropagation()}
          >
            <NumberInput
              decimal
              min={0}
              max={100}
              zeroAsEmpty
              inputMode="decimal"
              aria-label={`Allocation percent for ${portfolio.name}`}
              className="w-16 text-right text-sm"
              value={portfolio.allocation}
              onCommit={onSetAllocation}
            />
            <span className="text-muted-foreground">%</span>
          </div>

          {/* Amount */}
          <span className="w-24 text-right text-muted-foreground">
            <SensitiveValue>{formatCurrencyRaw(portfolioAmount)}</SensitiveValue>
          </span>

          {/* Desired Positions */}
          <div
            className="flex items-center gap-1"
            onClick={(e) => e.stopPropagation()}
          >
            <span className="text-xs text-muted-foreground">Target:</span>
            <NumberInput
              integer
              min={1}
              inputMode="numeric"
              aria-label={`Target positions for ${portfolio.name}`}
              className={`w-14 text-right text-sm ${desiredBelow ? "border-amber-400/50 text-amber-400" : ""}`}
              value={portfolio.desiredPositions ?? minPositions}
              onCommit={onSetDesiredPositions}
            />
            <span className="text-muted-foreground">#</span>
          </div>

          {/* Current Positions */}
          <span
            className={`w-20 text-right text-xs ${currentOffTarget ? "text-red" : "text-muted-foreground"}`}
          >
            {currentPositions} current
          </span>
        </div>
      </div>

      {/* Expanded content */}
      {expanded && (
        <div className="border-t border-border/30 px-4 py-4 space-y-4">
          {/* Add position row */}
          <div className="flex items-center gap-2">
            <div className="flex-1">
              <Select
                value={selectedCompany}
                onValueChange={(v) => {
                  if (v) onSetSelectedPosition(v);
                }}
              >
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Select a company to add..." />
                </SelectTrigger>
                <SelectContent>
                  {availableCompanies.map((c) => (
                    <SelectItem key={c.id} value={String(c.id)}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button
              size="sm"
              variant="outline"
              disabled={!selectedCompany}
              onClick={() => onAddPosition()}
            >
              + Add
            </Button>
          </div>

          {/* Even split checkbox */}
          <div className="flex items-center gap-2">
            <Checkbox
              checked={portfolio.evenSplit}
              onCheckedChange={(checked) => onSetEvenSplit(checked === true)}
            />
            <label className="text-sm text-muted-foreground">
              Even split
              {portfolio.evenSplit && (
                <span className="ml-1 text-xs text-cyan">
                  (max {computeEvenSplitWeight(effectivePositions).toFixed(1)}%
                  per position)
                </span>
              )}
            </label>
          </div>

          {/* Position table */}
          <PositionTable
            positions={realPositions}
            placeholder={placeholder}
            allocation={portfolio.allocation}
            totalInvestableCapital={totalInvestableCapital}
            evenSplit={portfolio.evenSplit}
            sortOptions={sortOptions}
            onSortChange={onSortChange}
            onRemove={onRemovePosition}
            onWeightChange={onSetPositionWeight}
          />
        </div>
      )}
    </div>
  );
});
