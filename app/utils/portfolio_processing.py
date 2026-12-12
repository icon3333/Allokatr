"""
CSV import orchestration.

Thin coordinator around the modular pipeline in app/utils/csv_processing/
(parser → company_processor → share_calculator → transaction_manager →
price_updater), plus database-backed progress tracking for background jobs.
"""

import logging
import time

from app.db_manager import backup_database, get_db
from app.exceptions import CSVProcessingError

logger = logging.getLogger(__name__)


class _ImportCancelled(Exception):
    pass


def process_csv_data(account_id: int, file_content: str, progress_callback=None, mode: str = 'replace'):
    """
    Process and import CSV data using the modular csv_processing pipeline.

    Args:
        account_id: Account ID for this import
        file_content: Raw CSV file content
        progress_callback: Optional callback(current, total, message, status)
        mode: 'add' (no deletions) or 'replace' (remove missing/zero positions for this broker)

    Returns:
        Tuple[bool, str, dict]: (success, message, details)
    """
    from app.utils.csv_processing import (
        parse_csv_with_summary,
        process_companies,
        process_companies_snapshot,
        assign_portfolios,
        calculate_share_changes,
        calculate_share_changes_snapshot,
        apply_share_changes,
        update_prices_from_csv
    )
    from app.utils.csv_processing.portfolio_handler import get_existing_overrides, get_user_edit_data
    from app.utils.csv_processing.share_calculator import identify_companies_to_remove

    if mode not in ('add', 'replace'):
        return False, "Choose add or replace", {}

    db = None
    cursor = None

    try:
        logger.info(f"Starting CSV processing for account_id: {account_id}")

        # Step 1: Detect format and parse CSV file
        logger.info("Step 1: Detecting format and parsing CSV file...")
        if progress_callback:
            progress_callback(0, 100, "Detecting CSV format...", "processing")

        parsed = parse_csv_with_summary(
            file_content, strict_rows=(mode != 'add')
        )
        csv_format = parsed.source_format
        logger.info(f"Detected CSV format: {csv_format}")
        df = parsed.dataframe
        source = csv_format

        # Replace modes delete positions missing from the CSV, so take a
        # safety snapshot first (after parsing, so invalid files don't
        # produce backups). No snapshot, no destructive import.
        if mode != 'add':
            if progress_callback:
                progress_callback(5, 100, "Creating pre-import backup...", "processing")
            backup_file = backup_database(prefix='pre_import')
            if not backup_file:
                raise CSVProcessingError(
                    "Pre-import backup failed - aborting import to protect existing positions"
                )
            logger.info(f"Pre-import safety backup created: {backup_file}")

        # Step 2: Get database connection
        db = get_db()
        cursor = db.cursor()

        # Step 3: Process companies and calculate positions
        logger.info(f"Step 2: Processing company records ({csv_format} mode)...")
        if progress_callback:
            progress_callback(10, 100, f"Processing {csv_format.upper()} records...", "processing")

        if csv_format == 'ibkr':
            existing_company_map, company_positions = process_companies_snapshot(df, account_id, cursor)
        else:
            existing_company_map, company_positions = process_companies(df, account_id, cursor)

        # Step 4: Get/create portfolios
        logger.info("Step 3: Setting up portfolios...")
        if progress_callback:
            progress_callback(20, 100, "Setting up portfolios...", "processing")

        default_portfolio_id = assign_portfolios(account_id, cursor)
        override_map = get_existing_overrides(account_id)
        user_edit_map, identifier_edit_map = get_user_edit_data(account_id)

        # Step 5: Calculate share changes
        logger.info("Step 4: Calculating share changes...")
        if progress_callback:
            progress_callback(30, 100, "Calculating share changes...", "processing")

        if csv_format == 'ibkr':
            share_calculations = calculate_share_changes_snapshot(
                company_positions, user_edit_map, identifier_edit_map
            )
        else:
            share_calculations = calculate_share_changes(
                df, company_positions, user_edit_map, identifier_edit_map
            )

        # Step 6: Identify companies to remove (skip in add mode)
        if mode == 'add':
            companies_to_remove = set()
            logger.info("Add mode: skipping company removal")
        else:
            csv_company_names = set(df['holdingname'])
            db_company_names = {company['name'] for company in existing_company_map.values()}
            companies_to_remove = identify_companies_to_remove(
                csv_company_names, db_company_names, company_positions
            )

        # Step 7: Apply changes in transaction
        logger.info("Step 5: Applying database changes...")
        if progress_callback:
            progress_callback(40, 100, "Applying database changes...", "processing")

        results = apply_share_changes(
            account_id=account_id,
            company_positions=company_positions,
            share_calculations=share_calculations,
            existing_company_map=existing_company_map,
            override_map=override_map,
            default_portfolio_id=default_portfolio_id,
            companies_to_remove=companies_to_remove,
            cursor=cursor,
            progress_callback=progress_callback,
            source=source,
        )

        # Seed market prices from IBKR data for immediate display
        if csv_format == 'ibkr':
            _seed_ibkr_prices(company_positions, cursor)

        # Build result message
        format_label = csv_format.upper()
        message = f"{format_label} data imported successfully"
        if results['removed']:
            removed_details = ', '.join(results['removed'])
            if len(removed_details) > 100:
                removed_details = removed_details[:97] + '...'
            message += (
                f". <strong>Removed {len(results['removed'])} companies</strong> "
                f"that had zero shares or were not in the CSV: {removed_details}"
            )

        counts = {
            'added': len(results['added']),
            'updated': len(results['updated']),
            'removed': len(results['removed']),
            'skipped': parsed.skipped_count,
            'manual_protected': results.get('manual_protected_count', 0),
            'source_protected': results.get('source_protected_count', 0),
            'identifier_protected': results.get('protected_identifiers_count', 0),
            'share_movement_advisories': sum(
                1 for calculation in share_calculations.values()
                if calculation.get('has_manual_edit')
                and calculation.get('csv_modified_after_edit')
            ),
        }
        warnings = list(parsed.warnings)
        if results.get('manual_protected_count'):
            warnings.append(
                f"Protected {results['manual_protected_count']} manually managed holding(s)"
            )
        if results.get('source_protected_count'):
            warnings.append(
                f"Protected {results['source_protected_count']} holding(s) owned by another source"
            )
        if counts['share_movement_advisories']:
            warnings.append(
                f"Review {counts['share_movement_advisories']} holding(s) where imported "
                "share movement intersects a manual override"
            )

        details = {
            'added': results['added'],
            'updated': results['updated'],
            'removed': results['removed'],
            'failed_prices': [],
            'format': csv_format,
            'counts': counts,
            'warnings': warnings,
        }

        db.commit()

    except _ImportCancelled:
        if db:
            db.rollback()
        return False, "Upload cancelled", {"cancelled": True}
    except Exception as e:
        logger.error(f"Error processing CSV: {str(e)}", exc_info=True)
        if db:
            db.rollback()
        if progress_callback:
            progress_callback(0, 1, f"Error: {str(e)}", "failed")
        return False, str(e), {}

    finally:
        if cursor:
            cursor.close()

    # Holdings are durable. A refresh interruption must still reach cache
    # invalidation and review capture with the original import counts.
    try:
        if progress_callback:
            progress_callback(80, 100, "Starting price updates...", "processing")
        details['failed_prices'] = update_prices_from_csv(
            account_id, results['added'] + results['updated'], progress_callback
        )
    except Exception:
        logger.exception("Price refresh interrupted after holdings commit")
        message = "Holdings imported. Price refresh was interrupted; verify prices in Enrich."
        details['price_stage_failed'] = True
        warnings.append(message)

    if progress_callback:
        try:
            progress_callback(100, 100, message, "completed")
        except Exception:
            logger.exception("Could not publish completion for committed import")
    return True, message, details


