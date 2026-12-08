"""Local, read-only inventory queries and transactional replication from Sites."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from contextlib import closing

def observed():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def initialize(path, snapshot):
    if snapshot.get("version") != 1:
        raise ValueError("Unsupported inventory schema")
    fd,tmp = tempfile.mkstemp(prefix=".supply-",suffix=".db",dir=path.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(tmp)) as db, db:
            db.execute("CREATE TABLE item(id TEXT PRIMARY KEY, revision INTEGER NOT NULL, record TEXT NOT NULL)")
            db.execute("CREATE TABLE meta(revision INTEGER NOT NULL, checked TEXT NOT NULL)")
            for item in snapshot["items"]:
                put(db,item,item["revision"])
            db.execute("INSERT INTO meta VALUES(?,?)",(snapshot["revision"],observed()))
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def put(db,item,revision):
    record = dict(item)
    record.pop("revision",None)
    db.execute("INSERT OR REPLACE INTO item VALUES(?,?,?)",(item["id"],revision,json.dumps(record)))

def replicate(home, get):
    import fcntl
    path=home/"supply.db"
    with (home/".supply-sync.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if not path.exists():
            initialize(path,get("/api/supply"))
        with closing(sqlite3.connect(path,timeout=10)) as db:
            while True:
                cursor=db.execute("SELECT revision FROM meta").fetchone()[0]
                page=get("/api/supply/changes?after="+str(cursor))
                if page.get("version")!=1:
                    raise ValueError("Unsupported change feed")
                with db:
                    for event in page["changes"]:
                        rev=event["revision"]
                        if rev<=cursor: raise ValueError("Unordered change page")
                        put(db,event["item"],rev)
                        cursor=rev
                    db.execute("UPDATE meta SET revision=?, checked=?",(cursor,observed()))
                if len(page["changes"])<100:return cursor

def main():
    p=argparse.ArgumentParser(prog="lab supply",description="Query the local Supply Rack mirror.")
    p.add_argument("--json",action="store_true")
    sub=p.add_subparsers(dest="cmd")
    for name in ("list","find","show","status"):
        q=sub.add_parser(name);q.add_argument("--json",action="store_true",default=argparse.SUPPRESS)
        if name=="list":
            q.add_argument("--low",action="store_true");q.add_argument("--location")
        if name=="find": q.add_argument("term")
        if name=="show": q.add_argument("id")
    a=p.parse_args()
    path=Path(os.environ.get("LAB_HOME") or Path.home()/"lab")/"supply.db"
    if not path.exists():
        print("Inventory has not synced yet.",file=sys.stderr);return 1
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)) as db:
        db.execute("BEGIN")
        revision,checked=db.execute("SELECT revision,checked FROM meta").fetchone()
        stale=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(checked)).total_seconds()>900
        meta={"revision":revision,"last_checked":checked,"stale":stale}
        if a.cmd=="show":
            rows=db.execute("SELECT record,revision FROM item WHERE id=?",(a.id,)).fetchall()
            if not rows:
                print("Unknown item ID: "+a.id,file=sys.stderr);return 1
        elif a.cmd=="status":rows=[]
        else: rows=db.execute("SELECT record,revision FROM item ORDER BY id").fetchall()
    items=[]
    for raw,rev in rows:
        item=json.loads(raw);lots=item["lots"]
        total=sum(l["balance"] for l in lots if not l["archived"]);low=item["threshold"] is not None and total<=item["threshold"]
        if getattr(a,"low",False) and not low:continue
        if getattr(a,"location",None) and not any(a.location.casefold() in l["location"].casefold() for l in lots if not l["archived"]):continue
        terms=[item["name"],item["category"],item["id"]]+[s for l in lots for s in (l["location"],l["label"])]
        if getattr(a,"term",None) and not any(a.term.casefold() in s.casefold() for s in terms):continue
        item.update(total=total/1000,low=low,revision=rev)
        item["threshold"]=None if item["threshold"] is None else item["threshold"]/1000
        if a.cmd=="show":item["lots"]=[dict(l,balance=l["balance"]/1000) for l in lots]
        else:item.pop("lots")
        items.append(item)
    items.sort(key=lambda i:i["name"].casefold())
    if a.json:
        print(json.dumps(meta if a.cmd=="status" else dict(meta,items=items),ensure_ascii=False));return 0
    print("Inventory revision",revision,"· checked",checked,"·",("stale" if stale else "current"))
    if a.cmd!="status" and not items:print("No matching supplies.")
    for i in items:
        print(f"{i['id']}  {i['name']}  {i['total']:g} {i['unit']}"+("  LOW STOCK" if i["low"] else ""))
        for l in i.get("lots",[]):
            print("   ",l["label"] or l["id"],"·",l["location"],"·",l["balance"],i["unit"],"· expires",l["expiry"] or "unspecified", "· archived" if l["archived"] else "")
    return 0
