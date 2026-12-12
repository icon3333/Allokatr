"use client";

import { SensitiveValue } from "@/components/domain/anonymous-mode";
import { eur } from "@/lib/format";
import type { RebalanceSummary } from "@/types/portfolio";

interface SummaryFooterProps {
  summary: RebalanceSummary;
}

export function SummaryFooter({
  summary,
}: SummaryFooterProps) {
  const { totalCurrentValue, totalBuys, totalSells, totalValueAfter, unallocated } = summary;
  const netCapital = totalBuys - totalSells;

  return (
    <div className="border border-border bg-card p-4 space-y-1.5 text-sm">
      <Row label="Portfolio Value">
        <SensitiveValue>{eur(totalCurrentValue)}</SensitiveValue>
      </Row>

      {netCapital > 0 && (
        <Row label="New Capital Required">
          <span className="text-green">
            <SensitiveValue>{eur(netCapital)}</SensitiveValue>
          </span>
        </Row>
      )}

      <Row label="New Portfolio Value">
        <SensitiveValue>{eur(totalValueAfter)}</SensitiveValue>
      </Row>

      <Row label="Unallocated cash">
        <SensitiveValue>{eur(unallocated)}</SensitiveValue>
      </Row>

      {(totalBuys > 0 || totalSells > 0) && (
        <Row label="Total Transactions">
          {totalBuys > 0 && (
            <span className="text-green">
              Buy: <SensitiveValue>{eur(totalBuys)}</SensitiveValue>
            </span>
          )}
          {totalBuys > 0 && totalSells > 0 && (
            <span className="text-muted-foreground mx-1">|</span>
          )}
          {totalSells > 0 && (
            <span className="text-red">
              Sell: <SensitiveValue>{eur(totalSells)}</SensitiveValue>
            </span>
          )}
        </Row>
      )}
    </div>
  );
}

function Row({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-muted-foreground">{label}:</span>
      <span className="font-medium">{children}</span>
    </div>
  );
}
