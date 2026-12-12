import io
import json
import sqlite3
from contextlib import closing

import pytest

from tests.conftest import seed_account, seed_company, seed_portfolio, seed_shares


@pytest.fixture
def client(app, db, tmp_path):
    from app.cache import cache
    from app.routes.account_routes import account_bp
    from app.routes.portfolio_routes import portfolio_bp

    app.config.update(SECRET_KEY="test", DB_BACKUP_DIR=str(tmp_path / "backups"))
    cache.init_app(app, config={"CACHE_TYPE": "SimpleCache"})
    app.register_blueprint(account_bp, url_prefix="/account")
    app.register_blueprint(portfolio_bp)
    owner = seed_account(db)
    portfolio = seed_portfolio(db, owner, "Mixed Case")
    company = seed_company(db, owner, portfolio, "Keep", "KEEP", source="manual",
                           is_custom_value=1, custom_total_value=33,
                           identifier_manually_edited=1, override_identifier="EDIT")
    seed_shares(db, company, 3)
    seed_company(db, owner, None, "Outside", "OUT", source="ibkr")
    seed_company(db, owner, portfolio, "Old", "OLD")
    seed_portfolio(db, seed_account(db, "other"), "Private")
    db.executescript("""
        UPDATE accounts SET cash=45, last_price_update='2025-01-01' WHERE id=1;
        UPDATE companies SET thesis='Thesis' WHERE id=1;
        UPDATE company_shares SET override_share=4,is_manually_edited=1;
        INSERT INTO market_prices(identifier,price) VALUES('KEEP',88);
        INSERT INTO identifier_mappings(account_id,csv_identifier,preferred_identifier)
            VALUES(1,'KEEP','EDIT');
        INSERT INTO simulations(account_id,name,type,items,cloned_from_portfolio_id,total_amount)
            VALUES(1,'Sim','portfolio','[{"portfolio_id":1,"portfolioData":{"id":1},"value":23}]',1,23);
        INSERT INTO expanded_state(account_id,page_name,variable_name,variable_type,variable_value)
            VALUES(1,'builder','portfolios','object','[{"id":"1","positions":[{"companyId":1,"weight":42}]}]'),
                  (1,'simulator','portfolioSimulationId','string','1');
        INSERT INTO background_jobs(id,account_id,name,status,result)
            VALUES('old',1,'csv_upload','completed','{"review_id":1}');
        INSERT INTO monthly_reviews(account_id,period,source_job_id,status,payload,completed_at)
            VALUES(1,'2026-07','old','completed','{"snapshot":{"cash":12}}',CURRENT_TIMESTAMP);
        INSERT INTO monthly_reviews(account_id,period,previous_review_id,payload)
            VALUES(1,'2026-08',1,'{"snapshot":{"cash":45}}');
    """)
    client = app.test_client()
    with client.session_transaction() as session:
        session["account_id"] = owner
    return client


def legacy():
    return {"export_version": "1.0", "data": {
        "portfolios": [{"id": 8, "name": "Legacy"}],
        "companies": [{"id": 5, "portfolio_id": 8, "name": "LegacyCo",
                       "identifier": "LC", "sector": "", "source": "manual"}],
        "company_shares": [{"company_id": 5, "shares": 3}],
        "expanded_state": [], "identifier_mappings": [], "simulations": [],
    }}


def upload(client, payload):
    return client.post("/portfolio/api/account/import", data={
        "file": (io.BytesIO(json.dumps(payload).encode()), "account.json"),
    })


@pytest.mark.parametrize("damage", [
    lambda p: p.update(export_version="9.0"),
    lambda p: p.update(data={}),
    lambda p: p["data"].pop("simulations"),
    lambda p: p["data"]["companies"][0].update(portfolio_id=99),
    lambda p: p["data"]["company_shares"][0].update(shares=float("inf")),
    lambda p: p["data"]["company_shares"][0].update(shares="bad"),
    lambda p: p["data"]["portfolios"].append({"id": 8, "name": "Duplicate"}),
])
def test_invalid_archive_cannot_replace_data(client, db, damage):
    payload = legacy()
    damage(payload)
    before = list(db.iterdump())
    assert upload(client, payload).status_code == 400
    assert list(db.iterdump()) == before


@pytest.mark.parametrize("damage", [
    lambda data: data["companies"][0].pop("source"),
    lambda data: data["account"].update(cash=True),
    lambda data: data["account"].update(last_price_update="invalid"),
    lambda data: data["monthly_reviews"][1].update(source_job_id="old"),
    lambda data: data["monthly_reviews"][1].update(previous_review_id=1234),
    lambda data: data["simulations"][0].update(items='[{"portfolio_id":999}]'),
    lambda data: data["expanded_state"][0].update(
        variable_value='[{"id":"1","positions":[{"companyId":999}]}]'
    ),
])
def test_invalid_current_file_rejected_before_backup(client, db, damage, app):
    from pathlib import Path

    archive = client.get("/account/export").get_json()
    damage(archive["data"])
    before = list(db.iterdump())
    assert upload(client, archive).status_code == 400
    assert not list(Path(app.config["DB_BACKUP_DIR"]).glob("*.db"))
    assert list(db.iterdump()) == before


