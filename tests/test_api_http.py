"""
HTTP-level integration tests through the real Flask app.

Everything the unit suite bypasses is exercised here: blueprint wiring
after the monolith split, @require_auth session handling, memoized-read
cache invalidation on writes, and the global ETag/304 hook.

The app is created once per module with a temp APP_DATA_DIR;
FLASK_ENV=development skips the background startup tasks (exchange
rates / price updates), so no network is touched.
"""

import os
import json
import io

import pytest


@pytest.fixture(scope="module")
def http_app(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("prismo-http")
    db_path = data_dir / "portfolio.db"
    os.environ.setdefault("SECRET_KEY", "test-secret-key")
    os.environ["APP_DATA_DIR"] = str(data_dir)
    os.environ["FLASK_ENV"] = "development"  # skips startup background tasks
    # Pin the DB to a throwaway file. Popping DATABASE_URL is NOT enough:
    # config.py calls load_dotenv() at import, which re-adds the real
    # DATABASE_URL from .env, and .env's DATABASE_URL takes precedence over
    # APP_DATA_DIR (config.py) — so the app would otherwise open the real
    # instance DB and pollute it. Setting it here wins because load_dotenv()
    # never overrides an env var that is already present.
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"

    from app.main import create_app

    app = create_app("development")

    # Fail loudly rather than silently corrupting the real database if the
    # isolation above ever regresses.
    resolved = app.config["SQLALCHEMY_DATABASE_URI"]
    assert str(db_path) in resolved, (
        f"HTTP test app must use the throwaway DB, got {resolved!r}"
    )

    return app


@pytest.fixture(scope="module")
def client(http_app):
    with http_app.test_client() as c:
        yield c


@pytest.fixture(scope="module")
def account(http_app, client):
    """Create an account through the API and seed one company via SQL."""
    resp = client.post("/account/create", json={"username": "httptester"})
    assert resp.status_code == 200, resp.get_json()
    account_id = resp.get_json()["account_id"]

    from app.db_manager import get_db

    with http_app.app_context():
        db = get_db()
        cur = db.execute(
            "INSERT INTO portfolios (name, account_id) VALUES ('-', ?)", [account_id]
        )
        portfolio_id = cur.lastrowid
        cur = db.execute(
            """INSERT INTO companies (name, identifier, sector, portfolio_id, account_id, source)
               VALUES ('HttpCo', 'HTTP', '', ?, ?, 'manual')""",
            [portfolio_id, account_id],
        )
        company_id = cur.lastrowid
        db.execute(
            "INSERT INTO company_shares (company_id, shares) VALUES (?, 4)", [company_id]
        )
        db.execute(
            """INSERT INTO market_prices (identifier, price, currency, price_eur, last_updated)
               VALUES ('HTTP', 25.0, 'EUR', 25.0, datetime('now'))"""
        )
        db.commit()

    return {"id": account_id, "company_id": company_id}


class TestHealthAndAuth:
    def test_health_endpoint(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "healthy"

    def test_portfolio_api_requires_auth(self, client):
        # Fresh client state before account fixture selects one
        client.post("/api/clear_account")
        resp = client.get("/portfolio/api/portfolios")
        assert resp.status_code == 401
        assert "Authentication required" in resp.get_json()["error"]


class TestAccountFlow:
    def test_create_selects_account_in_session(self, client, account):
        resp = client.get("/api/accounts")
        data = resp.get_json()
        assert data["current_account_id"] == account["id"]
        assert any(a["username"] == "httptester" for a in data["accounts"])

    def test_select_unknown_account_404s(self, client):
        resp = client.post("/api/select_account/99999")
        assert resp.status_code == 404

    def test_removed_account_session_does_not_authorize_reads(self, http_app):
        with http_app.test_client() as other:
            with other.session_transaction() as session:
                session["account_id"] = 99999
            assert other.get("/portfolio/api/account/cash").status_code == 401
            assert other.get("/api/accounts").get_json()["current_account_id"] is None

    def test_account_replacement_conflicts_with_active_csv_import(
        self, http_app, client, account
    ):
        from app.db_manager import get_db

        client.post(f"/api/select_account/{account['id']}")
        with http_app.app_context():
            db = get_db()
            db.execute(
                """INSERT INTO background_jobs
                   (id, name, account_id, status, progress, total, result)
                   VALUES ('http-active-import', 'csv_upload', ?,
                           'processing', 1, 100, '{}')""",
                [account["id"]],
            )
            db.commit()

        try:
            response = client.post(
                "/portfolio/api/account/import",
                data={
                    "file": (
                        io.BytesIO(b'{"export_version": 1, "data": {}}'),
                        "account.json",
                    )
                },
                content_type="multipart/form-data",
            )

            assert response.status_code == 409
            assert response.get_json()["error_code"] == "CONFLICT"
            assert response.get_json()["details"]["job_id"] == "http-active-import"

            with http_app.app_context():
                status = get_db().execute(
                    "SELECT status FROM background_jobs WHERE id = 'http-active-import'"
                ).fetchone()["status"]
            assert status == "processing"
        finally:
            with http_app.app_context():
                db = get_db()
                db.execute(
                    "DELETE FROM background_jobs WHERE id = 'http-active-import'"
                )
                db.commit()


class TestPortfolioApi:
    @pytest.mark.parametrize("bad", [True, -1, "Infinity", "NaN", "1e999", "oops"])
    def test_invalid_financial_writes_leave_data_intact(self, client, account, bad):
        base = "/portfolio/api/"
        before = client.get(base + "portfolio_data").get_json()
        cash = client.get(base + "account/cash").get_json()
        assert client.post(base + "account/cash", json={"cash": bad}).status_code == 400
        assert client.post(base + "add_company", json={
            "name": "Invalid", "sector": "Test", "shares": 1, "total_value": bad,
        }).status_code == 400
        assert client.post(base + "update_portfolio", json=[
            {"company": "HttpCo", "shares": bad}
        ]).status_code == 400
        assert client.post(base + f"update_portfolio/{account['company_id']}", json={
            "custom_total_value": bad, "is_custom_value_edit": True,
        }).status_code == 400
        assert client.get(base + "account/cash").get_json() == cash
        assert client.get(base + "portfolio_data").get_json() == before

    def test_cash_accepts_fractions_and_zero(self, client, account):
        for value in [0.25, 0]:
            response = client.post("/portfolio/api/account/cash", json={"cash": value})
            assert response.status_code == 200 and response.get_json()["cash"] == value

    def test_companies_only_keeps_lean_response_and_skips_grouping(
        self, client, account, monkeypatch
    ):
        import app.routes.portfolio_data_api as portfolio_data

        def no_grouping(*args, **kwargs):
            raise AssertionError('companies-only must skip grouping')

        monkeypatch.setattr(portfolio_data, '_group_and_summarize', no_grouping)
        response = client.get('/portfolio/api/portfolio_data/all?fields=companies')
        assert response.status_code == 200, response.get_json()
        data = response.get_json()
        assert set(data) == {
            'portfolio_id', 'portfolio_name', 'total_value', 'cash',
            'portfolio_total', 'total_invested', 'num_holdings',
            'last_updated', 'companies', 'sectors', 'theses', 'portfolios',
        }
        assert data['sectors'] == data['theses'] == data['portfolios'] == []
        assert any(c['name'] == 'HttpCo' for c in data['companies'])

    def test_portfolio_data_returns_seeded_company(self, client, account):
        resp = client.get("/portfolio/api/portfolio_data")
        assert resp.status_code == 200
        items = resp.get_json()
        names = [i["company"] if "company" in i else i.get("name") for i in items]
        assert "HttpCo" in names

    def test_missing_safety_backup_preserves_portfolios_and_holdings(self, client, account, monkeypatch):
        monkeypatch.setattr("app.routes.portfolio_company_api.backup_database", lambda: None)
        before = client.get("/portfolio/api/portfolio_data").get_json()
        assert client.post("/portfolio/manage_portfolios", data={
            "action": "add", "add_portfolio_name": "Unprotected",
        }).status_code == 503
        assert client.post("/portfolio/api/update_portfolio", json=[
            {"company": "HttpCo", "sector": "Unprotected"},
        ]).status_code == 503
        assert "unprotected" not in client.get("/portfolio/api/portfolios").get_json()
        assert client.get("/portfolio/api/portfolio_data").get_json() == before

    def test_manage_portfolios_add_and_list(self, client, account):
        resp = client.post(
            "/portfolio/manage_portfolios",
            data={"action": "add", "add_portfolio_name": "growth"},
        )
        assert resp.status_code == 200, resp.get_json()
        assert "growth" in client.get("/portfolio/api/portfolios").get_json()
        with_ids = client.get("/portfolio/api/portfolios?include_ids=true").get_json()
        assert {"name": "growth"}.items() <= next(
            p for p in with_ids if p["name"] == "growth"
        ).items()

    def test_write_invalidates_memoized_read(self, client, account):
        # Prime the 30s-memoized aggregate read...
        before = client.get("/portfolio/api/portfolio_data/all").get_json()
        company = next(c for c in before["companies"] if c["name"] == "HttpCo")
        assert company.get("sector") in ("", None, "Unknown")

        # ...write through the batch-update endpoint...
        resp = client.post(
            "/portfolio/api/update_portfolio",
            json=[{"company": "HttpCo", "sector": "Infrastructure"}],
        )
        assert resp.status_code == 200, resp.get_json()

        # ...and the very next read must see the change (cache invalidated).
        after = client.get("/portfolio/api/portfolio_data/all").get_json()
        company = next(c for c in after["companies"] if c["name"] == "HttpCo")
        assert company["sector"] == "Infrastructure"

    def test_batch_update_is_partial(self, client, account):
        """A sector-only batch update must not wipe identifier or move the
        company to the default portfolio (regression: fields not present in
        the payload used to be overwritten with empty defaults)."""
        resp = client.post(
            "/portfolio/api/update_portfolio",
            json=[{"company": "HttpCo", "sector": "Shipping"}],
        )
        assert resp.status_code == 200, resp.get_json()

        items = client.get("/portfolio/api/portfolio_data").get_json()
        item = next(i for i in items if i["company"] == "HttpCo")
        assert item["sector"] == "Shipping"
        assert item["identifier"] == "HTTP"

    def test_state_roundtrip(self, client, account):
        resp = client.post(
            "/portfolio/api/state",
            json={"page": "performance", "selectedPortfolio": "7"},
        )
        assert resp.status_code == 200
        resp = client.get("/portfolio/api/state?page=performance")
        assert resp.get_json()["selectedPortfolio"] == "7"

    def test_etag_returns_304_on_revalidation(self, client, account):
        first = client.get("/portfolio/api/portfolio_data")
        etag = first.headers.get("ETag")
        assert etag, "GET JSON responses must carry an ETag"
        assert "no-cache" in first.headers.get("Cache-Control", "")

        revalidation = client.get(
            "/portfolio/api/portfolio_data", headers={"If-None-Match": etag}
        )
        assert revalidation.status_code == 304

    def test_clear_account_revokes_access(self, client, account):
        client.post("/api/clear_account")
        assert client.get("/portfolio/api/portfolios").status_code == 401
        # Restore session for any later tests
        client.post(f"/api/select_account/{account['id']}")


class TestCanonicalValuation:
    """The backend is the single source of truth for position values:
    every holdings item carries current_value + value_source, and writes
    return the recomputed item so clients never re-derive values."""

    def test_portfolio_data_carries_server_computed_value(self, client, account):
        items = client.get("/portfolio/api/portfolio_data").get_json()
        item = next(i for i in items if i["company"] == "HttpCo")
        assert item["current_value"] == pytest.approx(100.0)  # 4 shares x 25 EUR
        assert item["value_source"] == "market"

    def test_update_returns_recomputed_item_and_invalidates_cache(self, client, account):
        cid = account["company_id"]
        # Prime the memoized read
        client.get("/portfolio/api/portfolio_data")

        resp = client.post(
            f"/portfolio/api/update_portfolio/{cid}",
            json={
                "custom_total_value": 500.0,
                "custom_price_eur": 125.0,
                "is_custom_value_edit": True,
            },
        )
        assert resp.status_code == 200, resp.get_json()
        returned = resp.get_json()["data"]["item"]
        assert returned["id"] == cid
        assert returned["current_value"] == pytest.approx(500.0)
        assert returned["value_source"] == "custom"

        # The very next read must see the same value (cache invalidated)
        items = client.get("/portfolio/api/portfolio_data").get_json()
        item = next(i for i in items if i["id"] == cid)
        assert item["current_value"] == pytest.approx(500.0)
        assert item["value_source"] == "custom"

        # Back to market pricing
        resp = client.post(
            f"/portfolio/api/update_portfolio/{cid}", json={"reset_custom_value": True}
        )
        assert resp.get_json()["data"]["item"]["value_source"] == "market"

    def test_update_returns_null_item_when_position_drops_out(self, client, account):
        cid = account["company_id"]
        resp = client.post(
            f"/portfolio/api/update_portfolio/{cid}",
            json={"override_share": 0, "is_user_edit": True},
        )
        assert resp.status_code == 200, resp.get_json()
        assert resp.get_json()["data"]["item"] is None

        resp = client.post(
            f"/portfolio/api/update_portfolio/{cid}", json={"reset_shares": True}
        )
        item = resp.get_json()["data"]["item"]
        assert item["effective_shares"] == 4


class TestSimulatorCrudApi:
    def test_invalid_simulation_amount_does_not_replace_saved_data(self, client, account):
        base = "/portfolio/api/simulator/simulations"
        data = {"name": "Amount guard", "total_amount": 50.25}
        assert client.post(base, json={**data, "total_amount": True}).status_code == 400
        simulation = client.post(base, json=data).get_json()["data"]["simulation"]
        url = f"{base}/{simulation['id']}"
        for invalid in [{"total_amount": -1}, {"items": [{"value": "NaN"}]},
                        {"items": [{"targetPercent": float("inf")}]}]:
            assert client.put(url, json=invalid).status_code == 400
        assert client.get(url).get_json()["data"]["simulation"]["total_amount"] == 50.25
        client.delete(url)

    def test_names_and_type_filter(self, client, account):
        base = "/portfolio/api/simulator/simulations"
        assert client.post(base, json={"name": "Unique", "type": "overlay"}).status_code == 201
        assert client.post(base, json={"name": "Unique"}).status_code == 409
        assert client.post(base, json={"name": "Portfolio simulation", "type": "portfolio"}).status_code == 201
        listed = client.get(f"{base}?type=portfolio")
        assert listed.status_code == 200
        assert [s['name'] for s in listed.get_json()['data']['simulations']] == ["Portfolio simulation"]
        assert client.get(f"{base}?type=invalid").status_code == 400

    def test_portfolio_scope_requires_own_portfolio(self, client, account, http_app):
        from app.db_manager import get_db

        base = "/portfolio/api/simulator/simulations"
        with http_app.app_context():
            db = get_db()
            other = db.execute(
                "INSERT INTO accounts (username, created_at) VALUES ('other-portfolio-owner', datetime('now'))"
            ).lastrowid
            foreign_id = db.execute(
                "INSERT INTO portfolios (name, account_id) VALUES ('Private portfolio', ?)", (other,)
            ).lastrowid
            own_id = db.execute(
                "INSERT INTO portfolios (name, account_id) VALUES ('Own portfolio', ?)",
                (account['id'],),
            ).lastrowid
            db.commit()

        assert client.post(base, json={
            'name': 'Foreign', 'scope': 'portfolio', 'portfolio_id': foreign_id,
        }).status_code == 404
        for provenance in (
            {'cloned_from_portfolio_id': foreign_id},
            {'cloned_from_name': 'Fabricated source'},
        ):
            response = client.post(base, json={'name': 'Forged clone', **provenance})
            assert response.status_code == 400, response.get_json()
        created = client.post(base, json={
            'name': 'Owned', 'scope': 'portfolio', 'portfolio_id': own_id,
        })
        assert created.status_code == 201, created.get_json()
        simulation_id = created.get_json()['data']['simulation']['id']
        assert client.put(f"{base}/{simulation_id}", json={
            'scope': 'portfolio', 'portfolio_id': foreign_id,
        }).status_code == 404
        assert client.get(f"{base}/{simulation_id}").get_json()['data']['simulation']['portfolio_id'] == own_id

        switched = client.put(f"{base}/{simulation_id}", json={'scope': 'global'})
        assert switched.status_code == 200
        assert switched.get_json()['data']['simulation']['portfolio_id'] is None
        assert switched.get_json()['data']['simulation']['portfolio_name'] is None

        # Even legacy malformed records cannot expose another account's name.
        with http_app.app_context():
            db = get_db()
            db.execute('UPDATE simulations SET portfolio_id = ? WHERE id = ?',
                       (foreign_id, simulation_id))
            db.commit()
        listed = client.get(base).get_json()['data']['simulations']
        assert next(s for s in listed if s['id'] == simulation_id)['portfolio_name'] is None

    def test_simulation_crud_lifecycle(self, client, account):
        base = "/portfolio/api/simulator/simulations"
        created = client.post(base, json={"name": "HTTP lifecycle", "items": []})
        assert created.status_code == 201, created.get_json()
        simulation = created.get_json()["data"]["simulation"]
        simulation_id = simulation["id"]

        listed = client.get(base)
        assert listed.status_code == 200
        assert any(item["id"] == simulation_id for item in listed.get_json()["data"]["simulations"])

        fetched = client.get(f"{base}/{simulation_id}")
        assert fetched.status_code == 200
        assert fetched.get_json()["data"]["simulation"]["name"] == "HTTP lifecycle"

        updated = client.put(
            f"{base}/{simulation_id}",
            json={"name": "HTTP lifecycle updated", "items": [{"ticker": "HTTP"}]},
        )
        assert updated.status_code == 200
        assert updated.get_json()["data"]["simulation"]["name"] == "HTTP lifecycle updated"

        deleted = client.delete(f"{base}/{simulation_id}")
        assert deleted.status_code == 200
        assert client.get(f"{base}/{simulation_id}").status_code == 404

    def test_simulation_crud_does_not_cross_account_ownership(self, client, account, http_app):
        base = "/portfolio/api/simulator/simulations"
        created = client.post(base, json={"name": "Owned simulation"})
        assert created.status_code == 201
        simulation_id = created.get_json()["data"]["simulation"]["id"]

        from app.db_manager import get_db
        with http_app.app_context():
            db = get_db()
            other = db.execute(
                "INSERT INTO accounts (username, created_at) VALUES ('other-http-user', datetime('now'))"
            ).lastrowid
            db.commit()

        client.post(f"/api/select_account/{other}")
        assert client.get(f"{base}/{simulation_id}").status_code == 404
        assert client.put(f"{base}/{simulation_id}", json={"name": "hijacked"}).status_code == 404
        assert client.delete(f"{base}/{simulation_id}").status_code == 404

        client.post(f"/api/select_account/{account['id']}")
        assert client.get(f"{base}/{simulation_id}").status_code == 200


class TestRebalanceModeParam:
    def test_portfolio_data_without_mode_has_no_rebalanced(self, client, account):
        resp = client.get("/portfolio/api/simulator/portfolio-data")
        assert resp.status_code == 200
        assert "rebalanced" not in resp.get_json()

    def test_mode_param_returns_server_computed_plan(self, client, account):
        resp = client.get(
            "/portfolio/api/simulator/portfolio-data?mode=new-with-sells&amount=100")
        assert resp.status_code == 200
        data = resp.get_json()
        assert "rebalanced" in data
        # No builder targets exist in this fixture, so every portfolio comes
        # back as a zeroTarget entry that still carries a detailed plan.
        assert data["rebalanced"], "expected zeroTarget entries for untargeted portfolios"
        assert all(e.get("zeroTarget") for e in data["rebalanced"])
        for entry in data["rebalanced"]:
            assert {"targetValue", "discrepancy", "action", "detailed"} <= set(entry)
            detailed = entry["detailed"]
            assert detailed["totalBuys"] == detailed["totalSells"] == 0
            assert {"sectors", "totalBuys", "totalSells",
                    "portfolioTargetValue"} <= set(detailed)

    def test_invalid_mode_rejected(self, client, account):
        resp = client.get("/portfolio/api/simulator/portfolio-data?mode=bogus")
        assert resp.status_code == 400

    @pytest.mark.parametrize("query", [
        "mode=", "amount=NaN", "amount=Infinity", "amount=1e999", "amount=1e308",
        "amount=-1", "amount=true", "amount=", "amount=bad", "amount=1&amount=-1",
    ])
    def test_invalid_capital(self, client, account, query):
        prefix = "" if query.startswith("mode") else "mode=new-only&"
        url = "/portfolio/api/simulator/portfolio-data?"
        assert client.get(url + prefix + query).status_code == 400
        assert client.get(url + "mode=new-only&amount=0").get_json()["rebalanced"]

    def test_plan_and_review_use_same_funded_targets(self, http_app):
        from app.db_manager import get_db

        with http_app.test_client() as c:
            aid = c.post("/account/create", json={"username": "capital"}).get_json()["account_id"]
            with http_app.app_context():
                db = get_db()
                targets = []
                for name, value in [("Large", 800), ("Small", 200), ("Ignored", 1000)]:
                    pid = db.execute("INSERT INTO portfolios (name, account_id) VALUES (?, ?)",
                                     [name, aid]).lastrowid
                    cid = db.execute(
                        """INSERT INTO companies (name, identifier, sector, investment_type, portfolio_id, account_id)
                           VALUES (?, ?, 'Tech', 'Stock', ?, ?)""", [name, name.upper(), pid, aid]).lastrowid
                    db.execute("INSERT INTO company_shares (company_id, shares) VALUES (?, 1)", [cid])
                    db.execute("""INSERT INTO market_prices (identifier, price, price_eur, currency, last_updated)
                                  VALUES (?, ?, ?, 'EUR', datetime('now'))""", [name.upper(), value, value])
                    targets.append({"name": name, "allocation": 0 if name == "Ignored" else 50})
                for key, state in [("portfolios", targets), ("rules", {"maxPerStock": 100})]:
                    db.execute("""INSERT INTO expanded_state
                                  (account_id, page_name, variable_name, variable_type, variable_value)
                                  VALUES (?, 'builder', ?, 'json', ?)""", [aid, key, json.dumps(state)])
                db.commit()
            review = c.post("/portfolio/api/monthly-reviews", json={"period": "2026-10"}).get_json()["data"]["review"]
            for mode, amount, expected in [
                ("existing-only", 200, {"Large": -300, "Small": 300}),
                ("new-only", 0.01, {"Large": 0, "Small": 0.01}),
                ("new-with-sells", 200, {"Large": -200, "Small": 400}),
            ]:
                data = c.get("/portfolio/api/simulator/portfolio-data",
                             query_string={"mode": mode, "amount": amount}).get_json()
                assert {p["name"]: p["detailed"]["totalAction"] for p in data["rebalanced"]} == {
                    **expected, "Ignored": 0}
                assert all(p["action"] == p["detailed"]["totalAction"] for p in data["rebalanced"])
                assert data["summary"]["unallocated"] == 0
                assert data["summary"]["totalBuys"] == expected["Small"]
                review = c.patch(f"/portfolio/api/monthly-reviews/{review['id']}", json={
                    "version": review["version"], "mode": mode, "contribution": amount,
                }).get_json()["data"]["review"]
                actions = review["payload"]["recommendations"]["actions"]
                assert {a["portfolio"]: a["amount_eur"] * (1 if a["side"] == "buy" else -1)
                        for a in actions} == {k: v for k, v in expected.items() if v}


class TestMonthlyReviewApi:
    def test_persisted_override_and_custom_metrics(self, client, account, monkeypatch):
        from app.services import monthly_review_service as service
        from tests.test_monthly_review_service import _captured_snapshot

        snapshot = _captured_snapshot()
        snapshot["readiness"]["blocking"] = [{"code": "expired_price"}]
        holding = snapshot["holdings"][0]
        holding.update(value_source="custom", custom_value_date="2026-01-02 14:00:00", last_updated="2026-02-01")
        market = {**holding, "value_source": "market", "last_updated": "2026-01-02T10:00:00+00:00"}
        monkeypatch.setattr("app.routes.portfolio_data_api.get_portfolio_data", lambda _: [holding, market])
        monkeypatch.setattr(service, "capture_snapshot", lambda *_: snapshot)
        review = client.post("/portfolio/api/monthly-reviews", json={}).get_json()["data"]["review"]
        url = f"/portfolio/api/monthly-reviews/{review['id']}"
        key = review["payload"]["recommendations"]["actions"][0]["key"]
        decision = {"key": key, "decision": "accepted"}
        version = review["version"]
        for extra in ({}, {"readiness_override": True}):
            assert client.patch(url, json={"version": version, "action_decision": decision, **extra}).status_code == 422
        for enabled in (True, False):
            saved = client.patch(url, json={"version": version, "readiness_override": enabled})
            version = saved.get_json()["data"]["review"]["version"]
            assert client.get(url).get_json()["data"]["review"]["payload"]["inputs"]["readiness_override"] is enabled
            response = client.patch(url, json={"version": version, "action_decision": decision})
            if enabled:
                version = response.get_json()["data"]["review"]["version"]
                decision.update(decision="adjusted", adjusted_amount=10)
            else:
                assert response.status_code == 422
                assert client.post(url + "/complete", json={"version": version}).status_code == 422
        assert client.get("/portfolio/api/portfolio_metrics").get_json()["last_update"] == "2026-01-02T14:00:00+00:00"

    @pytest.mark.parametrize("mode", ["existing-only", "new-only", "new-with-sells"])
    def test_patch_capital_mode_persists_and_increments_version(self, client, account, mode):
        created = client.post(
            "/portfolio/api/monthly-reviews", json={"period": "2026-07"}
        ).get_json()["data"]["review"]
        url = f"/portfolio/api/monthly-reviews/{created['id']}"

        response = client.patch(url, json={"version": created["version"], "mode": mode})

        assert response.status_code == 200, response.get_json()
        updated = response.get_json()["data"]["review"]
        assert updated["payload"]["inputs"]["mode"] == mode
        assert updated["version"] == created["version"] + 1
        assert client.get(url).get_json()["data"]["review"] == updated

    def test_patch_invalid_capital_mode_rejected_without_mutation(self, client, account):
        created = client.post(
            "/portfolio/api/monthly-reviews", json={"period": "2026-07"}
        ).get_json()["data"]["review"]
        url = f"/portfolio/api/monthly-reviews/{created['id']}"

        response = client.patch(url, json={"version": created["version"], "mode": "bogus"})

        assert response.status_code == 422
        assert response.get_json()["error_code"] == "review_validation"
        unchanged = client.get(url).get_json()["data"]["review"]
        assert unchanged["version"] == created["version"]
        assert unchanged["payload"] == created["payload"]

    @pytest.mark.parametrize("invalid_version", [1.5, True])
    def test_patch_rejects_non_integer_versions_without_mutation(
        self, client, account, invalid_version
    ):
        created = client.post(
            "/portfolio/api/monthly-reviews", json={"period": "2026-07"}
        ).get_json()["data"]["review"]

        response = client.patch(
            f"/portfolio/api/monthly-reviews/{created['id']}",
            json={"version": invalid_version, "readiness_override": True},
        )

        assert response.status_code == 422
        assert response.get_json()["error_code"] == "review_validation"
        unchanged = client.get(
            f"/portfolio/api/monthly-reviews/{created['id']}"
        ).get_json()["data"]["review"]
        assert unchanged["version"] == created["version"]
        assert unchanged["payload"] == created["payload"]

    @pytest.mark.parametrize("invalid_version", [1.5, True])
    def test_complete_rejects_non_integer_versions_without_mutation(
        self, client, account, invalid_version
    ):
        created = client.post(
            "/portfolio/api/monthly-reviews", json={"period": "2026-07"}
        ).get_json()["data"]["review"]

        response = client.post(
            f"/portfolio/api/monthly-reviews/{created['id']}/complete",
            json={"version": invalid_version},
        )

        assert response.status_code == 422
        assert response.get_json()["error_code"] == "review_validation"
        unchanged = client.get(
            f"/portfolio/api/monthly-reviews/{created['id']}"
        ).get_json()["data"]["review"]
        assert unchanged["status"] == "draft"
        assert unchanged["version"] == created["version"]
        assert unchanged["payload"] == created["payload"]

    def test_account_scoped_versioned_review_lifecycle(self, client, account):
        created_response = client.post(
            "/portfolio/api/monthly-reviews", json={"period": "2026-07"}
        )
        assert created_response.status_code == 201, created_response.get_json()
        review = created_response.get_json()["data"]["review"]
        assert review["account_id"] == account["id"]
        assert review["status"] == "draft"
        assert review["payload"]["comparison"]["baseline"] is True

        listing = client.get("/portfolio/api/monthly-reviews")
        assert listing.status_code == 200
        assert any(
            item["id"] == review["id"]
            for item in listing.get_json()["data"]["reviews"]
        )

        stale = client.patch(
            f"/portfolio/api/monthly-reviews/{review['id']}",
            json={"version": review["version"] + 1, "readiness_override": True},
        )
        assert stale.status_code == 409
        assert stale.get_json()["error_code"] == "review_conflict"

        updated_response = client.patch(
            f"/portfolio/api/monthly-reviews/{review['id']}",
            json={"version": review["version"], "readiness_override": True},
        )
        assert updated_response.status_code == 200, updated_response.get_json()
        updated = updated_response.get_json()["data"]["review"]

        completed_response = client.post(
            f"/portfolio/api/monthly-reviews/{review['id']}/complete",
            json={"version": updated["version"]},
        )
        assert completed_response.status_code == 200, completed_response.get_json()
        completed = completed_response.get_json()["data"]["review"]
        assert completed["status"] == "completed"

        immutable = client.patch(
            f"/portfolio/api/monthly-reviews/{review['id']}",
            json={"version": completed["version"], "contribution": 1},
        )
        assert immutable.status_code == 409

    def test_review_id_is_not_readable_by_another_account(self, client, account):
        client.post(f"/api/select_account/{account['id']}")
        created = client.post("/portfolio/api/monthly-reviews", json={}).get_json()
        review_id = created["data"]["review"]["id"]

        other = client.post("/account/create", json={"username": "review-other"})
        assert other.status_code == 200
        assert client.get(
            f"/portfolio/api/monthly-reviews/{review_id}"
        ).status_code == 404

        client.post(f"/api/select_account/{account['id']}")

    def test_failed_review_capture_recovers_idempotently_from_import_job(
        self, http_app, client, account
    ):
        from app.db_manager import get_db

        receipt = {
            "receipt_version": 1,
            "filename": "recover.csv",
            "review_creation": {
                "status": "failed",
                "retryable": True,
                "retry_token": "http-review-recovery",
            },
        }
        with http_app.app_context():
            db = get_db()
            db.execute(
                """INSERT INTO background_jobs
                   (id, name, account_id, status, progress, total, result)
                   VALUES (?, 'csv_upload', ?, 'completed', 100, 100, ?)""",
                ["http-review-recovery", account["id"], json.dumps(receipt)],
            )
            db.commit()

        first = client.post(
            "/portfolio/api/monthly-reviews",
            json={"source_job_id": "http-review-recovery"},
        )
        second = client.post(
            "/portfolio/api/monthly-reviews",
            json={"source_job_id": "http-review-recovery"},
        )
        assert first.status_code == 201, first.get_json()
        assert second.status_code == 201, second.get_json()
        first_review = first.get_json()["data"]["review"]
        assert second.get_json()["data"]["review"]["id"] == first_review["id"]

        progress = client.get(
            "/portfolio/api/simple_upload_progress?job_id=http-review-recovery"
        ).get_json()
        assert progress["receipt"]["review_id"] == first_review["id"]
        assert progress["receipt"]["review_creation"]["status"] == "recovered"
