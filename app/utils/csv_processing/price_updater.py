"""
Price Updater Module
Handles batch price updates from CSV or external APIs.
"""

import logging
from typing import List
from app.db_manager import query_db
from app.utils.db_utils import update_price_in_db
from app.utils.yfinance_utils import get_isin_data

logger = logging.getLogger(__name__)


def update_prices_from_csv(
    account_id: int,
    positions_to_update: List[str],
    progress_callback=None
) -> List[str]:
    """
    Batch update prices for companies from external APIs.

    Args:
        account_id: Account ID for this import
        positions_to_update: List of company names to update
        progress_callback: Optional callback(current, total, message, status)

    Returns:
        List[str]: Identifiers that failed to update
    """
    # Read final identifiers (including protected overrides) in one account lookup.
    names = set(positions_to_update)
    all_identifiers = {
        row['identifier'] for row in query_db(
            'SELECT name, identifier FROM companies WHERE account_id = ?', [account_id]
        ) if row['name'] in names and row['identifier']
    }
    failed_prices = []

    if not all_identifiers:
        logger.info("No identifiers found for price updates")
        return failed_prices

    logger.info(f"Starting price updates for {len(all_identifiers)} identifiers")

    total_identifiers = len(all_identifiers)
    processed_identifiers = 0

    # Update prices for each identifier
    for identifier in all_identifiers:
        processed_identifiers += 1

        if progress_callback:
            progress_callback(
                80 + (processed_identifiers - 1) * 20 // total_identifiers,
                100,
                f"API call {processed_identifiers}/{total_identifiers}: Fetching {identifier[:20]}...",
                "processing"
            )

        logger.info(f"Making API call {processed_identifiers}/{total_identifiers} for {identifier}")

        # Fetch price data
        success = _fetch_and_update_price(identifier)
        if not success:
            failed_prices.append(identifier)

    logger.info(
        f"Price updates completed: {processed_identifiers - len(failed_prices)} succeeded, "
        f"{len(failed_prices)} failed"
    )

    return failed_prices


def _fetch_and_update_price(identifier: str) -> bool:
    """
    Fetch price for a single identifier and update database.

    Args:
        identifier: Company identifier (ISIN, ticker, etc.)

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        # This is the actual API call - 1 call per stock
        result = get_isin_data(identifier)

        if result['success']:
            # Extract nested data structure (matches yfinance_utils.get_isin_data return format)
            data = result.get('data', {})
            price = data.get('currentPrice')
            currency = data.get('currency', 'USD')
            price_eur = data.get('priceEUR', price)
            country = data.get('country')

            if price is None:
                logger.warning(f"API call returned no price for {identifier}")
                return False

            logger.info(f"API call successful for {identifier}: {price} {currency} ({price_eur} EUR)")

            if not update_price_in_db(identifier, price, currency, price_eur, country):
                logger.warning(f"Failed to update price in database for {identifier}")
                return False

            return True
        else:
            error_reason = (
                "No price data returned" if result.get('success')
                else result.get('error', 'Unknown error')
            )
            logger.warning(f"API call failed for {identifier}: {error_reason}")
            return False

    except Exception as e:
        logger.error(f"API call exception for {identifier}: {str(e)}")
        return False
