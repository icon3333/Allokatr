"""Run from the repo root after `npm run build` in frontend: python -m tests.browser_account.

Requires Playwright Chromium or PLAYWRIGHT_CHANNEL=chrome. Starts its own Next
and Flask servers; never reuse an existing server for the restore test.
"""
import json
import logging
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server


BASE = "http://127.0.0.1:3301"


def check_dashboard(browser):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append(r.url) if r.status == 401 else None)
    page.goto(BASE, wait_until="networkidle")
    expect(page.get_by_text("Portfolio Status", exact=True)).to_be_visible()
    expect(page.get_by_text("Authentication required", exact=False)).to_have_count(0)
    assert not errors, errors
    page.goto(BASE + "/performance")
    expect(page.locator('main a[href="/enrich"]')).to_be_visible()
    page.goto(BASE + "/enrich", wait_until="networkidle")
    expect(page.locator("main")).not_to_contain_text("__none__")
    expect(page.get_by_text("No positions found.", exact=False)).to_be_visible()
    assert not errors, errors
    return page


def check_selection(browser):
    page = browser.new_page()
    page.route("**/auth/accounts", lambda route: route.fulfill(status=503), times=1)
    page.goto(BASE)
    page.get_by_role("button", name="Retry").click()
    expect(page.get_by_text("Portfolio Status", exact=True)).to_be_visible()
    page.close()

    page = browser.new_page()
    page.route("**/auth/accounts", lambda route: route.fulfill(json={"accounts": []}), times=1)
    page.goto(BASE)
    page.get_by_label("Username").fill("Browser fixture")
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_text("Portfolio Status", exact=True)).to_be_visible()
    page.close()
    page = browser.new_page()
    page.goto(BASE)
    page.get_by_role("button", name="Browser fixture").click()
    expect(page.get_by_text("Portfolio Status", exact=True)).to_be_visible()
    page.close()


def check_restore(page, folder):
    cash = BASE + "/api/account/cash"
    assert page.request.post(cash, data={"cash": 123.45}).ok
    assert page.request.post(BASE + "/api/add_company", data={
        "name": "Synthetic holding", "shares": 2, "total_value": 80, "sector": "Test",
    }).ok
    page.goto(BASE + "/account")
    with page.expect_download() as download:
        page.locator('a[href="/account/export"]').click()
    archive = folder / "account.json"
    download.value.save_as(archive)
    assert json.loads(archive.read_text())["data"]["companies"][0]["name"] == "Synthetic holding"
    assert page.request.post(cash, data={"cash": 0}).ok
    page.get_by_role("button", name="Import Data", exact=True).click()
    page.locator('input[type="file"]').set_input_files(archive)
    with page.expect_response(BASE + "/api/account/import") as restored:
        page.get_by_role("button", name="Import", exact=True).click()
    assert restored.value.ok, restored.value.status
    assert page.request.get(cash).json()["cash"] == 123.45
    page.goto(BASE + "/enrich")
    expect(page.locator('input[value="Synthetic holding"]')).to_be_visible()
    expect(page.locator("main")).not_to_contain_text("__none__")
    page.goto(BASE + "/performance", wait_until="networkidle")
    expect(page.get_by_role("cell", name="80,00 €", exact=True)).to_be_visible()


def check_csv(page):
    page.goto(BASE + "/enrich")
    open_dialog = page.get_by_role("button", name="Import CSV")
    open_dialog.click()
    file = page.get_by_label("CSV file", exact=False)
    file.focus()
    with page.expect_file_chooser() as chooser:
        page.keyboard.press("Enter")
    chooser.value.set_files({
        "name": "sample.csv", "mimeType": "text/csv",
        "buffer": b"date;price;shares;type;holdingname;identifier\n01.07.2026;10;1;buy;Example;EXAMPLE\n",
    })
    expect(page.locator("#csv-impact")).to_contain_text("Deletes")
    with patch("app.utils.csv_processing.update_prices_from_csv", side_effect=RuntimeError("Offline fixture")):
        page.get_by_role("button", name="Upload", exact=True).click()
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).to_have_count(0)
        open_dialog.click()
        page.wait_for_url("**/review?review=*")
        expect(page.get_by_text("sample.csv", exact=True)).to_be_visible()
        expect(page.get_by_text("Warning: One or more prices", exact=False)).to_be_visible()
        expect(page.get_by_role("button", name="Export persisted decisions")).to_be_disabled()
    page.goto(BASE + "/enrich")
    expect(page.locator('input[value="Synthetic holding"]')).to_be_visible()
    expect(page.get_by_role("cell", name="Example", exact=True).last).to_be_visible()


def check_plan(page):
    page.goto(BASE + "/plan")
    page.get_by_text("New Capital Only", exact=True).click()
    page.locator('input[type="number"].sensitive-value').last.fill("200")
    expect(page.get_by_text("Unallocated cash:", exact=True).locator("..")).to_contain_text("200,00")
    page.get_by_role("tab", name="Detailed Overview").click()
    expect(page.get_by_role("tabpanel", name="Detailed Overview")).to_be_visible()


