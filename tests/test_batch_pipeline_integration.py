"""
End-to-end integration test through the REAL batch price pipeline:
start_batch_process -> _run_batch_job -> _run_batch_async -> _get_batch_pool
-> executor.submit(_process_single_identifier_with_context, app, identifier)
-> get_isin_data -> get_exchange_rate -> ExchangeRateRepository (query_db).

Coverage gap found via adversarial review of 8e985b4/0054f16: the existing
unit tests (test_bulk_price_warm.py, test_batch_async_context.py) only call
internal functions directly — none of them drives the actual persistent
ThreadPoolExecutor, the real _run_batch_job -> _run_batch_async call chain
that threads `app` through to each pool task, or the real get_isin_data's
own internal FX-conversion call (they mock get_isin_data away entirely). A
regression that reverted _run_batch_async's executor.submit(...) call
signature, dropped `app` from the _run_batch_job -> _run_batch_async call,
or reintroduced the missing-app-context bug inside the real get_isin_data
call chain would pass all of them.

Only the network boundary (_fetch_yfinance_data_robust) is mocked — the
DB-touching FX-conversion path, the pool wiring, and the write path are all
real, so this doubles as regression coverage for that whole chain.
"""
import time
import json

import pytest

import app.db_manager as db_manager
from app.cache import cache
from app.utils.batch_processing import (
    ASYNC_THRESHOLD,
    get_job_status,
    start_batch_process,
)
from tests.conftest import seed_account, seed_rate


@pytest.fixture(autouse=True)
def _isolate_background_db_path(app):
    """
    get_background_db() (used by the write path inside the real pool
    workers) caches the resolved sqlite path in a module-level global on
    first use, so persistent-pool workers can find the DB without needing
    an app context of their own. Point it at this test's db and restore
    afterward so it can't leak into a later test in the same process.
    """
    original = db_manager._db_path
    from app.utils.db_utils import close_thread_conn

    close_thread_conn()
    db_manager.set_db_path(
        app.config['SQLALCHEMY_DATABASE_URI'].replace('sqlite:///', ''))
    yield
    close_thread_conn()
    db_manager._db_path = original


@pytest.fixture(autouse=True)
def _init_cache(app):
    """get_isin_data() and the (non-critical) auto-categorize step both
    read the Flask-Caching cache, which is per-app-instance state."""
    cache.init_app(app, config={'CACHE_TYPE': 'SimpleCache'})
    with app.app_context():
        cache.clear()


def _wait_for_job(app, job_id, timeout=5.0):
    deadline = time.monotonic() + timeout
    with app.app_context():
        while time.monotonic() < deadline:
            status = get_job_status(job_id)
            if status.get('status') in ('completed', 'error', 'db_error'):
                return status
            time.sleep(0.02)
    raise AssertionError(f"job {job_id} did not complete within {timeout}s")


def _mock_robust_fetch(monkeypatch, price, currency, country):
    """
    Stub the network boundary two layers below get_isin_data
    (get_isin_data -> fetch_price_with_crypto_fallback ->
    _fetch_yfinance_data_robust), so get_isin_data's OWN logic — including
    its internal get_exchange_rate() call for non-EUR currencies, the exact
    path that needed the app-context fix — runs for real. Patched on the
    yfinance_utils module object since fetch_price_with_crypto_fallback
    re-imports it fresh on every call.
    """
    from app.utils import yfinance_utils

    monkeypatch.setattr(
        yfinance_utils, "_fetch_yfinance_data_robust",
        lambda identifier: {"price": price, "currency": currency, "country": country},
    )
    # get_isin_data also auto-categorizes each identifier, which calls
    # get_yfinance_info() -> yf.Ticker(...).info — a SECOND real network round
    # trip the price stub above does not cover. For synthetic tickers it 404s
    # per identifier and can push the async job past this test's 5s deadline
    # (the source of its intermittent failures). Stub it to a no-category result
    # so the pipeline stays fully offline; investment_type is not asserted here.
    monkeypatch.setattr(
        yfinance_utils, "get_yfinance_info",
        lambda identifier: {},
    )


