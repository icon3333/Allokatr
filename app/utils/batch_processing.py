import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import uuid
import json
import sqlite3
from datetime import datetime
from typing import Dict, Any, List
import time

from flask import current_app

from app.utils.yfinance_utils import get_isin_data
from app.utils.db_utils import (
    update_price_in_db_background,
    
    execute_background_db,
    bulk_update_accounts_last_price_update,
    close_thread_conn,
)
from app.db_manager import get_db

logger = logging.getLogger(__name__)

# Use async (thread pool) once we have more than a handful of identifiers.
# yfinance is HTTP-bound so the cost is wall time, not CPU; even a 6-item batch
# wins from parallelism.
ASYNC_THRESHOLD = 5

# Persistent thread pool — recreating the executor per batch wastes startup.
# 10 workers is comfortably below yfinance's anti-abuse heuristics for a
# single-user homeserver.
_BATCH_POOL_MAX_WORKERS = 10
_batch_pool: ThreadPoolExecutor | None = None
_batch_pool_lock = threading.Lock()


def _get_batch_pool() -> ThreadPoolExecutor:
    global _batch_pool
    if _batch_pool is None:
        with _batch_pool_lock:
            if _batch_pool is None:
                _batch_pool = ThreadPoolExecutor(
                    max_workers=_BATCH_POOL_MAX_WORKERS,
                    thread_name_prefix='price-batch',
                )
    return _batch_pool


