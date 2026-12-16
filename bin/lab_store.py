"""Local inventory and order transactions. Quantities are integer thousandths."""
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
import fcntl
import json
import re
import sqlite3
import uuid

from lab_identity import resolve_self

SCHEMA = """
CREATE TABLE IF NOT EXISTS stock(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, unit TEXT NOT NULL, category TEXT NOT NULL,
 threshold INTEGER, revision INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS lot(
 id TEXT PRIMARY KEY, item TEXT NOT NULL REFERENCES stock, location TEXT NOT NULL,
 label TEXT NOT NULL, expiry TEXT NOT NULL, balance INTEGER NOT NULL CHECK(balance>=0),
 archived INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS lots_by_item ON lot(item);
CREATE TABLE IF NOT EXISTS purchase(
 id TEXT PRIMARY KEY, item TEXT NOT NULL REFERENCES stock, amount INTEGER NOT NULL CHECK(amount>0),
 vendor TEXT NOT NULL, catalog TEXT NOT NULL, note TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('planned','ordered','received','cancelled')),
 plannedAt TEXT NOT NULL, orderedAt TEXT, receivedAt TEXT, cancelledAt TEXT, version INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS orders_by_item ON purchase(item);
CREATE TABLE IF NOT EXISTS inventory_event(
 revision INTEGER PRIMARY KEY, operation TEXT NOT NULL UNIQUE, actor TEXT NOT NULL,
 stamp TEXT NOT NULL, action TEXT NOT NULL, arguments TEXT NOT NULL, result TEXT NOT NULL);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def identifier():
    return uuid.uuid4().hex[:16]


def text(value, label, required=False, limit=160):
    value = "" if value is None else str(value).strip()
    if (required and not value) or len(value) > limit or any(not c.isprintable() for c in value):
        raise ValueError(f"Check {label}. Enter a single line up to {limit} characters.")
    return value


def quantity(value, allow_zero=False):
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,3})?", str(value)):
        raise ValueError("Use a nonnegative quantity with at most three decimal places.")
    amount = int(Decimal(str(value)) * 1000)
    if not amount and not allow_zero:
        raise ValueError("Quantity must be positive.")
    return amount


def number(value):
    return format(Decimal(str(value)), "f").rstrip("0").rstrip(".") if "." in str(value) else str(value)


def expiry(value):
    if not value:
        return ""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expiry requires YYYY-MM-DD.")
    return date.fromisoformat(value).isoformat()


@contextmanager
def write_db(home, name, init=False):
    path = home / (name + ".db")
    if path.is_symlink() or (home/"portal.json").exists() or (home/"supply-outbox.db").exists():
        raise ValueError("Use a separate lab home for a local installation. Existing Site data stays unchanged.")
    with (home/("." + name + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        uri = path.resolve().as_uri() + ("?mode=rwc" if init else "?mode=rw")
        with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db


def initialize(home):
    with write_db(home, "supply", True) as db:
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if names and "inventory_event" not in names:
            raise ValueError("Existing supply.db is not a local inventory. Preserve it and use a fresh lab.")
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                db.execute(stmt)


def read_db(home, name):
    path = home / (name + ".db")
    if path.is_symlink():
        raise ValueError("Unexpected database link.")
    db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")
    return db


def inventory(home, *, thousandths=False):
    with closing(read_db(home, "supply")) as db:
        event = db.execute("SELECT revision,stamp FROM inventory_event ORDER BY revision DESC LIMIT 1").fetchone()
        meta = dict(storage="local", revision=event[0] if event else 0, updated=event[1] if event else "")
        items = {r["id"]: dict(r, lots=[], orders=[]) for r in db.execute("SELECT * FROM stock ORDER BY name COLLATE NOCASE,id")}
        for r in db.execute("SELECT * FROM lot ORDER BY rowid"):
            items[r["item"]]["lots"].append(dict(r, archived=bool(r["archived"])))
        for r in db.execute("SELECT * FROM purchase ORDER BY rowid"):
            items[r["item"]]["orders"].append(dict(r, amount=r["amount"] if thousandths else r["amount"]/1000))
        for item in items.values():
            amount = sum(lot["balance"] for lot in item["lots"] if not lot["archived"])
            item.update(total=amount if thousandths else amount/1000, low=item["threshold"] is not None and amount <= item["threshold"])
            if thousandths:
                continue
            if item["threshold"] is not None:
                item["threshold"] /= 1000
            for lot in item["lots"]:
                lot["balance"] /= 1000
        return meta, list(items.values())


def orders(items):
    return [dict(order, name=i["name"], unit=i["unit"], itemId=i["id"], revision=i["revision"])
            for i in items for order in i["orders"]]


def receipt(home, operation):
    with closing(read_db(home, "supply")) as db:
        row = db.execute("SELECT result FROM inventory_event WHERE operation=?", (operation,)).fetchone()
        if not row:
            raise ValueError("Unknown operation.")
        return json.loads(row[0])


def get(db, table, key):
    row = db.execute(f"SELECT * FROM {table} WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError(f"Unknown {table} ID. Refresh and check the selection.")
    return row


def change(home, action, *, operation=None, expected=None, **fields):
    """One write lock covers validation, mutation, revision and replay receipt."""
    actor = resolve_self() or "owner"
    op = identifier() if operation is None else operation
    if not re.fullmatch("[a-zA-Z0-9_-]{1,80}", op):
        raise ValueError("Invalid operation ID.")
    request = json.dumps([action, fields, expected], sort_keys=True)
    with write_db(home, "supply") as db:
        old = db.execute("SELECT * FROM inventory_event WHERE operation=?", (op,)).fetchone()
        if old:
            if old["arguments"] != request or old["actor"] != actor:
                raise ValueError("Operation ID was already used for a different change.")
            return json.loads(old["result"])
        revision = db.execute("SELECT coalesce(max(revision),0)+1 FROM inventory_event").fetchone()[0]
        stamp = now()
        result = dict(status="saved", operation=op, revision=revision, action=action)
        item_id = fields.get("item")
        order_id = fields.get("order_id")
        if action in ("edit-order","ordered","receive","cancel-order") and not order_id:
            raise ValueError("An order ID is required.")
        if order_id:
            order = get(db, "purchase", order_id)
            item_id = order["item"]
            if order["status"] not in ("ordered", "planned"):
                raise ValueError("Order already " + order["status"])
            result["order"] = order_id
        if action == "add" or (action == "plan" and not item_id):
            item_id = identifier()
            level = fields.get("threshold")
            db.execute("INSERT INTO stock VALUES(?,?,?,?,?,?)", (
                item_id, text(fields.get("name"), "name", True), text(fields.get("unit"), "unit", True, 32),
                text(fields.get("category"), "category"), quantity(level, True) if level not in ("", None) else None, revision))
        elif action == "plan" and (fields.get("unit") or fields.get("name")):
            raise ValueError("Reorders use the existing item name and unit.")
        item = get(db, "stock", item_id)
        if expected is not None and expected != item["revision"]:
            raise ValueError("This item changed. Refresh and review it before saving.")
        result["item"] = item_id
        if action == "plan":
            key = identifier()
            db.execute("""INSERT INTO purchase(id,item,amount,vendor,catalog,note,status,plannedAt,version)
                          VALUES(?,?,?,?,?,?,'planned',?,1)""",
                       (key, item_id, quantity(fields["qty"]), text(fields.get("vendor"), "vendor"),
                        text(fields.get("catalog"), "catalog"), text(fields.get("note"), "note", limit=500), stamp))
            result.update(order=key, state="planned")
        elif action == "edit-order":
            if fields.get("name") is not None or fields.get("unit") is not None:
                if (db.execute("SELECT 1 FROM lot WHERE item=?", (item_id,)).fetchone()
                        or db.execute("SELECT count(*) FROM purchase WHERE item=?", (item_id,)).fetchone()[0] != 1):
                    raise ValueError("Reorders use the existing stock name and unit.")
                db.execute("UPDATE stock SET name=?,unit=? WHERE id=?",
                           (text(fields.get("name",item["name"]), "name", True),
                            text(fields.get("unit",item["unit"]), "unit", True, 32), item_id))
            db.execute("""UPDATE purchase SET amount=?,vendor=?,catalog=?,note=?,version=version+1 WHERE id=?""",
                       (quantity(fields["qty"]) if "qty" in fields else order["amount"],
                        text(fields.get("vendor",order["vendor"]), "vendor"),
                        text(fields.get("catalog",order["catalog"]), "catalog"),
                        text(fields.get("note",order["note"]), "note", limit=500), order_id))
            result["state"] = order["status"]
        elif action in ("ordered", "cancel-order", "receive"):
            if action == "ordered" and order["status"] != "planned":
                raise ValueError("Already ordered.")
            if action == "receive" and order["status"] != "ordered":
                raise ValueError("Mark ordered before receiving.")
            state = {"ordered":"ordered","receive":"received","cancel-order":"cancelled"}[action]
            db.execute(f"UPDATE purchase SET status=?, {state}At=?,version=version+1 WHERE id=?", (state,stamp,order_id))
            result["state"] = state
        elif action not in ("add","add-lot","edit","archive","use","restock"):
            raise ValueError("Unknown inventory action.")
        if action in ("add","add-lot","receive"):
            lot_id = order_id if action == "receive" else identifier()
            amount = order["amount"] if action == "receive" else quantity(fields["qty"], True)
            db.execute("INSERT INTO lot VALUES(?,?,?,?,?,?,0)", (lot_id, item_id,
                       text(fields.get("location"), "location", True), text(fields.get("lot"), "lot"),
                       expiry(fields.get("expiry")), amount))
            result["lot"] = lot_id
        if action in ("edit","archive","use","restock"):
            active = db.execute("SELECT * FROM lot WHERE item=? AND archived=0", (item_id,)).fetchall()
            if fields.get("lot_id"):
                active = [lot for lot in active if lot["id"] == fields["lot_id"]]
            if len(active) != 1:
                raise ValueError("Select one active lot with --lot-id. See lab supply show ITEM.")
            lot = active[0]
            result["lot"] = lot["id"]
            if action == "edit":
                level = item["threshold"]
                if "threshold" in fields:
                    level = quantity(fields["threshold"], True) if fields["threshold"] != "" else None
                db.execute("UPDATE stock SET name=?,category=?,threshold=? WHERE id=?",
                           (text(fields.get("name",item["name"]), "name", True),
                            text(fields.get("category",item["category"]), "category"), level, item_id))
                db.execute("UPDATE lot SET label=?,location=?,expiry=? WHERE id=?",
                           (text(fields.get("lot",lot["label"]), "lot"),
                            text(fields.get("location",lot["location"]), "location", True),
                            expiry(fields.get("expiry",lot["expiry"])),lot["id"]))
            elif action == "archive":
                if lot["balance"]:
                    raise ValueError("Only empty lots can be archived.")
                db.execute("UPDATE lot SET archived=1 WHERE id=?", (lot["id"],))
            else:
                delta = quantity(fields["qty"]) * (-1 if action == "use" else 1)
                new = lot["balance"] + delta
                if not 0 <= new <= 999999999999:
                    raise ValueError("Change exceeds available stock or supported quantity.")
                db.execute("UPDATE lot SET balance=? WHERE id=?", (new,lot["id"]))
        db.execute("UPDATE stock SET revision=? WHERE id=?", (revision,item_id))
        db.execute("INSERT INTO inventory_event VALUES(?,?,?,?,?,?,?)",
                   (revision,op,actor,stamp,action,request,json.dumps(result)))
        return result
