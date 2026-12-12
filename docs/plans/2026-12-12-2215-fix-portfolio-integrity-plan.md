---
title: Portfolio integrity from import to monthly decisions
type: fix
date: 2026-12-12
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-brainstorm
execution: code
---

# Portfolio integrity from import to monthly decisions

## Goal Capsule

Users can enter Allokatr, preserve and recover an account, and trace amounts through a simulation, plan and review down to the final checklist. Approved scope: [audit F01–F25](../2026-12-12-takeover-audit.md), including removal of unsupported `replace_all`. Verify locally using synthetic data.

## Product Contract

### Summary and problem

The current tests pass even when the first dashboard load fails, restore silently loses data and position-level actions disagree with the portfolio budget. Make these outcomes observable through existing user workflows and protect them with regression checks.

### Requirements

- R1. A malformed, conflicting or unprotected account replacement must make no changes. Destructive operations require safe backups. Account exports round-trip account-owned data across different IDs, preserving history, source, overrides, targets, simulations and cash. Complete legacy 1.0 exports remain readable with explicit limitations. No shared quote overwrites or invented freshness.
- R2. Only add and broker-scoped replace are supported. Explain effects before upload, preserve keyboard access, track one job through delays, close/reopen and handoff failure. Report committed imports honestly. Bound local lookup and progress overhead.
- R3. Financial inputs must be valid finite domain values. All three modes reconcile global actions, detail, explicit gaps and remaining money to the cent. Honor caps, exclusions and zero targets. Existing-only uses sales, new-only never sells. Use the same allocation policy in Review.
- R4. Only ready or explicitly overridden reviews allow actionable decisions and export. Use frozen holdings and appropriate funding to limit sales and buys. Custom EUR valuations carry their own timestamps and invalidate changed drafts; ordinary market changes stay frozen. Show final decisions and units consistently, export July R22 fields, and expose July R10/R24–26 comparison and follow-up. Never rewrite completed reviews.
- R5. Resolve valid account selection before protected reads. Offer recovery from missing accounts and errors. Only current responses may populate caches. Empty dashboards guide users to the next action.
- R6. Overlay uses holdings plus cash consistently, including cash-only. Saved EUR amounts stay fixed, deliberate percentage targets recalculate. No silent loss of unsupported Sandbox weights on transfer to Plan.
- R7. Keep existing Flask/Next and SQLite contracts, local single-user operation, UTC semantics and UI conventions. Correct drift in documentation and tooling; exercise the regressions in automated checks.

### Acceptance and boundaries

The [ticket register](../tickets/portfolio-integrity.md) incorporates each corresponding audit row's verification example as a required acceptance test. For suspected findings, first reproduce at the stated boundary; record counterevidence instead of changing correct behavior. Check Flask HTTP with isolated SQLite, the real allocation tree and persisted review API, Next browser workflows, public API cache operations, simulator calculations and CSV serialization. Run focused regressions, complete suites, lint, production build, smoke on fresh and synthetic copy, and browser scenarios. Review combined changes against this contract.

### Non-goals

No external integrations, real trading, redesign, new infrastructure, tax accounting, concurrency changes to external price fetching (F26), or changes to the underlying investment strategy. An account JSON transfer is not a full SQLite backup. Keep old results readable and preserve broker-specific ownership.