def _extract_price_data(result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract and normalize price data from yfinance result.

    Handles nested data structures from get_isin_data.

    Args:
        result: Result dict from get_isin_data()

    Returns:
        Dict with normalized price data (price, currency, price_eur, country, etc.)
    """
    data = result.get('data', {})

    # Nullish (not `or`) for price_eur: None means "EUR conversion unavailable"
    # and must stay None so the DB upsert preserves the previously stored
    # price_eur — never substitute the native-currency price as EUR.
    price_eur = data.get('priceEUR')
    if price_eur is None:
        price_eur = result.get('price_eur')

    return {
        'price': data.get('currentPrice') or result.get('price'),
        'price_eur': price_eur,
        'currency': data.get('currency') or result.get('currency', 'USD'),
        'country': data.get('country') or result.get('country'),
        'modified_identifier': result.get('modified_identifier')
    }


def _process_single_identifier(identifier: str) -> Dict[str, Any]:
    """
    Process a single identifier: fetch price and update database.

    Refactored for cleaner separation of concerns:
    - Fetch price data via yfinance
    - Extract and validate data
    - Update database via background-safe function

    This function is designed to be run in a thread pool.

    Args:
        identifier: Stock identifier (ISIN/ticker)

    Returns:
        Dict with processing result (status, identifier, error if any)
    """
    try:
        logger.info(f"Processing identifier: {identifier}")

        # Fetch price data from yfinance (with caching from Phase 2)
        result = get_isin_data(identifier)
        logger.debug(f"Price fetch result for {identifier}: success={result.get('success')}")

        if not result.get('success'):
            logger.warning(f"Failed to fetch data for {identifier}: {result.get('error')}")
            return {
                'identifier': identifier,
                'status': 'fetch_error',
                'error': result.get('error')
            }

        # Extract price data from result
        price_data = _extract_price_data(result)
        logger.debug(
            f"Extracted data: price={price_data['price']}, "
            f"currency={price_data['currency']}, price_eur={price_data['price_eur']}"
        )

        if price_data['price'] is None:
            logger.warning(f"No price data found for {identifier}")
            return {
                'identifier': identifier,
                'status': 'no_price',
                'error': 'No price data available'
            }

        # Update database (background-safe function)
        logger.debug(f"Updating database for {identifier}")
        update_success = update_price_in_db_background(
            identifier,
            price_data['price'],
            price_data['currency'],
            price_data['price_eur'],
            country=price_data['country'],
            modified_identifier=price_data['modified_identifier']
        )

        if update_success:
            logger.info(f"Successfully updated price for {identifier}")
            return {'identifier': identifier, 'status': 'success'}
        else:
            logger.error(f"Failed to update price in database for {identifier}")
            return {
                'identifier': identifier,
                'status': 'db_error',
                'error': 'Failed to write to DB'
            }

    except (KeyError, ValueError, TypeError) as e:
        logger.warning(f"Data error processing {identifier}: {e.__class__.__name__}: {e}")
        return {
            'identifier': identifier,
            'status': 'data_error',
            'error': f"{e.__class__.__name__}: {e}"
        }
    except Exception as e:
        logger.exception(f"Unexpected error processing {identifier}")
        return {
            'identifier': identifier,
            'status': 'exception',
            'error': f"{e.__class__.__name__}: {e}"
        }


def _run_csv_job(
    app, account_id: int, file_content: str, job_id: str,
    mode: str = 'replace', filename: str = 'upload.csv'
):
    """
    Background job to process a CSV file.
    This runs in a separate thread with Flask application context.
    Uses database-based progress tracking to avoid session context issues.
    """
    with app.app_context():
        try:
            logger.debug(f" _run_csv_job started in background thread for account_id: {account_id}, job_id: {job_id}")
            logger.info(f"Starting background CSV processing for account_id: {account_id}, job_id: {job_id}, mode: {mode}")

            # Import here to avoid circular imports
            from app.utils.portfolio_processing import process_csv_data_background

            logger.debug(f" About to call process_csv_data_background with job_id: {job_id}")
            # Use the background version that doesn't depend on session
            success, message, result = process_csv_data_background(account_id, file_content, job_id, mode=mode)
            
            if success:
                logger.info(f"Background CSV processing completed successfully for account_id: {account_id}")
                receipt = {
                    'receipt_version': 1,
                    'source_format': result.get('format'),
                    'mode': mode,
                    'filename': filename,
                    'holdings': {
                        'added': result.get('added', []),
                        'updated': result.get('updated', []),
                        'removed': result.get('removed', []),
                    },
                    'counts': result.get('counts', {}),
                    'price_failures': result.get('failed_prices', []),
                    'warnings': result.get('warnings', []),
                    'completed_at': datetime.now().astimezone().isoformat(),
                }
                if result.get('price_stage_failed'):
                    receipt.update(price_stage_failed=True, message=message)
                # Invalidate portfolio cache after successful CSV import
                try:
                    from app.routes.portfolio_data_api import invalidate_portfolio_cache
                    invalidate_portfolio_cache(account_id)
                    logger.debug(f"Cache invalidated after CSV processing for account_id: {account_id}")
                except Exception as cache_error:
                    logger.warning(f"Failed to invalidate cache after CSV processing: {cache_error}")
                # Review capture is secondary: holdings remain imported even if
                # the frozen review snapshot cannot be created immediately.
                try:
                    from app.services.monthly_review_service import create_draft
                    review = create_draft(
                        account_id, source_job_id=job_id, receipt=receipt
                    )
                    receipt["review_id"] = review["id"]
                    receipt["review_creation"] = {"status": "created"}
                except Exception:
                    logger.exception(
                        "CSV import succeeded but monthly review capture failed for job %s",
                        job_id,
                    )
                    receipt["review_creation"] = {
                        "status": "failed",
                        "retryable": True,
                        "retry_token": job_id,
                    }
                _update_csv_job_final(job_id, 100, receipt)
            else:
                logger.error(f"Background CSV processing failed for account_id: {account_id}: {message}")
                # Mark job as failed in database
                _update_csv_job_final(
                    job_id, 0,
                    {'receipt_version': 1, 'filename': filename, 'mode': mode,
                     'message': f"Processing failed: {message}"},
                    "cancelled" if result.get("cancelled") else "failed"
                )
                
        except Exception as e:
            logger.error(f"Error in background CSV processing for account {account_id}: {e}", exc_info=True)
            # Set a final error status in database
            try:
                _update_csv_job_final(job_id, 0, f"Processing failed: {str(e)}", "failed")
            except Exception as db_error:
                logger.error(f"Failed to update error status in database: {db_error}")


def _update_csv_job_final(job_id: str, progress: int, result, status: str = "completed"):
    """Mark CSV job as completed or failed in the database."""
    try:
        execute_background_db(
            "UPDATE background_jobs SET status = ?, progress = ?, result = ?, updated_at = ? WHERE id = ?",
            (status, progress,
             json.dumps(result) if isinstance(result, dict) else result,
             datetime.now(), job_id)
        )
    except Exception as e:
        logger.error(f"Failed to finalize CSV job {job_id}: {e}")


def start_csv_processing_job(
    account_id: int, file_content: str, mode: str = 'replace',
    filename: str = 'upload.csv'
) -> str:
    """
    Starts a background thread to process the uploaded CSV file.
    Returns job_id for tracking progress.
    """
    if mode not in ('add', 'replace'):
        raise ValueError("Choose add or replace")
    app = current_app._get_current_object()  # type: ignore
    job_id = str(uuid.uuid4())

    logger.info(f"Dispatching CSV processing to background thread for account {account_id}, job_id: {job_id}, mode: {mode}")

    try:
        # Create job record in database
        logger.debug(f" Creating job record in database for job_id: {job_id}")
        db = get_db()
        db.execute(
            """INSERT INTO background_jobs
               (id, name, account_id, status, progress, total, result)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (job_id, 'csv_upload', account_id, 'processing', 0, 100,
             json.dumps({'receipt_version': 1, 'filename': filename, 'mode': mode}))
        )
        db.commit()
        logger.debug(f" Job record created successfully in database for job_id: {job_id}")

        # Create and start the background thread
        logger.debug(f" Creating background thread for job_id: {job_id}")
        thread = threading.Thread(
            target=_run_csv_job,
            args=(app, account_id, file_content, job_id, mode, filename),
            name=f"csv-processing-{account_id}-{job_id[:8]}"
        )
        thread.daemon = True
        try:
            thread.start()
        except Exception as start_error:
            failure_receipt = {
                'receipt_version': 1,
                'filename': filename,
                'mode': mode,
                'message': f"CSV import could not start: {start_error}",
                'retryable': True,
            }
            try:
                db.execute(
                    """UPDATE background_jobs
                       SET status = 'failed', progress = 0, result = ?, updated_at = ?
                       WHERE id = ?""",
                    (json.dumps(failure_receipt), datetime.now(), job_id),
                )
                db.commit()
            except Exception:
                db.rollback()
                logger.exception(
                    "Failed to terminalize CSV job %s after thread start failure",
                    job_id,
                )
            raise
        
        logger.info(f"CSV processing thread started successfully for account {account_id}, job_id: {job_id}")
        return job_id
        
    except sqlite3.IntegrityError as e:
        db.rollback()
        if 'background_jobs.account_id' in str(e) or 'UNIQUE constraint failed' in str(e):
            raise ValueError("A CSV import is already active for this account") from e
        raise
    except Exception as e:
        logger.error(f"Failed to start CSV processing job: {e}")
        raise