def test_successful_csv_job_invalidates_before_review_and_returns_review_id(
    app, db, monkeypatch
):
    import app.utils.batch_processing as batch_processing
    import app.utils.portfolio_processing as portfolio_processing
    import app.services.monthly_review_service as monthly_review_service

    account_id = seed_account(db, "csv-review-owner")
    db.execute(
        """INSERT INTO background_jobs
           (id, name, account_id, status, progress, total, result)
           VALUES ('csv-review-job', 'csv_upload', ?, 'processing', 0, 100, '{}')""",
        [account_id],
    )
    db.commit()
    calls = []
    monkeypatch.setattr(
        portfolio_processing,
        "process_csv_data_background",
        lambda *args, **kwargs: (True, "ok", {"format": "parqet"}),
    )
    monkeypatch.setattr(
        "app.routes.portfolio_data_api.invalidate_portfolio_cache",
        lambda owned_account_id: calls.append(("invalidate", owned_account_id)),
    )
    monkeypatch.setattr(
        monthly_review_service,
        "create_draft",
        lambda owned_account_id, source_job_id=None, receipt=None: (
            calls.append(("review", owned_account_id, source_job_id, receipt)),
            {"id": 42},
        )[1],
    )

    batch_processing._run_csv_job(
        app, account_id, "csv", "csv-review-job", filename="july.csv"
    )

    row = db.execute(
        "SELECT status, result FROM background_jobs WHERE id = 'csv-review-job'"
    ).fetchone()
    receipt = json.loads(row["result"])
    assert [call[0] for call in calls] == ["invalidate", "review"]
    assert row["status"] == "completed"
    assert receipt["review_id"] == 42
    assert receipt["review_creation"]["status"] == "created"


def test_csv_review_failure_keeps_import_completed_and_reports_retry_token(
    app, db, monkeypatch
):
    import app.utils.batch_processing as batch_processing
    import app.utils.portfolio_processing as portfolio_processing
    import app.services.monthly_review_service as monthly_review_service

    account_id = seed_account(db, "csv-review-retry")
    db.execute(
        """INSERT INTO background_jobs
           (id, name, account_id, status, progress, total, result)
           VALUES ('csv-review-fail', 'csv_upload', ?, 'processing', 0, 100, '{}')""",
        [account_id],
    )
    db.commit()
    monkeypatch.setattr(
        portfolio_processing,
        "process_csv_data_background",
        lambda *args, **kwargs: (True, "ok", {"format": "ibkr"}),
    )
    monkeypatch.setattr(
        "app.routes.portfolio_data_api.invalidate_portfolio_cache", lambda account_id: None
    )
    monkeypatch.setattr(
        monthly_review_service, "create_draft", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("capture failed"))
    )

    batch_processing._run_csv_job(
        app, account_id, "csv", "csv-review-fail", filename="july.csv"
    )

    row = db.execute(
        "SELECT status, result FROM background_jobs WHERE id = 'csv-review-fail'"
    ).fetchone()
    receipt = json.loads(row["result"])
    assert row["status"] == "completed"
    assert receipt.get("review_id") is None
    assert receipt["review_creation"] == {
        "status": "failed",
        "retryable": True,
        "retry_token": "csv-review-fail",
    }


