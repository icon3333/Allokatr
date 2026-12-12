"use client";

import React, { useState, useRef, useCallback } from "react";
import { useFlushOnUnmount } from "@/hooks/use-flush-on-unmount";
import { TableCell, TableRow } from "@/components/ui/table";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { formatSimValue, parseSimValue } from "@/lib/simulator-calc";
import type { SimulatorItem, PortfolioOption } from "@/types/simulator";

interface Props {
  item: SimulatorItem;
  showPortfolioCol: boolean;
  /** Stable reference from the hook — only changes when portfolios refetch. */
  portfolios: PortfolioOption[];
  updateItem: (id: string, updates: Partial<SimulatorItem>) => void;
  updateItemValue: (
    id: string,
    field: "value" | "targetPercent",
    rawValue: number
  ) => void;
  deleteItem: (id: string) => void;
}

// Memoized: a row only re-renders when its OWN `item` (or the shared
// primitives/stable callbacks) changes — editing one row no longer re-renders
// every other row's heavy Select/Input/Tooltip subtree.
export const ItemsTableRow = React.memo(function ItemsTableRow({
  item,
  showPortfolioCol,
  portfolios,
  updateItem,
  updateItemValue,
  deleteItem,
}: Props) {
  return (
    <TableRow className="group">
      {/* Ticker */}
      <TableCell>
        <div className="flex items-center gap-1.5">
          {item.ticker !== "—" ? (
            <Badge
              variant="outline"
              className="font-mono text-xs text-cyan-400 border-cyan-400/30"
            >
              {item.ticker}
            </Badge>
          ) : (
            <span className="text-xs text-muted-foreground">—</span>
          )}
          {item.existsInPortfolio && (
            <span className="text-micro text-muted-foreground" title="Exists in portfolio">
              ●
            </span>
          )}
        </div>
      </TableCell>

      {/* Name */}
      <TableCell>
        <InlineTextInput
          value={item.name}
          placeholder="Name"
          onCommit={(v) => updateItem(item.id, { name: v })}
        />
      </TableCell>

      {/* Portfolio */}
      {showPortfolioCol && (
        <TableCell>
          <Select
            value={item.portfolio_id ? String(item.portfolio_id) : "none"}
            onValueChange={(v) => {
              if (!v) return;
              updateItem(item.id, {
                portfolio_id: v === "none" ? null : parseInt(v),
              });
            }}
          >
            <SelectTrigger className="h-7 text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">—</SelectItem>
              {portfolios.map((p) => (
                <SelectItem key={p.id} value={String(p.id)}>
                  {p.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </TableCell>
      )}

      {/* Sector */}
      <TableCell>
        <InlineTextInput
          value={item.sector === "—" ? "" : item.sector}
          placeholder="—"
          onCommit={(v) => updateItem(item.id, { sector: v || "—" })}
        />
      </TableCell>

      {/* Thesis */}
      <TableCell>
        <InlineTextInput
          value={item.thesis === "—" ? "" : item.thesis}
          placeholder="—"
          onCommit={(v) => updateItem(item.id, { thesis: v || "—" })}
        />
      </TableCell>

      {/* Country */}
      <TableCell>
        <InlineTextInput
          value={item.country === "—" ? "" : item.country}
          placeholder="—"
          onCommit={(v) => updateItem(item.id, { country: v || "—" })}
        />
      </TableCell>

      {/* EUR */}
      <TableCell className="text-right">
        <InlineNumberInput
          value={item.value}
          prefix="€"
          onCommit={(v) => updateItemValue(item.id, "value", v)}
        />
      </TableCell>

      {/* % */}
      <TableCell className="text-right">
        <div className="flex items-center justify-end gap-1">
          {item.targetWarning && (
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger>
                  <span className="inline-block w-1.5 h-1.5 rounded-full bg-amber align-middle" aria-hidden />
                </TooltipTrigger>
                <TooltipContent side="left" className="max-w-[200px]">
                  <p className="text-xs">{item.targetWarning}</p>
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>
          )}
          <InlineNumberInput
            value={item.targetPercent}
            suffix="%"
            onCommit={(v) => updateItemValue(item.id, "targetPercent", v)}
          />
        </div>
      </TableCell>

      {/* Delete */}
      <TableCell>
        <button
          onClick={() => deleteItem(item.id)}
          aria-label="Remove"
          className="opacity-0 group-hover:opacity-100 transition-opacity text-ink-2 hover:text-ink leading-none text-[14px]"
        >
          ×
        </button>
      </TableCell>
    </TableRow>
  );
});

// ---------------------------------------------------------------------------
// Inline text input
// ---------------------------------------------------------------------------

function InlineTextInput({
  value,
  placeholder,
  onCommit,
}: {
  value: string;
  placeholder: string;
  onCommit: (value: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const inputRef = useRef<HTMLInputElement>(null);

  const commit = useCallback(() => {
    setEditing(false);
    if (draft !== value) onCommit(draft);
  }, [draft, value, onCommit]);

  // Flush a pending edit if a virtualized row unmounts before onBlur fires.
  useFlushOnUnmount(() => {
    if (editing && draft !== value) onCommit(draft);
  });

  if (!editing) {
    return (
      <span
        className={cn(
          "text-sm cursor-pointer hover:text-foreground truncate block max-w-[150px]",
          !value && "text-muted-foreground"
        )}
        onClick={() => {
          setDraft(value);
          setEditing(true);
          setTimeout(() => inputRef.current?.focus(), 0);
        }}
      >
        {value || placeholder}
      </span>
    );
  }

  return (
    <Input
      ref={inputRef}
      className="h-7 text-sm"
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") commit();
        if (e.key === "Escape") {
          setDraft(value);
          setEditing(false);
        }
      }}
    />
  );
}

// ---------------------------------------------------------------------------
// Inline number input (EUR / %)
// ---------------------------------------------------------------------------

function InlineNumberInput({
  value,
  prefix,
  suffix,
  onCommit,
}: {
  value: number;
  prefix?: string;
  suffix?: string;
  onCommit: (value: number) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const edited = useRef(false);

  const display =
    value > 0
      ? `${prefix || ""}${formatSimValue(value)}${suffix || ""}`
      : `${prefix || ""}0${suffix || ""}`;

  // Retyping the calculated EUR amount also means switching to fixed EUR.
  const commit = useCallback(() => {
    setEditing(false);
    if (edited.current) onCommit(parseSimValue(draft));
    edited.current = false;
  }, [draft, onCommit]);

  // Flush a pending edit if a virtualized row unmounts before onBlur fires.
  useFlushOnUnmount(() => {
    if (editing && edited.current) onCommit(parseSimValue(draft));
  });

  if (!editing) {
    return (
      <span
        className="text-sm cursor-pointer hover:text-foreground tabular-nums"
        onClick={() => {
          edited.current = false;
          setDraft(value > 0 ? formatSimValue(value) : "");
          setEditing(true);
          setTimeout(() => {
            inputRef.current?.focus();
            inputRef.current?.select();
          }, 0);
        }}
      >
        {display}
      </span>
    );
  }

  return (
    <Input
      ref={inputRef}
      className="h-7 text-sm text-right w-[90px]"
      value={draft}
      onChange={(e) => {
        edited.current = true;
        setDraft(e.target.value);
      }}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") commit();
        if (e.key === "Escape") {
          edited.current = false;
          setEditing(false);
        }
      }}
    />
  );
}