def _run_batch_job(app, job_id: str, identifiers: List[str]):
    """
    The main logic for the background batch processing job.

    Smart execution: Uses sync processing for small batches (< ASYNC_THRESHOLD),
    async threading for large batches. This optimizes performance for single-user
    homeserver by avoiding thread overhead for small jobs.
    """
    with app.app_context():
        total_items = len(identifiers)

        # Bulk pre-pass: one yf.download seeds the price cache for proven
        # tickers, so the per-identifier loop below mostly gets cache hits.
        # Any failure here is non-fatal — everything falls back to the
        # normal per-identifier fetch.
        warmed_count = 0
        try:
            from app.utils.yfinance_utils import warm_price_cache_bulk
            stats = warm_price_cache_bulk(identifiers)
            warmed_count = len(stats['warmed'])
            if stats['attempted']:
                logger.info(
                    f"BULK: warmed {warmed_count}/{total_items} identifiers "
                    f"in {stats['duration']:.1f}s via yf.download; "
                    f"fallback for {stats['fallback'] or 'none'}")
        except Exception as e:
            logger.warning(
                f"BULK: bulk price warm failed, using per-identifier fetch for all: {e}")

        # The warm pass can take a couple of seconds during which the loop
        # hasn't started; report the warmed identifiers as immediate progress
        # so the job isn't observably stuck at 0% (they're already fetched —
        # the loop only persists them, near-instantly, from cache). Passed as
        # a floor so the loop's own counter never regresses below it.
        if warmed_count:
            _update_job_progress_background(job_id, warmed_count)

        # Decide execution mode based on batch size
        use_async = total_items >= ASYNC_THRESHOLD

        if use_async:
            logger.info(f"Processing {total_items} identifiers ASYNC (>= {ASYNC_THRESHOLD})")
            _run_batch_async(app, job_id, identifiers, total_items, progress_floor=warmed_count)
        else:
            logger.info(f"Processing {total_items} identifiers SYNC (< {ASYNC_THRESHOLD})")
            _run_batch_sync(job_id, identifiers, total_items, progress_floor=warmed_count)


