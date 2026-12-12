"""Allocation categories and Builder progress share one calculation path."""

from app.routes.portfolio_simulator_api import (
    _allocation_breakdown, _investment_progress, simulator_portfolio_allocations,
)
from tests.conftest import seed_account


def test_cash_only_overlay(app, db):
    account_id = seed_account(db)
    db.execute("UPDATE accounts SET cash = 100 WHERE id = ?", [account_id])
    db.commit()
    app.secret_key = "local-smoke-only"
    app.add_url_rule("/allocations", view_func=simulator_portfolio_allocations)
    client = app.test_client()
    with client.session_transaction() as session:
        session["account_id"] = account_id
    data = client.get("/allocations?scope=global").get_json()["data"]
    assert data["total_value"] == 0
    assert data["positions"] == []
    assert data["portfolio_total"] == data["cash"] == 100


def test_allocation_breakdown_preserves_fallbacks_order_and_cash_denominator():
    positions = [
        {'country': None, 'sector': 'Tech', 'thesis': '  ', 'value': 25},
        {'country': 'DE', 'sector': None, 'thesis': 'Core', 'value': 50},
        {'country': 'DE', 'sector': 'Tech', 'thesis': ' Core ', 'value': 25},
    ]
    assert _allocation_breakdown(positions, 'country', 200) == [
        {'name': 'DE', 'value': 75, 'percentage': 37.5},
        {'name': 'Unknown', 'value': 25, 'percentage': 12.5},
    ]
    assert _allocation_breakdown(positions, 'sector', 200) == [
        {'name': 'Tech', 'value': 50, 'percentage': 25},
        {'name': 'Unknown', 'value': 50, 'percentage': 25},
    ]
    assert _allocation_breakdown(positions, 'thesis', 200) == [
        {'name': 'Core', 'value': 75, 'percentage': 37.5},
        {'name': 'Unassigned', 'value': 25, 'percentage': 12.5},
    ]
    assert _allocation_breakdown(positions, 'country', 0)[0]['percentage'] == 0


def test_progress_handles_zero_target_and_over_target():
    assert _investment_progress(0, 50) == {
        'targetAmount': 0,
        'remainingToInvest': 0,
        'percentComplete': 0,
        'isOverTarget': True,
    }
    assert _investment_progress(40, 50) == {
        'targetAmount': 40,
        'remainingToInvest': 0,
        'percentComplete': 125,
        'isOverTarget': True,
    }