def test_import_holds_writer_reservation_during_backup(client, db, monkeypatch):
    from app.routes import portfolio_account_api

    real_backup = portfolio_account_api.backup_database
    path = db.execute("PRAGMA database_list").fetchone()["file"]

    def competing_import():
        with closing(sqlite3.connect(path, timeout=0)) as other:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                other.execute("INSERT INTO background_jobs(id,name,account_id) VALUES('race','csv_upload',1)")
        return real_backup()

    monkeypatch.setattr(portfolio_account_api, "backup_database", competing_import)
    assert upload(client, legacy()).status_code == 200


@pytest.mark.parametrize("action", ["reset-settings", "delete-stocks-crypto", "delete", "import"])
def test_protected_writes(client, db, monkeypatch, action):
    def write():
        if action == "import":
            return upload(client, legacy())
        return client.post("/portfolio/api/account/" + action, json={"confirmation": "DELETE"})

    before = list(db.iterdump())
    with monkeypatch.context() as patch:
        patch.setattr("app.routes.portfolio_account_api.backup_database", lambda: None)
        assert write().status_code >= 500
        assert list(db.iterdump()) == before
    db.execute("INSERT INTO background_jobs(id,name,account_id) VALUES('active','csv_upload',1)")
    db.commit()
    busy = list(db.iterdump())
    assert write().status_code == 409
    assert list(db.iterdump()) == busy
    db.execute("DELETE FROM background_jobs WHERE id='active'")
    db.commit()
    response = write()
    assert response.status_code == 200
    assert list(db.iterdump()) != before
    if action == "import":
        assert response.get_json()["warning"]
        assert db.execute("SELECT source FROM companies").fetchone()[0] == "manual"
        assert db.execute("SELECT cash FROM accounts WHERE id=1").fetchone()[0] == 45


def test_restore_rolls_back_after_deletion(client, db):
    db.execute("""CREATE TRIGGER fail BEFORE INSERT ON companies
                  BEGIN SELECT RAISE(ABORT,'disk error'); END""")
    before = list(db.iterdump())
    assert upload(client, legacy()).status_code >= 400
    assert list(db.iterdump()) == before


def test_download_restore_and_broker_replace(client, db, app, monkeypatch):
    from app.utils.portfolio_processing import process_csv_data

    assert app.test_client().get("/account/export").status_code == 401
    download = client.get("/account/export")
    assert download.status_code == 200
    assert "attachment" in download.headers["Content-Disposition"]
    assert b"Private" not in download.data
    archive = download.get_json()
    with client.session_transaction() as session:
        session["account_id"] = 2
    assert upload(client, archive).status_code == 200
    data = client.get("/account/export").get_json()["data"]
    pid = data["portfolios"][0]["id"]
    keep, outside, old = data["companies"]
    assert data["portfolios"][0]["name"] == "Mixed Case"
    assert pid != 1 and keep["id"] != 1 and keep["portfolio_id"] == pid
    assert outside["portfolio_id"] is None and outside["source"] == "ibkr"
    assert keep["custom_total_value"] == 33 and keep["override_identifier"] == "EDIT"
    assert keep["thesis"] == "Thesis" and keep["source"] == "manual"
    assert data["company_shares"][0]["company_id"] == keep["id"]
    assert data["company_shares"][0]["override_share"] == 4
    assert data["identifier_mappings"][0]["preferred_identifier"] == "EDIT"
    sim = data["simulations"][0]
    assert sim["total_amount"] == 23 and sim["type"] == "portfolio"
    assert sim["cloned_from_portfolio_id"] == pid
    item = json.loads(sim["items"])[0]
    assert item["portfolio_id"] == pid and item["portfolioData"]["id"] == keep["id"]
    state = {r["variable_name"]: r["variable_value"] for r in data["expanded_state"]}
    assert state["portfolioSimulationId"] == str(sim["id"])
    target = json.loads(state["portfolios"])[0]
    assert target["id"] == str(pid) and target["positions"][0]["companyId"] == keep["id"]
    first, second = data["monthly_reviews"]
    assert first["payload"] == archive["data"]["monthly_reviews"][0]["payload"]
    assert second["previous_review_id"] == first["id"] != 1
    job = data["background_jobs"][0]
    assert first["source_job_id"] == job["id"] != "old"
    assert json.loads(job["result"])["review_id"] == first["id"]
    assert tuple(db.execute("SELECT cash,last_price_update FROM accounts WHERE id=2").fetchone()) == (45, "2025-01-01")
    assert db.execute("SELECT price FROM market_prices WHERE identifier='KEEP'").fetchone()[0] == 88
    csv = "date;price;shares;type;holdingname;identifier\n01.07.2026;10;1;buy;New;NEW\n"
    monkeypatch.setattr("app.utils.csv_processing.update_prices_from_csv", lambda *args: [])
    ok, message, _ = process_csv_data(2, csv, mode="replace")
    assert ok, message
    assert {r[0] for r in db.execute("SELECT name FROM companies WHERE account_id=2")} == {
        "Keep", "Outside", "New",
    }
