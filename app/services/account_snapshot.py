"""Portable account data. Never copy account identity or the shared quote cache."""

import json
import math
import uuid
from datetime import datetime


VERSION = "2.0"
LEGACY_WARNING = (
    "Version 1.0 does not include cash or review history. Existing cash was kept; "
    "review history and price freshness were cleared. Missing holding sources default to manual."
)

# The same allowlist drives SELECT, file validation and INSERT. In particular,
# exclude obsolete columns still present on databases upgraded from older versions.
COLUMNS = {
    "portfolios": "id name",
    "companies": (
        "id name identifier sector thesis portfolio_id total_invested override_country "
        "country_manually_edited country_manual_edit_date custom_total_value custom_price_eur "
        "is_custom_value custom_value_date investment_type override_identifier "
        "identifier_manually_edited identifier_manual_edit_date source first_bought_date"
    ),
    "company_shares": "company_id shares override_share manual_edit_date is_manually_edited csv_modified_after_edit",
    "identifier_mappings": "id csv_identifier preferred_identifier company_name created_at updated_at",
    "simulations": (
        "id name scope portfolio_id items type cloned_from_portfolio_id cloned_from_name "
        "global_value_mode total_amount created_at updated_at"
    ),
    "expanded_state": "id page_name variable_name variable_type variable_value last_updated",
    "background_jobs": "id name status progress total result created_at updated_at",
    "monthly_reviews": (
        "id source_job_id period previous_review_id status version payload created_at updated_at completed_at"
    ),
}
LEGACY_REQUIRED = {
    "portfolios": "id name",
    "companies": "id name identifier sector portfolio_id",
    "company_shares": "company_id shares",
    "identifier_mappings": "csv_identifier preferred_identifier",
    "simulations": "name items",
    "expanded_state": "page_name variable_name variable_type variable_value",
}
NUMBERS = {"total_invested", "custom_total_value", "custom_price_eur", "shares", "override_share", "total_amount"}
FLAGS = {"country_manually_edited", "identifier_manually_edited", "is_custom_value",
         "is_manually_edited", "csv_modified_after_edit"}
REQUIRED_TEXT = {"name", "page_name", "variable_name", "variable_type", "csv_identifier",
                 "preferred_identifier", "period", "status"}


def export_snapshot(db, account_id):
    account = db.execute("SELECT cash,last_price_update FROM accounts WHERE id=?", [account_id]).fetchone()
    if not account:
        return None
    data = {"account": dict(account)}
    for table, fields in COLUMNS.items():
        # Bypass sqlite3's TIMESTAMP converter: old rows can have ISO offsets
        # and Flask's datetime serializer would change the original representation.
        columns = ", ".join(
            f"CAST({key} AS TEXT) AS {key}" if key.endswith("_at") or key == "last_updated" else key
            for key in fields.split()
        )
        where = "account_id=?"
        if table == "company_shares":
            where = "company_id IN (SELECT id FROM companies WHERE account_id=?)"
        rows = db.execute(f"SELECT {columns} FROM {table} WHERE {where} ORDER BY 1", [account_id])
        data[table] = [dict(row) for row in rows]
    return {"export_version": VERSION, "data": data}


def _require(condition):
    if not condition:
        raise ValueError("Invalid account archive")


def _unique_object(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs))
    return result


def _load(text, kind):
    value = json.loads(text, object_pairs_hook=_unique_object)
    _require(isinstance(value, kind))
    # Also catches non-finite numeric literals inside opaque nested settings.
    json.dumps(value, allow_nan=False, ensure_ascii=False).encode()
    return value


def _number(value):
    return type(value) in (float, int) and math.isfinite(value) and abs(value) < 2**63