def _track_batch_result(
    result: Dict[str, Any],
    success_count: int,
    failure_count: int,
    failed_identifiers: List[Dict]
) -> tuple[int, int, List[Dict]]:
    """
    Track batch processing result and update counters.

    Helper function to reduce duplication between sync and async processing.

    Args:
        result: Processing result from _process_single_identifier
        success_count: Current success count
        failure_count: Current failure count
        failed_identifiers: List of failed identifier dicts

    Returns:
        Tuple of (updated_success_count, updated_failure_count, updated_failed_list)
    """
    if result.get('status') == 'success':
        success_count += 1
    else:
        failure_count += 1
        failed_identifiers.append({
            'identifier': result['identifier'],
            'error': result.get('error', 'Unknown error')
        })

    return success_count, failure_count, failed_identifiers


def _create_job_summary(
    total_items: int,
    success_count: int,
    failure_count: int,
    failed_identifiers: List[Dict],
    execution_mode: str
) -> str:
    """
    Create job completion summary JSON.

    Args:
        total_items: Total number of items processed
        success_count: Number of successful updates
        failure_count: Number of failed updates
        failed_identifiers: List of failed identifiers with errors
        execution_mode: 'synchronous' or 'asynchronous'

    Returns:
        JSON string with summary
    """
    summary = {
        'total': total_items,
        'success_count': success_count,
        'failure_count': failure_count,
        'failed': failed_identifiers,
        'execution_mode': execution_mode,
        'completion_time': datetime.now().isoformat()
    }
    return json.dumps(summary)


def _run_batch_sync(job_id: str, identifiers: List[str], total_items: int,
                    progress_floor: int = 0):
    """
    Process identifiers synchronously (simple loop).

    Optimized for small batches (< ASYNC_THRESHOLD).
    Faster due to no thread overhead.

    Args:
        job_id: Job ID for tracking
        identifiers: List of identifiers to process
        total_items: Total number of items
        progress_floor: Progress already reported for the bulk-warm pre-pass;
            never write a lower value (would look like the bar went backwards).
    """
    processed_count = 0
    success_count = 0
    failure_count = 0
    failed_identifiers = []
    last_update_time = time.time()

    # Process each identifier sequentially
    for identifier in identifiers:
        result = _process_single_identifier(identifier)

        # Track result
        success_count, failure_count, failed_identifiers = _track_batch_result(
            result, success_count, failure_count, failed_identifiers
        )

        processed_count += 1

        # Throttled progress updates (every 2 seconds)
        current_time = time.time()
        if current_time - last_update_time > 2:
            _update_job_progress_background(job_id, max(processed_count, progress_floor))
            last_update_time = current_time

    # One bulk timestamp update for all affected accounts.
    try:
        bulk_update_accounts_last_price_update(identifiers)
    except Exception as e:
        logger.warning(f"Bulk last_price_update failed for batch {job_id}: {e}")

    # Final update with summary
    summary = _create_job_summary(
        total_items, success_count, failure_count, failed_identifiers, 'synchronous'
    )
    _update_job_final_background(job_id, total_items, summary)

    close_thread_conn()

    logger.info(f"Batch job {job_id} complete (SYNC). Success: {success_count}, Failed: {failure_count}")
    if failed_identifiers:
        logger.warning(f"Failed identifiers: {', '.join(f['identifier'] for f in failed_identifiers)}")


