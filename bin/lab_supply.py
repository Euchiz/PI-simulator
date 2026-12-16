"""Local stock and purchases, shared by people and their agents."""
import argparse
import json
import sqlite3
import sys
from lab_identity import LAB
from lab_store import change, inventory, number, orders, receipt

ACTIONS = ("add", "add-lot", "use", "restock", "edit", "archive", "plan",
           "edit-order", "ordered", "receive", "cancel-order")


def parser():
    p = argparse.ArgumentParser(prog="lab supply", description=__doc__,
        epilog="Stock uses item IDs. Select --lot-id when multiple lots exist. Use orders --status all for history.")
    p.add_argument("--json", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    for name in ("list","find","show","status","orders","receipt",*ACTIONS):
        q = sub.add_parser(name)
        q.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        if name == "list":
            q.add_argument("--low",action="store_true")
            q.add_argument("--location")
        if name in ("find","show","receipt"):
            q.add_argument({"find":"term","show":"id","receipt":"operation"}[name])
        if name == "orders":
            q.add_argument("--status", choices=["planned","ordered","received","cancelled","all"])
        if name not in ACTIONS:
            continue
        q.add_argument("--operation", help="Reuse this ID for an exact retry")
        q.add_argument("--expected", type=int, help="Require this item revision")
        q.add_argument("--no-wait", action="store_true", help=argparse.SUPPRESS)
        if name == "plan":
            g = q.add_mutually_exclusive_group(required=True)
            g.add_argument("--name")
            g.add_argument("--item")
        elif name in ("edit-order","ordered","receive","cancel-order"):
            q.add_argument("order_id")
        elif name != "add":
            q.add_argument("item")
        if name in ("use","restock","archive","edit"):
            q.add_argument("--lot-id")
        if name in ("add","edit","edit-order"):
            q.add_argument("--name",required=name=="add")
        if name in ("add","edit"):
            q.add_argument("--category")
            q.add_argument("--threshold", help="Low stock threshold, empty to remove")
        if name in ("add","plan","edit-order"):
            q.add_argument("--unit",required=name=="add")
        if name in ("add","add-lot","use","restock","plan","edit-order"):
            q.add_argument("--qty",required=name!="edit-order")
        if name in ("add","add-lot","edit","receive"):
            q.add_argument("--location",required=name!="edit")
            q.add_argument("--lot")
            q.add_argument("--expiry")
        if name in ("plan","edit-order"):
            for field in ("vendor","catalog","note"):
                q.add_argument("--"+field)
    return p


def main():
    a = parser().parse_args()
    try:
        if a.cmd in ACTIONS or a.cmd=="receipt":
            fields = {k:v for k,v in vars(a).items() if v is not None and k not in ("cmd","no_wait","json")}
            result = receipt(LAB,a.operation) if a.cmd=="receipt" else change(LAB,a.cmd,**fields)
            print(json.dumps(result) if a.json else " · ".join(f"{k} {v}" for k,v in result.items()))
            return 0
        meta, items = inventory(LAB)
        if a.cmd=="status":
            print(json.dumps(meta) if a.json else f"Local inventory · revision {meta['revision']} · {meta['updated'] or 'empty'}")
            return 0
        if a.cmd=="orders":
            allowed = ("planned","ordered") if not a.status else (a.status,)
            out = [o for o in orders(items) if a.status=="all" or o["status"] in allowed]
            if a.json:
                print(json.dumps(dict(meta,orders=out)))
            else:
                for o in out:
                    print(" · ".join(filter(None,[o["id"],o["status"],o["name"],
                          number(o["amount"])+" "+o["unit"],o["vendor"],o["catalog"],o["note"]])))
                if not out:
                    print("No matching orders.")
            return 0
        out = []
        for item in items:
            active = [l for l in item["lots"] if not l["archived"]]
            if a.cmd == "show":
                if item["id"] != a.id:
                    continue
            else:
                if not active or (getattr(a,"low",False) and not item["low"]):
                    continue
                if getattr(a,"location",None) and not any(a.location.casefold() in l["location"].casefold() for l in active):
                    continue
                terms = [item["name"],item["category"],item["id"]]+[s for l in active for s in (l["location"],l["label"])]
                if a.cmd=="find" and not any(a.term.casefold() in v.casefold() for v in terms):
                    continue
                item.pop("lots")
            out.append(item)
        if not out and a.cmd=="show":
            raise ValueError("Unknown item ID.")
        if a.json:
            print(json.dumps(dict(meta,items=out)))
        else:
            if not out:
                print("No matching supplies.")
            for i in out:
                print(f"{i['id']}  {i['name']}  {number(i['total'])} {i['unit']}"+("  LOW STOCK" if i["low"] else ""))
                for lot in i.get("lots",[]):
                    print("   ",lot["id"],lot["label"],"·",lot["location"],"·",number(lot["balance"]),i["unit"],
                          "· expires",lot["expiry"] or "unspecified", "· archived" if lot["archived"] else "")
    except (OSError,ValueError,sqlite3.Error) as exc:
        print("lab supply:",exc,file=sys.stderr)
        return 1
