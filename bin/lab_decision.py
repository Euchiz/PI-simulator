"""Durable, manually dismissed PI reminders on the local dashboard."""
import argparse
from contextlib import closing
import json
import sqlite3
from lab_identity import LAB, resolve_self
from lab_store import identifier, now, read_db, write_db, text


def initialize(home):
    with write_db(home,"decision-requests",True) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='requests'").fetchone():
            raise ValueError("This is a hosted decision queue. Use a fresh lab.")
        db.execute("""CREATE TABLE IF NOT EXISTS reminders (
            id TEXT PRIMARY KEY, agent TEXT NOT NULL, question TEXT NOT NULL,
            requested_at TEXT NOT NULL, cleared_at TEXT)""")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS pending ON reminders(agent,question) WHERE cleared_at IS NULL")


def enqueue(home, agent, question):
    if not agent:
        raise ValueError("Run from a registered agent.")
    question = text(" ".join(question.split()), "question", True, 240)
    with write_db(home,"decision-requests") as db:
        prior = db.execute("SELECT id FROM reminders WHERE agent=? AND question=? AND cleared_at IS NULL",
                           (agent, question)).fetchone()
        if prior:
            return prior[0]
        key = identifier()
        db.execute("INSERT INTO reminders VALUES (?,?,?,?,NULL)",(key,agent,question,now()))
        return key


def pending(home):
    with closing(read_db(home,"decision-requests")) as db:
        return [dict(r) for r in db.execute("SELECT * FROM reminders WHERE cleared_at IS NULL ORDER BY requested_at,rowid")]


def clear(home, key):
    with write_db(home,"decision-requests") as db:
        if not db.execute("UPDATE reminders SET cleared_at=? WHERE id=? AND cleared_at IS NULL",(now(),key)).rowcount:
            raise ValueError("Reminder missing or already cleared.")


def build_parser():
    p = argparse.ArgumentParser(prog="lab decision",description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("question", nargs="?", help="One short question, up to 240 characters")
    group.add_argument("--list", action="store_true")
    group.add_argument("--clear", metavar="ID")
    p.add_argument("--json",action="store_true")
    return p


def main():
    p = build_parser()
    args = p.parse_args()
    try:
        if args.list:
            records = pending(LAB)
            if args.json:
                print(json.dumps(records))
            else:
                for r in records:
                    print(r["id"],r["agent"],r["requested_at"],r["question"])
                if not records:
                    print("No pending decisions.")
            return
        if args.clear:
            clear(LAB,args.clear)
            key, status = args.clear, "cleared"
        else:
            key, status = enqueue(LAB, resolve_self(), args.question), "saved"
        print(json.dumps(dict(id=key,status=status)) if args.json else f"Decision {status} locally · {key}")
    except (ValueError, OSError, sqlite3.Error) as exc:
        p.exit(1,str(exc)+"\n")
