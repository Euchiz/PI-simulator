"""Authenticated browser operations on the same registries as the terminal."""
from contextlib import closing
from datetime import datetime, timezone
import json
import os
import re
import sqlite3
import subprocess
import threading
import time

import lab_decision
import lab_portal_feeds as feeds
import lab_slurm_queue
import lab_store

READERS = dict(feeds.READERS, calendar=feeds.calendar, tasks=feeds.tasks)
VIEWS = {"overview", "supply", "queue", "decisions", *READERS}
LOT = ("label", "location", "expiry")
ITEM = ("name", "category", "threshold")
ORDER = ("amount", "vendor", "catalog", "note")
FIELDS = {
    "create": (*ITEM, "unit", "amount", *LOT), "add-lot": ("amount", *LOT),
    "edit": (*ITEM, *LOT), "archive": (), "use": ("amount",), "restock": ("amount",),
    "plan": (*ORDER, "name", "unit"), "edit-order": (*ORDER, "name", "unit"),
    "ordered": (), "receive": LOT, "cancel-order": (),
}
ALIASES = {"label": "lot", "amount": "qty"}


class Conflict(ValueError):
    """Refresh the affected record before submitting a new change."""


def stock(home, data):
    action = data.get("action")
    if action not in FIELDS or not isinstance(data.get("operation"), str):
        raise ValueError("Check inventory action and operation ID.")
    fields = {ALIASES.get(k, k): data[k] for k in FIELDS[action] if k in data}
    if not all(isinstance(v, str) for v in fields.values()):
        raise ValueError("Expected text fields.")
    new = action == "create" or (action == "plan" and data.get("newItem") is True)
    if not new:
        revision = data.get("expectedRevision")
        if type(revision) is not int or revision < 1:
            raise ValueError("Refresh this item before saving.")
        fields["expected"] = revision
        if action in ("ordered", "receive", "cancel-order", "edit-order"):
            fields["order_id"] = data["orderId"]
        else:
            fields["item"] = data["itemId"]
            if action not in ("plan", "add-lot"):
                fields["lot_id"] = data["lotId"]
        for key in ("item", "lot_id", "order_id"):
            if key in fields and not re.fullmatch("[0-9a-f]{16}", fields[key]):
                raise ValueError("Invalid record ID.")
    try:
        result = lab_store.change(home, "add" if action == "create" else action,
                                  operation=data["operation"], **fields)
    except ValueError as exc:
        if str(exc).startswith(("This item changed", "Order already", "Already ordered")):
            raise Conflict("This record changed. Review the latest values and try again.") from None
        raise
    # A retry can refer to a receipt older than the current item revision.
    _, items = lab_store.inventory(home, thousandths=True)
    item = next(i for i in items if i["id"] == result["item"])
    return dict(item=item, revision=item["revision"])


def history(home, key):
    with closing(lab_store.read_db(home, "supply")) as db:
        records = []
        for r in db.execute("SELECT * FROM inventory_event ORDER BY revision DESC"):
            if json.loads(r["result"])["item"] == key:
                qty = json.loads(r["arguments"])[1].get("qty", "")
                records.append(dict(action=r["action"], actor=r["actor"], amount=qty,
                                    revision=r["revision"], at=r["stamp"]))
                if len(records) == 50:
                    break
        return records


def recent(agent):
    if agent["status"] == "LIVE":
        return True
    try:
        stamp = datetime.fromisoformat(agent["seen"].replace("Z", "+00:00"))
        return time.time() - stamp.timestamp() < 21600
    except (ValueError, AttributeError, KeyError):
        return False


class Dashboard:
    def __init__(self, home, task_edit):
        self.home = home
        self.task_edit = task_edit
        self.queue_time = float("-inf")
        self.queue = None
        self.queue_lock = threading.Lock()
        self.task_lock = threading.Lock()

    def jobs(self, refresh):
        if os.getenv("LAB_PROFILE") != "slurm":
            return dict(message="Slurm is disabled for this lab.")
        # Coalesce polling across tabs and throttle repeated manual requests.
        with self.queue_lock:
            if time.monotonic() - self.queue_time >= (2 if refresh else 15):
                try:
                    at, rows = lab_slurm_queue.collect(timeout=4)
                    self.queue = dict(snapshot=dict(at=at, rows=rows))
                except (ValueError, OSError, subprocess.SubprocessError):
                    self.queue = dict(message="Slurm unavailable. Try Refresh.")
                self.queue_time = time.monotonic()
            return self.queue

    def view(self, page, refresh):
        result = {}
        if page in ("overview", "queue", "agents"):
            result["queue"] = self.jobs(refresh)
        if page == "overview":
            result["summary"] = summary = {}
            try:
                count = sum(recent(a) for a in feeds.agents(self.home))
                summary["agents"] = dict(count=count, at=lab_store.now())
            except (ValueError, OSError, subprocess.SubprocessError):
                pass  # Missing counts stay unknown.
            try:
                count = feeds.rows(self.home, "knowledge.db",
                    "SELECT count(DISTINCT aim_id) AS n FROM aim_pending WHERE status='pending'")
                summary["knowledge"] = dict(count=int(count[0]["n"]), at=lab_store.now())
            except sqlite3.Error:
                pass
            page = "calendar"
        if page in READERS:
            rows = READERS[page](self.home)
            result[page] = dict(snapshot=dict(at=lab_store.now(), rows=rows))
        return result

    def request(self, method, path, data):
        if method == "GET":
            if path == "/api/supply":
                meta, items = lab_store.inventory(self.home, thousandths=True)
                return dict(meta, items=items)
            match = re.fullmatch(r"/api/supply/history/([0-9a-f]{16})", path)
            if match:
                return history(self.home, match[1])
            if path == "/api/decisions":
                return dict(requests=lab_decision.pending(self.home))
            match = re.fullmatch(r"/api/views/([a-z]+)(\?refresh=1)?", path)
            if match and match[1] in VIEWS:
                return self.view(match[1], bool(match[2]))
        elif method == "POST":
            if path == "/api/supply":
                return stock(self.home, data)
            match = re.fullmatch(r"/api/decisions/([0-9a-f]{16})", path)
            if match:
                lab_decision.clear(self.home, match[1])
                return {}
            if path == "/api/tasks":
                action = data["action"]
                if action == "new task":
                    fields = dict(title=lab_store.text(data["title"], "title", True),
                                  desc=lab_store.text(data["desc"], "description", True, 1000),
                                  priority=lab_store.text(data.get("priority"), "priority", limit=30))
                elif action in ("take", "finish", "release") and re.fullmatch(r"[1-9]\d{0,17}", data["id"]):
                    fields = {"note": lab_store.text(data.get("note"), "note", limit=500)} if action == "finish" else {}
                else:
                    raise ValueError("Invalid task action.")
                with self.task_lock:
                    self.task_edit(action, data, fields)
                return {}
        return None