# One long-lived Flask app context per persistent pool worker. Pushing a
# fresh `with app.app_context()` per task (the previous approach) gave each
# task its own `g`, so get_db() opened AND closed a brand-new SQLite
# connection — full connect + PRAGMA executescript + close — for every
# non-EUR identifier's FX-rate lookup. Reusing one context per worker keeps a
# single g.db read connection alive for the worker's lifetime, exactly the
# persistent-connection design db_utils already uses for the write path
# (_get_thread_conn). Workers are reused across jobs, so this context is
# intentionally never popped — the daemon threads die with the process.
_worker_app_ctx = threading.local()


def _ensure_worker_app_context(app) -> None:
    """Ensure the current pool worker has a live app context for `app`.

    Pushed once per worker and kept. If a different app instance submits work
    to the same worker (only across tests — production runs one app), the
    stale context is popped (closing its g.db connection) and replaced.
    """
    existing = getattr(_worker_app_ctx, 'ctx', None)
    if existing is not None:
        if getattr(_worker_app_ctx, 'app', None) is app:
            return
        try:
            existing.pop()
        except Exception:
            logger.warning("Could not pop stale worker app context", exc_info=True)
        _worker_app_ctx.ctx = None
        _worker_app_ctx.app = None

    ctx = app.app_context()
    ctx.push()
    _worker_app_ctx.ctx = ctx
    _worker_app_ctx.app = app


def _process_single_identifier_with_context(app, identifier: str) -> Dict[str, Any]:
    """
    Pool-worker entry point: ensures a live app context before delegating.

    Persistent pool threads outlive the request/job that submitted work to
    them and never inherit Flask's app context, but _process_single_identifier
    reaches code that needs it (e.g. ExchangeRateRepository's query_db() for
    FX-rate lookups during currency conversion). Without this, every non-EUR
    identifier fails with "Working outside of application context".
    """
    _ensure_worker_app_context(app)
    return _process_single_identifier(identifier)


def _run_batch_async(app, job_id: str, identifiers: List[str], total_items: int,
                     progress_floor: int = 0):
    """
    Process identifiers asynchronously (ThreadPoolExecutor).

    Optimized for large batches (>= ASYNC_THRESHOLD).
    More efficient with parallel execution.

    Args:
        app: Flask app, pushed as each worker's app context (see
            _process_single_identifier_with_context)
        job_id: Job ID for tracking
        identifiers: List of identifiers to process
        total_items: Total number of items
        progress_floor: Progress already reported for the bulk-warm pre-pass;
            never write a lower value (would look like the bar went backwards).
    """
    processed_count = 0
    success_count = 0
    failure_count = 0
    failed_identifiers = []
    last_update_time = time.time()

    # Submit to the persistent pool — do not close it between batches.
    executor = _get_batch_pool()
    future_to_identifier = {
        executor.submit(_process_single_identifier_with_context, app, identifier): identifier
        for identifier in identifiers
    }

    for future in as_completed(future_to_identifier):
        result = future.result()

        success_count, failure_count, failed_identifiers = _track_batch_result(
            result, success_count, failure_count, failed_identifiers
        )

        processed_count += 1

        # Throttled progress updates (every 2 seconds)
        current_time = time.time()
        if current_time - last_update_time > 2:
            _update_job_progress_background(job_id, max(processed_count, progress_floor))
            last_update_time = current_time

    # One bulk timestamp update for all affected accounts (replaces the per-
    # identifier UPDATE that used to fire inside update_price_in_db_background).
    try:
        bulk_update_accounts_last_price_update(identifiers)
    except Exception as e:
        logger.warning(f"Bulk last_price_update failed for batch {job_id}: {e}")

    # Final update with summary
    summary = _create_job_summary(
        total_items, success_count, failure_count, failed_identifiers, 'asynchronous'
    )
    _update_job_final_background(job_id, total_items, summary)

    # Release this thread's connection; workers in the persistent pool keep
    # theirs for the next batch.
    close_thread_conn()

    logger.info(f"Batch job {job_id} complete (ASYNC). Success: {success_count}, Failed: {failure_count}")
    if failed_identifiers:
        logger.warning(f"Failed identifiers: {', '.join(f['identifier'] for f in failed_identifiers)}")


def _update_job_progress_background(job_id: str, progress: int):
    """Update the progress of a job in the database using background connection."""
    try:
        execute_background_db(
            "UPDATE background_jobs SET progress = ?, updated_at = ? WHERE id = ?",
            (progress, datetime.now(), job_id)
        )
    except Exception as e:
        logger.error(f"Failed to update job progress for {job_id}: {e}")


