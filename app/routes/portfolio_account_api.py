import logging
import sqlite3

from flask import g, jsonify, request, session

from app.db_manager import backup_database, execute_db, get_db, query_db
from app.utils.financial_inputs import nonnegative_number
from app.services import account_snapshot
from app.decorators import require_auth
from app.utils.response_helpers import (
    conflict_response,
    error_response,
    not_found_response,
    validation_error_response,
)


logger = logging.getLogger(__name__)


@require_auth
def get_account_cash():
    """
    Get cash balance for the current account.

    GET /portfolio/api/account/cash

    Returns:
        - cash: Current cash balance
    """
    try:
        from app.repositories.account_repository import AccountRepository

        account_id = g.account_id
        cash = AccountRepository.get_cash(account_id)

        logger.debug(f"Returning cash balance for account {account_id}: {cash}")
        return jsonify({
            'success': True,
            'cash': cash
        })

    except Exception as e:
        logger.exception("Error getting account cash balance")
        return error_response('Failed to get cash balance', 500)


@require_auth
def set_account_cash():
    """
    Update cash balance for the current account.

    POST /portfolio/api/account/cash
    Body: { "cash": 5000.00 }

    Returns:
        - cash: Updated cash balance
    """
    try:
        from app.repositories.account_repository import AccountRepository

        account_id = g.account_id
        data = request.get_json()

        if not data:
            return validation_error_response('request', 'Request body is required')

        cash_value = data.get('cash')
        if cash_value is None:
            return validation_error_response('cash', 'Cash value is required')

        try:
            cash = nonnegative_number(cash_value, 'Cash')
        except ValueError as exc:
            return validation_error_response('cash', str(exc))

        success = AccountRepository.set_cash(account_id, cash)

        if not success:
            return error_response('Failed to update cash balance', 500)

        logger.info(f"Updated cash balance for account {account_id}: {cash}")
        return jsonify({
            'success': True,
            'cash': cash
        })

    except Exception as e:
        logger.exception("Error setting account cash balance")
        return error_response('Failed to update cash balance', 500)


# =============================================================================
# Manual Stock Management API
# =============================================================================
@require_auth
def get_account_info():
    """
    Get account information.

    GET /portfolio/api/account

    Returns:
        - username, account_id, created_at, last_price_update
    """
    try:
        account_id = g.account_id
        account = query_db(
            'SELECT id, username, created_at, last_price_update FROM accounts WHERE id = ?',
            [account_id], one=True
        )

        if not account:
            return not_found_response('account', account_id)

        return jsonify({
            'success': True,
            'username': account['username'],
            'account_id': account['id'],
            'created_at': account['created_at'],
            'last_price_update': account.get('last_price_update')
        })

    except Exception as e:
        logger.exception("Error getting account info")
        return error_response('Failed to get account info', 500)


@require_auth
def update_account_username():
    """
    Update account username.

    PUT /portfolio/api/account/username
    Body: { "username": "new_name" }
    """
    try:
        import sqlite3 as _sqlite3

        account_id = g.account_id
        data = request.get_json()

        if not data:
            return validation_error_response('request', 'Request body is required')

        new_username = (data.get('username') or '').strip()
        if not new_username:
            return validation_error_response('username', 'Username cannot be empty')

        backup_database()

        rows_affected = execute_db(
            'UPDATE accounts SET username = ? WHERE id = ?',
            [new_username, account_id]
        )

        if rows_affected > 0:
            session['username'] = new_username
            return jsonify({'success': True})
        else:
            return error_response('No changes made', 400)

    except _sqlite3.IntegrityError:
        return validation_error_response('username', f'Username "{new_username}" already exists')
    except Exception as e:
        logger.exception("Error updating username")
        return error_response('Failed to update username', 500)


ARCHIVE_ERRORS = (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError)


def _protected_write(action, data=None):
    account_id = g.account_id
    try:
        with get_db() as db:
            # Hold the writer reservation across the safety copy and the mutation.
            # backup_database reads committed WAL data on a separate connection.
            db.execute("BEGIN IMMEDIATE")
            job = db.execute(
                """SELECT id FROM background_jobs WHERE account_id=?
                   AND status IN ('pending','processing') LIMIT 1""", [account_id]
            ).fetchone()
            if job:
                return conflict_response(
                    'Account data cannot be changed while a CSV import is active',
                    details={'job_id': job['id']},
                )
            if not db.execute('SELECT 1 FROM accounts WHERE id=?', [account_id]).fetchone():
                return not_found_response('account', account_id)
            if action == 'restore':
                if data is None:
                    return validation_error_response('file', 'Invalid or incomplete account export')
                try:
                    account_snapshot.remap_archive(db, data)
                except ARCHIVE_ERRORS:
                    return validation_error_response('file', 'Invalid or incomplete account export')
            if not backup_database():
                return error_response('Safety backup failed. No changes were made.', 503)

            result = {'success': True}
            if action == 'restore':
                account_snapshot.restore(db, account_id, data)
                if 'account' not in data:
                    result['warning'] = account_snapshot.LEGACY_WARNING
            elif action == 'reset':
                db.execute('DELETE FROM expanded_state WHERE account_id=?', [account_id])
            elif action == 'positions':
                account_snapshot.clear_positions(db, account_id)
            elif action == 'delete':
                account_snapshot.clear_account(db, account_id)
                db.execute('DELETE FROM accounts WHERE id=?', [account_id])
    except sqlite3.IntegrityError:
        logger.exception('Account change violated a database constraint')
        return error_response('Conflicting account data. No changes were made.', 409)
    except Exception:
        logger.exception('Failed account operation: %s', action)
        return error_response('Account change failed. No changes were made.', 500)

    if action in ('restore', 'delete'):
        session.pop('csv_upload_job_id', None)
    if action == 'delete':
        session.pop('account_id', None)
        session.pop('username', None)
    return jsonify(result)


@require_auth
def api_reset_account_settings():
    return _protected_write('reset')


@require_auth
def api_delete_stocks_crypto():
    return _protected_write('positions')


@require_auth
def api_delete_account():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get('confirmation') != 'DELETE':
        return validation_error_response('confirmation', 'Please type DELETE to confirm account deletion')
    return _protected_write('delete')


@require_auth
def api_import_account_data():
    file = request.files.get('file')
    if not file or not file.filename:
        return validation_error_response('file', 'No file selected')
    try:
        data = account_snapshot.parse_archive(file.read())
    except ARCHIVE_ERRORS:
        # Active imports take precedence over file errors (HTTP 409).
        data = None
    return _protected_write('restore', data)
