"use client";

import { PlanLink } from "@/components/shell/plan-link";
import { flushPlanChanges } from "@/hooks/use-page-persistence";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, useSyncExternalStore } from "react";
import { useTheme } from "next-themes";
import { cn } from "@/lib/utils";
import { useAnonymousMode } from "@/components/domain/anonymous-mode";
import { useApiQuery } from "@/lib/api-cache";
import { parseServerTimestampMs } from "@/lib/enrich-calc";
import { classifyStaleness } from "@/lib/staleness";
import type { PortfolioMetrics } from "@/types/overview";
import { LiveDot } from "./LiveDot";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
} from "@/components/ui/dropdown-menu";

const ROW2_GROUPS = [
  [{ href: "/", label: "Overview" }, { href: "/enrich", label: "Holdings" }],
  [
    { href: "/performance", label: "Performance" },
    { href: "/concentrations", label: "Concentrations" },
  ],
  [
    { href: "/plan", label: "Plan" },
    { href: "/review", label: "Review" },
  ],
  [{ href: "/simulator", label: "Simulator" }],
];

// Pages that read `?portfolio=` — the param is carried across them so a
// selected portfolio survives tab switches.
const PORTFOLIO_PARAM_ROUTES = [
  "/enrich",
  "/concentrations",
  "/performance",
  "/plan",
];

function isTabActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname.startsWith(href);
}

function NavTabs({ portfolioId }: { portfolioId: string | null }) {
  const pathname = usePathname();

  const hrefFor = (href: string) =>
    portfolioId && PORTFOLIO_PARAM_ROUTES.includes(href)
      ? `${href}?portfolio=${encodeURIComponent(portfolioId)}`
      : href;

  return (
    <>
      {ROW2_GROUPS.map((group, gi) => (
        <div
          key={gi}
          className={cn(
            "flex shrink-0 items-stretch",
            gi > 0 && "border-l border-rule-2",
          )}
        >
          {group.map((tab) => {
            const active = isTabActive(pathname, tab.href);
            return (
              <PlanLink
                key={tab.href}
                href={hrefFor(tab.href)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "px-2 lg:px-4 h-8 inline-flex items-center font-mono uppercase text-chrome tracking-[0.1em] transition-colors duration-[80ms]",
                  active
                    ? "text-cyan border-b-2 border-cyan -mb-px"
                    : "text-ink-2 hover:text-ink",
                )}
              >
                {tab.label}
              </PlanLink>
            );
          })}
        </div>
      ))}
    </>
  );
}

// useSearchParams() suspends during prerender (same pattern as the
// PortfolioPicker), so the param-aware tabs sit behind Suspense with a
// param-less fallback that renders identical chrome.
function NavTabsWithParams() {
  const searchParams = useSearchParams();
  return <NavTabs portfolioId={searchParams.get("portfolio")} />;
}

function useNowEvery30s(): number {
  const [now, setNow] = useState<number>(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(id);
  }, []);
  return now;
}

const subscribeToHydration = () => () => {};

export function Masthead() {
  const { isAnonymous, toggle: toggleAnonymous } = useAnonymousMode();
  const { resolvedTheme, setTheme } = useTheme();
  const router = useRouter();
  const now = useNowEvery30s();
  const metricsQuery = useApiQuery<PortfolioMetrics>("/portfolio_metrics");

  // Render-time-stable timestamp for SSR/hydration: only render the time on
  // the client to avoid mismatches.
  const mounted = useSyncExternalStore(subscribeToHydration, () => true, () => false);
  const valuation = classifyStaleness(
    parseServerTimestampMs(metricsQuery.data?.last_update ?? null),
    now,
  );
  const valuationLabel = mounted ? valuation.label : "VALUATION · EUR";

  return (
    <header className="sticky top-0 z-40 w-full border-b border-rule bg-bg">
      {/* Row 1 — 40px */}
      <div className="flex min-h-10 flex-wrap items-stretch bg-bg-1 border-b border-rule">
        {/* Brand */}
        <div className="flex items-center gap-2 px-3">
          <span
            aria-hidden
            className="inline-block w-[10px] h-[10px] bg-cyan"
          />
          <span className="font-mono font-bold uppercase text-chrome tracking-[0.12em] text-cyan">
            ALLOKATR
          </span>
        </div>

        {/* Spacer */}
        <div className="flex-1 border-l border-rule" />

        {/* Live */}
        <div className="order-last flex w-full items-center gap-2 px-3 border-l border-rule sm:order-none sm:w-auto">
          <LiveDot level={mounted ? valuation.level : "disconnected"} />
          <span className="font-mono uppercase text-chrome tracking-[0.06em] text-ink-2">
            {valuationLabel}
          </span>
        </div>

        {/* Anon toggle */}
        <button
          type="button"
          onClick={toggleAnonymous}
          aria-pressed={isAnonymous}
          className={cn(
            "flex items-center px-3 border-l border-rule font-mono uppercase text-chrome tracking-[0.06em] transition-colors duration-[80ms]",
            isAnonymous
              ? "text-cyan bg-bg-3"
              : "text-ink-2 bg-transparent hover:text-ink",
          )}
        >
          ANON
        </button>

        {/* Theme toggle */}
        <button
          type="button"
          onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
          aria-label="Toggle theme"
          aria-pressed={mounted ? resolvedTheme === "light" : false}
          className="flex items-center px-3 border-l border-rule font-mono uppercase text-chrome tracking-[0.06em] text-ink-2 bg-transparent hover:text-ink transition-colors duration-[80ms]"
        >
          {mounted ? (resolvedTheme === "dark" ? "DARK" : "LIGHT") : "DARK"}
        </button>

        {/* Kebab */}
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <button
                type="button"
                aria-label="More actions"
                className="flex items-center justify-center w-8 border-l border-rule text-ink-2 hover:text-ink hover:bg-bg-2 transition-colors duration-[80ms]"
              />
            }
          >
            <span aria-hidden className="text-[14px] leading-none">⋮</span>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" sideOffset={4}>
            <DropdownMenuItem onClick={async () => {
              if (await flushPlanChanges() !== false) router.push("/account");
            }}>
              Account settings
            </DropdownMenuItem>
            <DropdownMenuItem
              onClick={async () => {
                if (await flushPlanChanges() === false) return;
                try {
                  await fetch("/auth/logout", {
                    method: "POST",
                    credentials: "include",
                  });
                } finally {
                  window.location.reload();
                }
              }}
            >
              Switch account
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <nav aria-label="Portfolio" className="flex flex-wrap items-stretch bg-bg-1 border-b border-rule">
        <Suspense fallback={<NavTabs portfolioId={null} />}>
          <NavTabsWithParams />
        </Suspense>
      </nav>
    </header>
  );
}
