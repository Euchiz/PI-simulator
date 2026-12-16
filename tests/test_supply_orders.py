"""Local stock changes, receipts, stale forms and competing users."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0,str(BIN))
from lab_store import change, initialize, inventory, orders


class SupplyOrders(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.env = dict(PATH=os.environ["PATH"],HOME=folder.name,LAB_HOME=folder.name,LAB_FROM="tester")
        env = patch.dict(os.environ,self.env,clear=True)
        env.start()
        self.addCleanup(env.stop)
        initialize(self.home)

    def cli(self, *args):
        return json.loads(subprocess.check_output([BIN/"lab","supply","--json",*args],env=self.env))

    def test_stock_orders_and_atomic_delivery(self):
        added = self.cli("add","--name","Boxes","--unit","packs","--qty","3","--location","Shelf","--threshold","2")
        key = added["item"]
        order = self.cli("plan","--item",key,"--qty","2","--vendor","Shop")["order"]
        self.cli("edit-order",order,"--qty","2.125","--note","edited")
        self.assertEqual(self.cli("orders")["orders"][0]["amount"],2.125)
        self.assertEqual(self.cli("find","Shelf")["items"][0]["total"],3)
        self.cli("ordered",order)
        with self.assertRaises(ValueError):
            change(self.home,"receive",order_id=order,location="Bench",expiry="2025-02-29")
        self.assertEqual(self.cli("orders")["orders"][0]["status"],"ordered")
        args = ("receive",order,"--location","Bench","--lot","A","--operation","delivery-1")
        result = self.cli(*args)
        self.assertEqual(result,self.cli(*args))
        self.assertEqual(result,self.cli("receipt","delivery-1"))
        self.assertEqual(self.cli("orders")["orders"],[])
        self.assertEqual(self.cli("orders","--status","received")["orders"][0]["id"],order)
        item = self.cli("show",key)["items"][0]
        self.assertEqual(item["total"],5.125)
        self.assertEqual(len(item["lots"]),2)
        self.assertFalse((self.home/"supply-outbox.db").exists())

    def test_competing_receipts_and_stock_adjustments(self):
        result = change(self.home,"plan",name="Labels",unit="box",qty="2")
        key, order = result["item"],result["order"]
        def attempt(action,**fields):
            try:
                change(self.home,action,**fields)
                return True
            except ValueError:
                return False
        self.assertFalse(attempt("receive",order_id=order,location="A"))
        change(self.home,"ordered",order_id=order)
        with ThreadPoolExecutor(max_workers=4) as workers:
            ok = list(workers.map(lambda _:attempt("receive",order_id=order,location="A"),range(4)))
            self.assertEqual(sum(ok),1)
            ok = list(workers.map(lambda _:attempt("use",item=key,qty="0.5"),range(8)))
            self.assertEqual(sum(ok),4)
        meta, items = inventory(self.home)
        self.assertEqual(meta["revision"],7)
        self.assertEqual(len(items[0]["lots"]),1)
        self.assertEqual(items[0]["total"],0)
        self.assertEqual(orders(items)[0]["status"],"received")

    def test_balances_stale_edit_archive_and_cancel(self):
        args = dict(name="Labels",unit="box",qty="0.125",location="A",threshold="0.12")
        for bad in ("1e3","0.0001","NaN","-2",""):
            with self.assertRaises(ValueError):
                change(self.home,"add",**{**args,"qty":bad})
        key = change(self.home,"add",**args)["item"]
        self.assertFalse(self.cli("list","--low")["items"])
        change(self.home,"use",item=key,qty="0.005",operation="stock1")
        self.assertTrue(self.cli("list","--low")["items"][0]["low"])
        for action,kw in (("edit",dict(expected=1,location="new")), ("archive",{}),
                          ("use",dict(qty="0.121")),("restock",dict(qty="1",operation="stock1"))):
            with self.assertRaises(ValueError):
                change(self.home,action,item=key,**kw)
        change(self.home,"edit",item=key,name="Blue labels",location="B",threshold="")
        change(self.home,"use",item=key,qty="0.12")
        change(self.home,"archive",item=key)
        self.assertFalse(self.cli("list")["items"])
        change(self.home,"add-lot",item=key,qty="4",location="C")
        change(self.home,"restock",item=key,qty="1.2")
        self.assertEqual(self.cli("show",key)["items"][0]["total"],5.2)
        plan = change(self.home,"plan",item=key,qty="4")
        change(self.home,"cancel-order",order_id=plan["order"])
        with self.assertRaises(ValueError):
            change(self.home,"ordered",order_id=plan["order"])

    def test_reject_old_mirror(self):
        old = self.home/"old"
        old.mkdir()
        with sqlite3.connect(old/"supply.db") as db:
            db.execute("CREATE TABLE item(record TEXT)")
            db.execute("INSERT INTO item VALUES ('preserved')")
        with self.assertRaises(ValueError):
            initialize(old)
        with sqlite3.connect(old/"supply.db") as db:
            self.assertEqual(db.execute("SELECT * FROM item").fetchall(),[("preserved",)])
        (self.home/"portal.json").write_text("{}")
        with self.assertRaises(ValueError):
            change(self.home,"add",name="Labels",unit="box",qty="1",location="C")