def _seed_ibkr_prices(company_positions, cursor):
    """
    Seed market_prices table with IBKR markPrice data for immediate display.

    This provides price data before yfinance refresh, so positions show values
    immediately after import. yfinance will overwrite with fresher data on next update.
    """
    seeded = 0
    for company_name, position in company_positions.items():
        identifier = position.get('identifier')
        price = position.get('price')
        currency = position.get('currency', 'USD')

        if not identifier or not price or price <= 0:
            continue

        from app.utils.db_utils import utc_now_iso
        seeded += cursor.execute(
            '''INSERT OR IGNORE INTO market_prices (identifier, price, currency, last_updated)
               VALUES (?, ?, ?, ?)''',
            [identifier, price, currency, utc_now_iso()]
        ).rowcount

    if seeded > 0:
        logger.info(f"Seeded {seeded} market prices from IBKR data")


def process_csv_data_background(account_id: int, file_content: str, job_id: str, mode: str = 'replace'):
    """
    Process CSV data in background thread using database-based progress tracking.
    This version doesn't use Flask session which isn't available in background threads.

    Args:
        account_id: Account ID for this import
        file_content: Raw CSV file content
        job_id: Background job ID for progress tracking
        mode: Import mode - 'add' (no deletions) or 'replace' (delete missing positions)

    Returns:
        Tuple[bool, str, dict]: (success, message, details)
    """
    db = get_db()
    next_check = 0.0

    def progress(current, total, message, status):
        nonlocal next_check
        # The worker owns terminal receipts. Throttle cancellation reads and
        # progress together; this closure dies with the job.
        now = time.monotonic()
        if status != "processing" or now < next_check:
            return
        next_check = now + 1
        row = db.execute(
            "SELECT status FROM background_jobs WHERE id = ? AND account_id = ?",
            (job_id, account_id),
        ).fetchone()
        if row and row["status"] == "cancelled":
            raise _ImportCancelled()
        # SQLite allows only one writer. Never contend with or commit the
        # holdings transaction just to publish intermediate progress.
        if db.in_transaction:
            return
        try:
            with db:
                db.execute(
                    """UPDATE background_jobs SET progress = ?, result = ?, updated_at = CURRENT_TIMESTAMP
                       WHERE id = ? AND account_id = ? AND status = 'processing'""",
                    (current * 100 // total, message, job_id, account_id),
                )
        except Exception:
            logger.warning("Could not update CSV progress for %s", job_id, exc_info=True)

    return process_csv_data(account_id, file_content, progress, mode=mode)