def _validate_row(table, row, legacy):
    _require(isinstance(row, dict))
    fields = set(COLUMNS[table].split())
    if legacy:
        _require(set(LEGACY_REQUIRED[table].split()) <= row.keys())
        # 1.0 used SELECT *; ignore account ownership and retired deploy_* columns.
        for key in list(row):
            if key == "account_id" or (table == "simulations" and key.startswith("deploy_")):
                del row[key]
        _require(row.keys() <= fields)
        if table == "companies" and row.get("source") is None:
            row["source"] = "manual"
    else:
        _require(row.keys() == fields)
    for key, value in row.items():
        if key in REQUIRED_TEXT:
            _require(isinstance(value, str) and value.strip())
        elif key in ("sector", "variable_value", "items", "payload"):
            _require(isinstance(value, str))
        elif key == "id" and table == "background_jobs":
            _require(isinstance(value, str) and value)
        elif key in ("id", "company_id", "version"):
            _require(type(value) is int and 0 < value < 2**63)
        elif value is None:
            continue
        elif key in ("portfolio_id", "cloned_from_portfolio_id", "previous_review_id"):
            _require(type(value) is int and value > 0)
        elif key in NUMBERS:
            _require(_number(value) and (value >= 0 or key == "total_invested"))
        elif key in FLAGS:
            _require(type(value) is int and value in (0, 1))
        elif key in ("progress", "total"):
            _require(type(value) is int and 0 <= value < 2**63)
        else:
            _require(isinstance(value, str))
    if table == "companies":
        _require(row.get("source") in ("manual", "parqet", "ibkr"))
        _require(row.get("investment_type") in (None, "Stock", "Crypto", "ETF"))
    elif table == "simulations":
        _require(row.get("scope", "global") in ("global", "portfolio"))
        _require(row.get("scope") != "portfolio" or row.get("portfolio_id") is not None)
        _require(row.get("type", "overlay") in ("overlay", "portfolio"))
        _require(row.get("global_value_mode", "euro") in ("euro", "percent"))
    elif table == "background_jobs":
        _require(row["status"] in ("completed", "failed", "cancelled"))
    elif table == "monthly_reviews":
        _require(row["status"] in ("draft", "completed"))
        _require(row["created_at"] and row["updated_at"])
        _require(isinstance(_load(row["payload"], dict).get("snapshot"), dict))


def _new_ids(db, table, rows):
    if table == "background_jobs":
        return {r["id"]: str(uuid.uuid4()) for r in rows}
    # Called under BEGIN IMMEDIATE. Reserve above both current and retired IDs
    # so incoming links can be translated and checked before any DELETE.
    last = db.execute(f"SELECT COALESCE(MAX(id),0) FROM {table}").fetchone()[0]
    if table in ("simulations", "monthly_reviews"):
        seq = db.execute("SELECT seq FROM sqlite_sequence WHERE name=?", [table]).fetchone()
        if seq:
            last = max(last, seq[0])
    return {r["id"]: last + i for i, r in enumerate(rows, 1) if "id" in r}


def _ref(value, mapping):
    if value is None:
        return None
    if isinstance(value, str) and value.isdecimal():
        return str(mapping[int(value)])
    _require(type(value) is int)
    return mapping[value]


def _targets(targets, ids):
    _require(isinstance(targets, list))
    for target in targets:
        _require(isinstance(target, dict) and target.get("id") is not None)
        target["id"] = _ref(target["id"], ids["portfolios"])
        if "allocation" in target:
            _require(_number(target["allocation"]) and 0 <= target["allocation"] <= 100)
        positions = target.get("positions", [])
        _require(isinstance(positions, list))
        for position in positions:
            _require(isinstance(position, dict))
            if "companyId" in position:
                position["companyId"] = _ref(position["companyId"], ids["companies"])
            if "weight" in position:
                _require(_number(position["weight"]) and 0 <= position["weight"] <= 100)


def _remap_state(row, ids):
    key = row["page_name"], row["variable_name"]
    text = row["variable_value"]
    if key in (("simulator", "portfolioId"), ("performance", "selectedPortfolio")) and text.isdecimal():
        row["variable_value"] = _ref(text, ids["portfolios"])
    elif key in (("simulator", "overlaySimulationId"), ("simulator", "portfolioSimulationId")) and text:
        row["variable_value"] = _ref(text, ids["simulations"])
    elif key == ("builder", "portfolios"):
        targets = _load(text, list)
        _targets(targets, ids)
        row["variable_value"] = json.dumps(targets)
    elif key == ("builder", "expandedPortfolios"):
        expanded = _load(text, dict)
        row["variable_value"] = json.dumps({_ref(k, ids["portfolios"]): v for k, v in expanded.items()})
    elif row["variable_type"] == "object":
        _load(text, (list, dict))


def _remap_links(data, ids):
    for share in data["company_shares"]:
        share["company_id"] = ids["companies"][share["company_id"]]
    for company in data["companies"]:
        company["portfolio_id"] = _ref(company["portfolio_id"], ids["portfolios"])
    for row in data["expanded_state"]:
        _remap_state(row, ids)
    for sim in data["simulations"]:
        for key in ("portfolio_id", "cloned_from_portfolio_id"):
            sim[key] = _ref(sim.get(key), ids["portfolios"])
        items = _load(sim["items"], list)
        for item in items:
            _require(isinstance(item, dict))
            for key in ("value", "targetPercent"):
                if key in item:
                    _require(_number(item[key]) and item[key] >= 0)
            if "portfolio_id" in item:
                item["portfolio_id"] = _ref(item["portfolio_id"], ids["portfolios"])
            position = item.get("portfolioData")
            if position is not None:
                _require(isinstance(position, dict))
                if "id" in position:
                    position["id"] = _ref(position["id"], ids["companies"])
        sim["items"] = json.dumps(items)
    for job in data["background_jobs"]:
        if job["result"] and job["result"].lstrip().startswith("{"):
            receipt = _load(job["result"], dict)
            if receipt.get("review_id") is not None:
                receipt["review_id"] = _ref(receipt["review_id"], ids["monthly_reviews"])
            if receipt.get("job_id") is not None:
                receipt["job_id"] = ids["background_jobs"][receipt["job_id"]]
            job["result"] = json.dumps(receipt)
    linked_jobs = set()
    for review in data["monthly_reviews"]:
        if review["source_job_id"] is not None:
            _require(review["source_job_id"] not in linked_jobs)
            linked_jobs.add(review["source_job_id"])
            review["source_job_id"] = ids["background_jobs"][review["source_job_id"]]
        if review["previous_review_id"] is not None:
            previous = ids["monthly_reviews"][review["previous_review_id"]]
            _require(previous < review["id"])
            review["previous_review_id"] = previous
        # Completed payloads are frozen evidence, including historical IDs.
        if review["status"] == "draft":
            _remap_draft(review, ids)