@pytest.mark.parametrize("capture_fails", [False, True])
def test_quote_stage_failure_keeps_receipt_and_review(app, db, monkeypatch, capture_fails):
    from app.services import monthly_review_service
    from app.utils.batch_processing import _run_csv_job

    account_id = seed_account(db)
    db.execute("""INSERT INTO background_jobs (id, name, account_id, status, total)
                  VALUES ('quotes', 'csv_upload', ?, 'processing', 100)""", [account_id])
    db.commit()
    invalidated = []
    monkeypatch.setattr("app.routes.portfolio_data_api.invalidate_portfolio_cache", invalidated.append)

    def broken_quotes(*args):
        raise RuntimeError("quote stage down")

    monkeypatch.setattr("app.utils.csv_processing.update_prices_from_csv", broken_quotes)
    csv = "date;price;shares;type;holdingname;identifier\n01.07.2026;10;1;buy;New;NEW\n"
    with monkeypatch.context() as capture:
        if capture_fails:
            def unavailable(*args, **kwargs):
                raise RuntimeError("capture unavailable")
            capture.setattr(monthly_review_service, "create_draft", unavailable)
        _run_csv_job(app, account_id, csv, "quotes", mode="add")
    job = get_job_status("quotes", account_id)
    assert db.execute("SELECT name FROM companies").fetchone()["name"] == "New"
    assert job["status"] == "completed"
    assert invalidated == [account_id]
    receipt = job["results"]
    assert receipt["holdings"]["added"] == ["New"]
    assert receipt["price_stage_failed"] and receipt["warnings"]
    if capture_fails:
        assert receipt["review_creation"]["retry_token"] == "quotes"
    else:
        assert receipt["review_id"]
    review = monthly_review_service.create_draft(account_id, source_job_id="quotes")
    assert review["payload"]["snapshot"]["receipt"]["price_stage_failed"]
    assert db.execute("SELECT COUNT(*) FROM monthly_reviews").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 1


@pytest.mark.parametrize("cancelled", [False, True])
def test_csv_stops_before_commit_without_leaving_partial_writes(db, cancelled):
    from app.utils.portfolio_processing import process_csv_data_background

    account_id = seed_account(db)
    db.execute("""INSERT INTO background_jobs (id, name, account_id, status, total)
                  VALUES ('stop', 'csv_upload', ?, ?, 100)""",
               [account_id, "cancelled" if cancelled else "processing"])
    db.execute("""CREATE TEMP TRIGGER fail_shares BEFORE INSERT ON company_shares
                  BEGIN SELECT RAISE(ABORT, 'shares rejected'); END""")
    db.commit()
    csv = "date;price;shares;type;holdingname;identifier\n01.07.2026;10;1;buy;New;NEW\n"
    success, message, _ = process_csv_data_background(account_id, csv, "stop", mode="add")
    assert not success
    assert ("cancelled" if cancelled else "shares rejected") in message
    assert not db.in_transaction
    assert db.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM portfolios").fetchone()[0] == 0


@pytest.mark.parametrize("size", [10, 500])
def test_slow_csv_sql_budget(app, db, monkeypatch, size):
    from app.utils.portfolio_processing import process_csv_data_background

    account_id = seed_account(db)
    db.execute("""INSERT INTO background_jobs (id, name, account_id, status, total)
                  VALUES ('slow', 'csv_upload', ?, 'processing', 100)""", [account_id])
    db.commit()
    # Cross the progress throttle while holding SQLite's writer lock.
    def pause():
        time.sleep(1.05)
        return 0

    db.create_function("pause", 0, pause)
    db.execute("""CREATE TEMP TRIGGER slow AFTER INSERT ON companies
                  WHEN NEW.name = 'Co0' BEGIN SELECT pause(); END""")
    quotes = []
    monkeypatch.setattr("app.utils.csv_processing.price_updater._fetch_and_update_price",
                        lambda symbol: quotes.append(symbol) or True)
    csv = "date;price;shares;type;holdingname;identifier\n" + "".join(
        f"01.07.2026;10;1;buy;Co{i};ID{i}\n" for i in range(size)
    )
    queries = []
    db.set_trace_callback(queries.append)
    start = time.monotonic()
    success, message, result = process_csv_data_background(account_id, csv, "slow", mode="add")
    elapsed = time.monotonic() - start
    db.set_trace_callback(None)
    reads = sum(q.strip().upper().startswith("SELECT") for q in queries)
    print(f"{size} positions: {reads} SELECTs, {elapsed:.3f}s including pause")
    assert success, message
    assert result["counts"]["added"] == size
    assert set(quotes) == {f"ID{i}" for i in range(size)}
    assert reads < 20
    assert elapsed < 5


