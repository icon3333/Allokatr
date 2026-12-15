"""Run with python -m tests.browser_decisions after building the frontend."""
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect

from tests.browser_account import BASE, run


def seed(folder):
    with sqlite3.connect(folder / "portfolio.db") as db:
        account, = db.execute("SELECT id FROM accounts").fetchone()
        pid = db.execute("INSERT INTO portfolios(name,account_id) VALUES ('core',?)", (account,)).lastrowid
        for name, ticker, sector, shares in [
            ("Alpha", "AAA", "Energy", 8), ("Beta", "BBB", "Industry", 2)
        ]:
            company = db.execute("""
                INSERT INTO companies(name,identifier,portfolio_id,account_id,sector,investment_type,thesis)
                VALUES (?,?,?,?,?,'Stock','Test')
            """, (name, ticker, pid, account, sector)).lastrowid
            db.execute("INSERT INTO company_shares(company_id, shares) VALUES (?,?)", (company, shares))
            db.execute("""
                INSERT INTO market_prices(identifier,price,currency,price_eur,last_updated,country)
                VALUES (?,100,'EUR',100,CURRENT_TIMESTAMP,'DE')
            """, (ticker,))


def targets(page):
    state = page.request.get(BASE + "/api/state?page=builder").json()
    return json.loads(state.get("portfolios", "[]"))


def check_pending_writes(page, nav, allocation):
    # Hold the first write open, edit again and leave before it returns.
    held = []
    page.route("**/api/state", lambda route: held.append(route), times=1)
    with page.expect_request(lambda r: r.url.endswith("/api/state") and r.method == "POST"):
        allocation.fill("81")
        allocation.press("Tab")
    allocation.fill("86")
    nav.get_by_role("link", name="Simulator").click()
    expect(page).to_have_url(BASE + "/plan")
    held[0].continue_()
    page.wait_for_url("**/simulator")
    assert targets(page)[0]["allocation"] == 86
    nav.get_by_role("link", name="Plan", exact=True).click()
    page.route("**/api/state", lambda r: r.fulfill(status=503), times=1)
    allocation.fill("90")
    page.get_by_role("link", name="Monthly review").click()
    retry = page.get_by_role("button", name="Retry saving", exact=True)
    expect(retry).to_be_visible()
    expect(page).to_have_url(BASE + "/plan")
    assert targets(page)[0]["allocation"] == 86
    with page.expect_response(lambda r: r.url.endswith("/api/state") and r.request.method == "POST"):
        retry.click()
    assert targets(page)[0]["allocation"] == 90
    print("PASS pending 81 → 86: latest saved before navigation; failed 90 stays in Plan, retry saved 90")
    page.get_by_text("New Capital Only", exact=True).click()
    amount = page.get_by_label("Investment in euros")
    amount.fill("154.75")
    allocation.fill("95")
    nav.get_by_role("link", name="Holdings", exact=True).click()
    page.wait_for_url("**/enrich")
    capital = page.request.get(BASE + "/api/state?page=plan").json()
    assert capital["capitalMode"] == "new-only" and float(capital["investmentAmount"]) == 154.75
    assert targets(page)[0]["allocation"] == 95
    nav.get_by_role("link", name="Plan", exact=True).click()
    expect(amount).to_have_value("154.75")
    page.get_by_text("Rebalance Existing Capital", exact=True).click()
    print("PASS simultaneous edits: 95% target, new-only, €154.75 persisted before Holdings and restored")