def check_populated_archive(page):
    archive = page.request.get(BASE + "/account/export").json()
    result = page.request.post(BASE + "/api/account/import", multipart={
        "file": {"name": "full.json", "mimeType": "application/json",
                 "buffer": json.dumps(archive).encode()},
    })
    assert result.ok, result.text()
    data = page.request.get(BASE + "/account/export").json()["data"]
    assert data["monthly_reviews"][0]["source_job_id"] == data["background_jobs"][0]["id"]
    assert data["monthly_reviews"][0]["id"] != archive["data"]["monthly_reviews"][0]["id"]
    page.goto(BASE + "/simulator", wait_until="networkidle")
    expect(page.get_by_text("€100,00", exact=True)).to_be_visible()


def check_overlay(page):
    page.goto(BASE + "/simulator", wait_until="networkidle")
    for label, amount in [("First", 100), ("Second", 50)]:
        sector = page.get_by_placeholder("Sector...", exact=True)
        sector.fill(label)
        sector.press("Enter")
        page.get_by_text("€0", exact=True).last.click()
        field = page.locator("tbody input:visible").last
        field.fill(str(amount))
        field.press("Enter")
    page.get_by_role("button", name="Save As").click()
    with page.expect_response(lambda r: r.url.endswith("/api/state") and r.request.method == "POST"):
        page.get_by_placeholder("Simulation name").fill("Fixed amounts")
        page.get_by_role("button", name="Save", exact=True).click()
    page.reload(wait_until="networkidle")
    expect(page.get_by_text("€100,00", exact=True)).to_be_visible()
    expect(page.get_by_text("€50,00", exact=True)).to_be_visible()


def check_unheld_transfer(page):
    state = BASE + "/api/state"
    before = page.request.get(state + "?page=builder").json()
    pid = page.request.get(BASE + "/account/export").json()["data"]["portfolios"][0]["id"]
    items = [
        {"id": ticker, "name": name, "ticker": ticker, "source": "ticker", "portfolio_id": pid,
         "value": weight, "targetPercent": weight, "existsInPortfolio": held,
         "sector": "Test", "thesis": "Test", "country": "DE"}
        for ticker, name, weight, held in [
            ("EXAMPLE", "Example", 60, True), ("ABSENT", "Not held", 40, False)
        ]
    ]
    simulation = page.request.post(BASE + "/api/simulator/simulations", data={
        "name": "Partial target", "type": "portfolio", "items": items, "total_amount": 100,
    }).json()["data"]["simulation"]
    assert page.request.post(state, data={
        "page": "simulator", "mode": "portfolio", "portfolioSimulationId": str(simulation["id"]),
    }).ok
    page.reload(wait_until="networkidle")
    page.get_by_role("button", name="Apply to Plan").click()
    expect(page.get_by_text("Plan unchanged.", exact=False)).to_be_visible()
    expect(page.get_by_role("button", name="Apply", exact=True)).to_be_disabled()
    assert page.request.get(state + "?page=builder").json() == before


def run(folder):
    os.environ.update(
        APP_DATA_DIR=str(folder), DATABASE_URL=f"sqlite:///{folder / 'portfolio.db'}",
        DB_BACKUP_DIR=str(folder / "backups"), SECRET_KEY="local-browser-only",
        FLASK_ENV="development", SESSION_COOKIE_SECURE="false",
        NODE_OPTIONS="--dns-result-order=ipv4first", NEXT_TELEMETRY_DISABLED="1",
    )
    os.environ.pop("WERKZEUG_RUN_MAIN", None)
    from app.main import create_app

    app = create_app("development")
    logging.disable(logging.INFO)
    with make_server("127.0.0.1", 8065, app) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with subprocess.Popen(
            ["node", "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", "3301"],
            cwd="frontend", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        ) as next_server:
            try:
                for line in next_server.stdout:
                    print(line.rstrip())
                    if "Ready in" in line:
                        break
                else:
                    raise RuntimeError("Next failed to start")
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(channel=os.getenv("PLAYWRIGHT_CHANNEL"))
                    page = check_dashboard(browser)
                    check_selection(browser)
                    print("PASS first visit, retry, creation, selection and empty pages")
                    check_restore(page, folder)
                    print("PASS export, restore, cash and holding")
                    check_overlay(page)
                    print("PASS saved overlay reload")
                    check_csv(page)
                    print("PASS keyboard CSV, reopen, partial receipt and blocked review")
                    check_plan(page)
                    print("PASS Plan keeps new cash unallocated without targets")
                    check_populated_archive(page)
                    print("PASS archive with browser settings, overlay, import and draft")
                    check_unheld_transfer(page)
                    print("PASS 40% unheld Sandbox target leaves Plan unchanged")
                    browser.close()
            finally:
                next_server.terminate()
                server.shutdown()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        run(Path(directory))
