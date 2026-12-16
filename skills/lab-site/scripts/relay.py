#!/usr/bin/env python3
"""Publish this user's Slurm queue and lab feeds to the private portal."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
import sqlite3
import sys
import subprocess
import termios
import time
import urllib.error
import urllib.request


PORTAL = None
FEEDS = ()
AVAILABLE = ("calendar","queue","agents","knowledge","data","bookshelf")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get_keys():
    terminal = sys.stdin.isatty()
    if terminal:
        old = termios.tcgetattr(0)
        mode = termios.tcgetattr(0)
        mode[3] &= ~termios.ECHO
        termios.tcsetattr(0, termios.TCSANOW, mode)
    try:
        print("Ready for the portal service credential on stdin (hidden).", flush=True)
        keys = json.loads(sys.stdin.readline())
    finally:
        if terminal:
            termios.tcsetattr(0, termios.TCSANOW, old)
    if not isinstance(keys, dict) or not isinstance(keys.get("portal"), str) or not keys["portal"]:
        raise ValueError("The private portal credential is required")
    return keys


def call(origin, path, token, data=None):
    headers = {"OAI-Sites-Authorization": "Bearer " + token}
    body = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data, separators=(",", ":")).encode()
    request = urllib.request.Request(origin + path, data=body, headers=headers,
                                     method="GET" if data is None else "PUT")
    with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
        return json.load(response)


def load_readers(code):
    global READERS, queue
    folder = code.resolve(strict=True) / "bin"
    if not (folder/"lab_portal_feeds.py").is_file():
        raise ValueError("Supply --code with the installed PI-simulator directory.")
    sys.path.insert(0,str(folder))
    import lab_portal_feeds
    from lab_slurm_queue import collect
    READERS = dict(lab_portal_feeds.READERS, calendar=lab_portal_feeds.calendar)
    queue = collect


def observe(feed, home):
    if feed == "queue":
        return queue()
    rows = READERS[feed](home)
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"), rows


def stamp(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def sync(keys, lab_home, previous, once=False):
    ok = True
    requests = call(PORTAL, "/api/sync/requests", keys["portal"])
    intervals = {"calendar":300,"queue":60,"agents":120,"knowledge":600,"data":600,"bookshelf":600}
    for feed, interval in intervals.items():
        if feed not in FEEDS:
            continue
        try:
            last_at, last_ack, next_check = previous.get(feed, ("", "", 0))
            target = requests[feed]["request"] or {}
            requested = target.get("id", "") != last_ack
            if time.monotonic() < next_check and not requested and not once:
                continue
            at, rows = observe(feed,lab_home)
            ack = last_ack
            if requested:
                baseline = target.get("after")
                if feed != "queue" or (stamp(at) >= stamp(target["requestedAt"]) and
                                           (not baseline or stamp(at) > stamp(baseline))):
                    ack = target["id"]
            if at != last_at or ack != last_ack or not requests[feed]["exists"]:
                snapshot = {"version": 1, "at": at, "rows": rows, "ack": ack}
                digest = hashlib.sha256(json.dumps(rows,separators=(",",":")).encode()).hexdigest()
                snapshot["digest"] = digest
                upload = snapshot
                if feed in READERS and previous.get(("digest",feed))==digest:
                    upload = {k:v for k,v in snapshot.items() if k!="rows"}
                try:
                    receipt = call(PORTAL, "/api/sync/" + feed, keys["portal"], upload)
                except urllib.error.HTTPError as exc:
                    if upload is snapshot or exc.code!=409: raise
                    receipt = call(PORTAL, "/api/sync/" + feed, keys["portal"], snapshot)
                if receipt.get("at") != at or receipt.get("count") != len(rows):
                    raise ValueError("Receipt mismatch")
                previous["digest",feed]=digest
                print(feed, at, len(rows), "confirmed", flush=True)
            previous[feed] = (at, ack, time.monotonic() + interval)
        except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as exc:
            print(feed, type(exc).__name__, getattr(exc, "code", ""), flush=True)
            ok = False
    return ok


def origin(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"https://[a-z0-9][a-z0-9-]*(?:\.[a-z0-9][a-z0-9-]*)*\.chatgpt\.site/?", value):
        raise ValueError("Use the HTTPS origin of your own private ChatGPT Site, without a path.")
    return value.rstrip("/")


def run():
    global PORTAL, FEEDS
    p = argparse.ArgumentParser(description="Optional read-only lab feeds for a private ChatGPT Site.")
    p.add_argument("--code",type=Path,default=Path.home()/".local/share/pi-simulator")
    p.add_argument("--home",type=Path,default=Path(os.getenv("LAB_HOME") or Path.home()/"lab"))
    p.add_argument("--feeds",nargs="+",choices=AVAILABLE,required=True)
    p.add_argument("--origin",help="Owner-approved private Site, required for publishing")
    group=p.add_mutually_exclusive_group()
    group.add_argument("--once",action="store_true",help="Upload selected feeds once")
    group.add_argument("--watch",action="store_true",help="Upload selected feeds and poll for refresh requests")
    group.add_argument("--verify",action="store_true",help="Read back the selected feeds and compare")
    args=p.parse_args()
    load_readers(args.code)
    lab_home=args.home.resolve(strict=True)
    FEEDS=list(dict.fromkeys(args.feeds))
    if not (args.once or args.verify or args.watch):
        for feed in FEEDS:
            _, records=observe(feed,lab_home)
            print(feed,len(records),"rows",", ".join(records[0].keys()) if records else "empty")
        print("Preview only. No upload.")
        return 0
    PORTAL=origin(args.origin)
    keys=get_keys()
    if args.verify:
        for feed in FEEDS:
            _, rows=observe(feed,lab_home)
            state = call(PORTAL, "/api/views/" + feed, keys["portal"])
            obs = state[feed]["snapshot"]
            if feed == "queue" and obs is not None:
                def comparable(records):
                    return [{k:v for k,v in job.items() if k!="elapsed"} for job in records]
                age = (dt.datetime.now(dt.timezone.utc)-stamp(obs["at"])).total_seconds()
                matches = comparable(rows)==comparable(obs["rows"]) and 0 <= age < 150
            else:
                matches = obs is not None and rows == obs["rows"]
            if not matches:
                print(feed, "changed or missing; retry after the next observation")
                return 1
            print(feed, len(rows), "rows match source at", obs["at"])
        return 0
    if args.once:
        return 0 if sync(keys,lab_home,{},once=True) else 1
    previous = {}
    while True:
        try:
            sync(keys,lab_home,previous)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print("Poll failed",type(exc).__name__,flush=True)
        time.sleep(20)


if __name__ == "__main__":
    try:
        sys.exit(run())
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,subprocess.SubprocessError) as exc:
        sys.exit("lab-site: "+(str(exc) if type(exc) is ValueError else type(exc).__name__))
