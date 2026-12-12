# Local tickets · portfolio integrity

[Spec and public test boundaries](../plans/2026-12-12-2215-fix-portfolio-integrity-plan.md) · [Finding register](../2026-12-12-takeover-audit.md)

Each ticket owns the acceptance examples and verification method in its linked finding row, in addition to the checks below. Dependencies are integration prerequisites. F26 is explicitly deferred in the audit.

|Ticket|Finding / spec|Outcome and observable acceptance check|Depends on|Status|
|---|---|---|---|---|
|T01|F01 R1|Reject invalid account files before deletion; compare DB before/after HTTP rejection.|None|Verified · test_account_snapshot invalid files and rollback|
|T03|F03 R1|Keep valid snapshots through rapid writes and cleanup; exercise retention and bad settings.|None|Verified · test_backup_safety (10)|
|T02|F02 R1|Abort protected writes on failed backup or active import; retry when clear.|T03|Verified · test_account_snapshot writer reservation and protected writes|
|T04|F04 R1|Download a valid, account-scoped archive from Account; inspect attachment.|None|Verified · authenticated browser download and account isolation test|
|T05|F05 R1|Restore current and legacy files without silent loss; compare round-trip after ID changes.|T01 T02 T04|Verified · cross-account HTTP, subsequent broker replace, browser settings, overlay, job and draft after restore|
|T06|F06 R2|Reject unsafe CSV modes before starting a job or touching holdings; verify mixed sources.|None|Verified · test_csv_import_db mode and ownership cases|
|T07|F07 R3|Reject invalid amounts at HTTP entry and verify subsequent reads remain valid JSON.|None|Verified · test_api_http cash, manual, batch, simulator and Plan amount/mode checks|
|T08|F08 R3|Reconcile constrained Plan and Review actions through real allocation and HTTP fixtures.|None|Verified · test_rebalance_service caps, cents and exclusions; test_plan_and_review_use_same_funded_targets; Chrome €200 unallocated|
|T09|F09 R4|Prevent unfunded purchases and overselling at decision/completion; exercise valid alternatives.|None|Verified · test_monthly_review_service frozen funding and legacy decisions|
|T10|F10 R4|Enforce readiness override for actionable decisions and CSV; check persistence and revocation.|None|Verified · persisted override HTTP, review page and CSV tests|
|T11|F11 R4|Use custom EUR provenance consistently; verify FX independence and stale draft conflict.|None|Verified · custom metrics HTTP and stale edit tests|
|T12|F12 R5|Open dashboard without first-load 401s; recover selection/create via browser.|None|Verified · Chrome fresh, failure/retry, empty and multiple accounts; stale session HTTP|
|T13|F13 R2|Resume a delayed upload and retry handoff exactly once without posting again.|None|Verified · csv-upload-state delayed POST, transient error and failed handoff; Chrome close/reopen|
|T14|F14 R2|Operate upload by keyboard and see accurate consequences for destructive choices.|T13|Verified · Chrome Enter opens chooser and replace warning; inspected Account confirmations|
|T15|F15 R2|Fail quote stage after commit; show partial receipt and recover Review without reinsertion.|None|Verified · test_batch_pipeline_integration, HTTP recovery and Chrome receipt with price warning|
|T16|F16 R2|Measure large fixture import, verify bounded SQL and no self-lock or retained job state.|T15|Verified · test_slow_csv_sql_budget: 10/500 positions, 9 SELECTs each, 1.057/1.077s including 1.05s pause; cancellation/rollback tests|
|T17|F17 R5|Verify latest GET wins across invalidations, races and remounts via deferred promises.|None|Verified · 17 api-cache tests and conditional HTTP 304|
|T18|F18 R6|Display the entered percentage with cash; test cash-only and Sandbox separately.|None|Verified · simulator-calc and test_simulator_allocations|
|T19|F19 R6|Round-trip EUR and percentage intent through save/load including legacy items.|T18|Verified · simulator-calc reload tests and Chrome €100/€50 save and reload|
|T20|F20 R6|Make unheld target visible or reject unsupported transfer before changing Plan.|None|Verified · apply-to-plan tests reject synthetic and stale identifiers; Chrome blocked a 40% unheld target and persisted Plan stayed identical|
|T21|F21 R4|Display and export the same final decisions, units, weights and snapshot identifiers.|T10|Verified · monthly-review-export and monthly-review-page tests|
|T22|F22 R4|Show identifiable changes and follow-up across imports; verify ambiguous and moved cases.|None|Verified · portfolio-scoped comparison, ambiguous follow-up and review page tests|
|T23|F23 R5|Guide empty Enrich/Performance users with readable labels and valid links; verify in browser.|None|Verified · Chrome empty and populated pages including €80 outside a named portfolio|
|T24|F24 R7|Preserve UTC storage and parsing, fix stale docs/tooling; check warnings and database boots.|T03|Verified · full suite with deprecations as errors and 18 startup checks|
|T25|F25 R7|Run first-load and download/restore regression checks plus lint/build in CI; run locally.|T05 T12|Verified locally · workflow updated; GitHub Actions not run|

## Local delivery · 2026-12-12

Branch `fix/portfolio-integrity`, based on `cf7a8c8`. F26 remains deferred: measure provider latency, failures and throttling before changing quote concurrency.

Python 3.12, Node 22, isolated `APP_DATA_DIR` and `DATABASE_URL`, synthetic fixtures only:

- `PYTHONWARNINGS=error::DeprecationWarning ./test.sh`: 488 pytest tests and 5 subtests, TypeScript, 220 Vitest tests in 19 files.
- `npm run lint` and `NEXT_TELEMETRY_DISABLED=1 npm run build` in `frontend/`: passed.
- `SECRET_KEY=local-smoke-only venv/bin/python scripts/smoke.py --db "$D/browser.db"`: 18 passed, fresh database and copy of a synthetic database. `$D` was the temporary test directory.
- `PLAYWRIGHT_CHANNEL=chrome venv/bin/python -m tests.browser_account` with Playwright available on `PYTHONPATH`: real Next production build and Flask, isolated account, quote stage deliberately interrupted.
- `tests/browser_concentrations.py`: 11 Chrome scenarios passed against Next on 3301 with API interception; local launch selected `channel="chrome"` in memory.
- `git diff --check`: passed.

Integration review covered R1–R7, including five independent passes on reuse, quality, efficiency, comments and test value. Corrections included checking failed backup returns on batch and portfolio edits, parsing archives before reserving SQLite's writer, preserving active-job conflict priority, sharing validation and identity rules, and showing unassigned holdings in Performance. The separate formal multi-agent review could not run with a bounded blocking collector in this host. No cross-model review, external price benchmarking, live-account verification or remote CI.