def _update_job_final_background(job_id: str, total: int, summary: str):
    """Mark the job as completed in the database using background connection."""
    try:
        execute_background_db(
            "UPDATE background_jobs SET status = 'completed', progress = ?, result = ?, updated_at = ? WHERE id = ?",
            (total, summary, datetime.now(), job_id)
        )
    except Exception as e:
        logger.error(f"Failed to finalize job {job_id}: {e}")


def start_batch_process(identifiers: List[str]) -> str:
    """
    Starts a new background job to process a list of identifiers.
    Returns the job ID.
    """
    app = current_app._get_current_object()  # type: ignore

    job_id = str(uuid.uuid4())
    total = len(identifiers)

    try:
        db = get_db()
        db.execute(
            "INSERT INTO background_jobs (id, name, status, progress, total) VALUES (?, ?, ?, ?, ?)",
            (job_id, 'price_update', 'processing', 0, total)
        )
        db.commit()

        thread = threading.Thread(
            target=_run_batch_job, args=(app, job_id, identifiers))
        thread.daemon = True
        thread.start()

        return job_id
    except Exception as e:
        logger.error(f"Failed to start batch job: {e}")
        raise


def get_job_status(job_id: str, account_id: int | None = None) -> Dict[str, Any]:
    """
    Get the status and results of a batch processing job from the main database.
    """
    try:
        if account_id is None:
            row = get_db().execute(
                "SELECT * FROM background_jobs WHERE id = ?", (job_id,)
            ).fetchone()
        else:
            row = get_db().execute(
                "SELECT * FROM background_jobs WHERE id = ? AND account_id = ?",
                (job_id, account_id),
            ).fetchone()
        if row is None:
            return {'status': 'not_found'}

        # Handle result field safely - it might be a string message or JSON
        result_data = None
        if row['result']:
            try:
                # Try to parse as JSON first
                result_data = json.loads(row['result'])
            except (json.JSONDecodeError, TypeError):
                # If JSON parsing fails, treat as plain string message
                result_data = {'message': str(row['result'])}

        return {
            'job_id': row['id'],
            'status': row['status'],
            'progress': row['progress'],
            'total': row['total'],
            'results': result_data,
            'message': (
                result_data.get('message')
                if isinstance(result_data, dict) and result_data.get('message')
                else ('CSV import completed' if row['status'] == 'completed' else 'Processing...')
            ),
            'created_at': row['created_at'].isoformat() if row['created_at'] else None,
            'updated_at': row['updated_at'].isoformat() if row['updated_at'] else None
        }
    except Exception as e:
        logger.error(f"Failed to get job status for {job_id}: {e}")
        return {'status': 'db_error', 'error': str(e)}


def interrupt_stale_csv_jobs() -> int:
    """Mark CSV work inherited after a process restart as truthfully failed."""
    result = json.dumps({
        'receipt_version': 1,
        'message': 'CSV import interrupted by server restart; please retry.',
        'retryable': True,
    })
    cursor = get_db().execute(
        """UPDATE background_jobs
           SET status = 'failed', result = ?, updated_at = ?
           WHERE name = 'csv_upload' AND status IN ('pending', 'processing')""",
        (result, datetime.now()),
    )
    get_db().commit()
    return cursor.rowcount


def get_latest_job_progress() -> Dict[str, Any]:
    """
    Get the progress of the most recent batch processing job.
    """
    try:
        row = get_db().execute(
            "SELECT * FROM background_jobs ORDER BY created_at DESC LIMIT 1").fetchone()
        if row is None:
            return {'current': 0, 'total': 0, 'percentage': 0, 'status': 'idle'}

        progress = row['progress'] or 0
        total = row['total'] or 1
        percentage = int((progress / total) * 100) if total > 0 else 0

        return {
            'current': progress,
            'total': total,
            'percentage': percentage,
            'status': row['status'] or 'idle',
            'job_id': row['id']
        }
    except Exception as e:
        logger.error(f"Failed to get latest job progress: {e}")
        return {'current': 0, 'total': 0, 'percentage': 0, 'status': 'db_error'}