def _remap_draft(review, ids):
    from app.services.monthly_review_snapshot import mutable_input_fingerprint

    payload = _load(review["payload"], dict)
    snapshot = payload["snapshot"]
    holdings = snapshot.get("holdings", [])
    targets = snapshot.get("targets", [])
    args = holdings, targets, snapshot.get("rules"), snapshot.get("cash")
    # A stale draft must remain stale. Never hash today's live holdings here.
    matched = snapshot.get("mutable_fingerprint") == mutable_input_fingerprint(*args)
    for holding in holdings:
        if holding.get("id") in ids["companies"]:
            holding["id"] = ids["companies"][holding["id"]]
    _targets(targets, ids)
    if matched:
        snapshot["mutable_fingerprint"] = mutable_input_fingerprint(*args)
    review["payload"] = json.dumps(payload)


def parse_archive(raw):
    archive = _load(raw.decode("utf-8-sig"), dict)
    legacy = archive["export_version"] == "1.0"
    _require(legacy or archive["export_version"] == VERSION)
    data = archive["data"]
    _require(isinstance(data, dict))
    _require(data.keys() == (set(LEGACY_REQUIRED) if legacy else set(COLUMNS) | {"account"}))
    if legacy:
        data.update(background_jobs=[], monthly_reviews=[])
    else:
        account = data["account"]
        _require(isinstance(account, dict) and account.keys() == {"cash", "last_price_update"})
        _require(_number(account["cash"]) and account["cash"] >= 0)
        if account["last_price_update"] is not None:
            datetime.fromisoformat(account["last_price_update"])

    for table in COLUMNS:
        rows = data[table]
        _require(isinstance(rows, list))
        for row in rows:
            _validate_row(table, row, legacy)
    return data


def remap_archive(db, data):
    ids = {}
    for table in COLUMNS:
        rows = data[table]
        if table != "company_shares":
            ids[table] = _new_ids(db, table, rows)
            _require(len(ids[table]) == sum("id" in row for row in rows))
            for row in rows:
                if "id" in row:
                    row["id"] = ids[table][row["id"]]
    for table, keys in (
        ("portfolios", ("name",)), ("companies", ("name",)),
        ("company_shares", ("company_id",)), ("identifier_mappings", ("csv_identifier",)),
        ("expanded_state", ("page_name", "variable_name")),
    ):
        _require(len({tuple(row[k] for k in keys) for row in data[table]}) == len(data[table]))
    _remap_links(data, ids)


def clear_positions(db, account_id):
    db.execute("""DELETE FROM company_shares WHERE company_id IN
                  (SELECT id FROM companies WHERE account_id=?)""", [account_id])
    db.execute("DELETE FROM companies WHERE account_id=?", [account_id])


def clear_account(db, account_id):
    clear_positions(db, account_id)
    for table in reversed(COLUMNS):
        if table not in ("companies", "company_shares"):
            db.execute(f"DELETE FROM {table} WHERE account_id=?", [account_id])


def restore(db, account_id, data):
    clear_account(db, account_id)
    for table, fields in COLUMNS.items():
        for row in data[table]:
            keys = [key for key in fields.split() if key in row]
            values = [row[key] for key in keys]
            if table != "company_shares":
                keys.append("account_id")
                values.append(account_id)
            placeholders = ",".join("?" for _ in keys)
            db.execute(f"INSERT INTO {table} ({','.join(keys)}) VALUES ({placeholders})", values)
    if "account" in data:
        account = data["account"]
        db.execute("UPDATE accounts SET cash=?,last_price_update=? WHERE id=?",
                   [account["cash"], account["last_price_update"], account_id])
    else:
        db.execute("UPDATE accounts SET last_price_update=NULL WHERE id=?", [account_id])