def test_failed_csv_import_does_not_create_review(app, db, monkeypatch):
    import app.utils.batch_processing as batch_processing
    import app.utils.portfolio_processing as portfolio_processing
    import app.services.monthly_review_service as monthly_review_service

    account_id = seed_account(db, "csv-import-failure")
    db.execute(
        """INSERT INTO background_jobs
           (id, name, account_id, status, progress, total, result)
           VALUES ('csv-import-failure', 'csv_upload', ?, 'processing', 0, 100, '{}')""",
        [account_id],
    )
    db.commit()
    created = []
    monkeypatch.setattr(
        portfolio_processing,
        "process_csv_data_background",
        lambda *args, **kwargs: (False, "invalid holdings", {}),
    )
    monkeypatch.setattr(
        monthly_review_service,
        "create_draft",
        lambda *args, **kwargs: created.append((args, kwargs)),
    )

    batch_processing._run_csv_job(
        app, account_id, "csv", "csv-import-failure", filename="broken.csv"
    )

    row = db.execute(
        "SELECT status, result FROM background_jobs WHERE id = 'csv-import-failure'"
    ).fetchone()
    assert row["status"] == "failed"
    assert created == []


class TestRealAsyncPipelineWiring:
    def test_batch_runs_through_the_real_persistent_pool(self, app, db, monkeypatch):
        """
        >= ASYNC_THRESHOLD non-EUR identifiers with no pre-existing
        market_prices row (so warm_price_cache_bulk's DB-driven candidate
        filter excludes them and it never touches the network here — that
        pass is covered separately in test_bulk_price_warm.py). This
        genuinely exercises _run_batch_async's real executor.submit(...)
        call on the actual persistent pool for the FX-lookup path that
        needed the app-context fix, rather than calling internals directly.
        """
        identifiers = [f"TICK{i}" for i in range(ASYNC_THRESHOLD)]
        seed_rate(db, "USD", 0.9)
        db.commit()

        _mock_robust_fetch(monkeypatch, price=150.0, currency="USD",
                          country="United States")

        with app.app_context():
            job_id = start_batch_process(identifiers)

        status = _wait_for_job(app, job_id)

        assert status["status"] == "completed"
        results = status["results"]
        assert results["execution_mode"] == "asynchronous"
        assert results["success_count"] == ASYNC_THRESHOLD
        assert results["failure_count"] == 0

        rows = {
            r["identifier"]: dict(r)
            for r in db.execute(
                "SELECT identifier, price, price_eur FROM market_prices"
            ).fetchall()
        }
        for ident in identifiers:
            assert rows[ident]["price"] == 150.0
            # Computed via the REAL get_exchange_rate() -> ExchangeRateRepository
            # chain, run inside the app-context wrapper on a real pool worker.
            assert rows[ident]["price_eur"] == pytest.approx(150.0 * 0.9)

    def test_batch_below_threshold_runs_synchronously(self, app, db, monkeypatch):
        """Sanity check on the sibling (sync) dispatch branch, same pipeline."""
        identifiers = ["ONE", "TWO"]

        _mock_robust_fetch(monkeypatch, price=60.0, currency="EUR", country="Germany")

        with app.app_context():
            job_id = start_batch_process(identifiers)

        status = _wait_for_job(app, job_id)

        assert status["status"] == "completed"
        assert status["results"]["execution_mode"] == "synchronous"
        assert status["results"]["success_count"] == len(identifiers)

        rows = {
            r["identifier"]: dict(r)
            for r in db.execute(
                "SELECT identifier, price, price_eur FROM market_prices"
            ).fetchall()
        }
        for ident in identifiers:
            assert rows[ident]["price"] == 60.0
            assert rows[ident]["price_eur"] == 60.0