def check(page, folder, *, baseline=False):
    seed(folder)
    page.set_default_timeout(6000)
    page.goto(BASE + "/plan", wait_until="networkidle")
    if not baseline:
        page.get_by_text("Budget and concentration rules").click()
        for kind, cap in [("Stock", "2"), ("ETF", "5"), ("Crypto", "5")]:
            expect(page.get_by_label(f"Max % per {kind}")).to_have_value(cap)
        page.get_by_text("Budget and concentration rules").click()
    nav = page.get_by_role("navigation")
    allocation = page.get_by_label("Allocation percent for core")
    allocation.fill("75")
    nav.get_by_role("link", name="Simulator").click()
    page.wait_for_url("**/simulator", wait_until="networkidle")
    saved = targets(page)
    print("Immediate navigation: entered 75%, stored", [p["allocation"] for p in saved])
    if not baseline:
        assert saved[0]["allocation"] == 75

    nav.get_by_role("link", name="Plan", exact=True).click()
    if not baseline:
        check_pending_writes(page, nav, allocation)
        page.get_by_text("Budget and concentration rules").click()
    for label in ["Max % per Stock", "Max % per Sector", "Max % per Country"]:
        field = page.get_by_label(label)
        field.fill("100")
        field.press("Tab")
    allocation.fill("100")
    with page.expect_response(lambda r: r.url.endswith("/api/state") and r.request.method == "POST"
                              and r.request.post_data_json["page"] == "builder"):
        allocation.press("Tab")
    assert targets(page)[0]["allocation"] == 100
    nav.get_by_role("link", name="Simulator").click()
    page.get_by_text("Sandbox", exact=True).click()
    page.get_by_role("button", name="Clone Portfolio").click()
    dialog = page.get_by_role("dialog")
    if baseline:
        dialog.get_by_role("combobox").click()
        page.get_by_role("option", name="core").click()
    else:
        expect(dialog.get_by_role("combobox")).to_contain_text("core")
    dialog.get_by_role("button", name="Clone", exact=True).click()
    for name in ["Alpha", "Beta"]:
        row = page.locator("tbody tr").filter(has_text=name)
        row.get_by_text("€", exact=False).first.click()
        field = row.locator("input:visible").last
        field.fill("500")
        field.press("Enter")
    apply = page.get_by_role("button", name="Apply to Plan")
    before = targets(page)
    apply.click()
    expect(dialog.get_by_text("50.00%")).to_have_count(2)
    dialog.get_by_role("button", name="Cancel").click()
    assert targets(page) == before
    apply.click()
    dialog.get_by_role("button", name="Apply", exact=True).click()
    expect(dialog).to_have_count(0)
    weights = {p["companyName"]: p["weight"] for p in targets(page)[0]["positions"]}
    assert weights == {"Alpha": 50, "Beta": 50}, weights
    print("PASS Sandbox clone, cancel unchanged, applied", weights)
    if baseline:
        nav.get_by_role("link", name="Plan", exact=True).click()
    else:
        page.get_by_role("link", name="Check proposed trades").click()
    totals = page.get_by_text("Total Transactions:", exact=True).locator("..")
    expect(totals).to_contain_text("Buy: 300,00 €|Sell: 300,00 €")
    if not baseline:
        page.get_by_role("tab", name="Detailed Overview").click()
        details = page.get_by_role("tabpanel", name="Detailed Overview")
        for name in ["Alpha", "Beta"]:
            expect(details).to_contain_text(name)
    print("PASS €1,000 Plan: €300 buy / €300 sell")
    if baseline:
        nav.get_by_role("link", name="Review", exact=True).click()
    else:
        page.get_by_role("link", name="Monthly review", exact=True).click()
    page.get_by_role("button", name="Create monthly review").click()
    expect(page.get_by_text("Ready — no captured blockers or warnings.")).to_be_visible()
    if not baseline:
        page.get_by_role("link", name="Next undecided action (2 left)").click()
    for name in ["Alpha", "Beta"]:
        action = page.get_by_role("article", name=name, exact=True)
        expect(action).to_contain_text("€300.00")
        expect(action).to_contain_text("3 units")
        accept = action.get_by_role("button", name="accepted", exact=True)
        accept.click()
        expect(accept).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Complete review").click()
    expect(page.get_by_text("It is read-only.", exact=False)).to_be_visible()
    page.reload(wait_until="networkidle")
    expect(page.get_by_text("It is read-only.", exact=False)).to_be_visible()
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Export persisted decisions").click()
    csv = downloaded.value.path().read_text()
    assert csv.count("accepted") == 2 and "Alpha" in csv and "Beta" in csv, csv
    data = page.request.get(BASE + "/account/export").json()["data"]
    review = data["monthly_reviews"][0]
    payload = json.loads(review["payload"])
    assert review["status"] == "completed" and not payload["inputs"]["readiness_override"]
    assert payload["cash_summary"]["remaining_cash"] == 0
    assert {(a["security"], a["side"], a["amount_eur"]) for a in payload["recommendations"]["actions"]} == {
        ("Alpha", "sell", 300), ("Beta", "buy", 300)
    }
    assert sorted(row["shares"] for row in data["company_shares"]) == [2, 8]
    assert sorted(row["current_value"] for row in page.request.get(BASE + "/api/portfolio_data").json()) == [200, 800]
    print("PASS review: sell 3 Alpha / buy 3 Beta, no override, €0 left, completed, reload, CSV, holdings unchanged")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        run(Path(directory), scenario=check)
