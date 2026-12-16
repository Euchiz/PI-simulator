"""Read-only projections for the lab portal. No network or write operations."""
import datetime as dt
import json
import os
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

DATA_FIELDS = "id study_name accession subset location tags samples status_line verified usage updated_by".split()
PAPER_FIELDS = "id title aliases authors year kind doi status summary tags".split()
MAP_FIELDS = "id kind parent title status detail setting author card review source".split()


def rows(home, database, sql):
    uri = (home / database).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        return [{key: "" if value is None else str(value) for key, value in dict(r).items()}
                for r in db.execute(sql)]


def card(path, roots):
    if not path:
        return ""
    try:
        p = Path(path).resolve(strict=True)
        if p.suffix.lower() != ".md" or not p.is_file() or not any(root in p.parents for root in roots):
            return "Card unavailable"
        with p.open("rb") as fh:
            data = fh.read(96001)
        text = data[:96000].decode("utf-8", errors="replace")
        return text + ("\n[Excerpt ends here]" if len(data)>96000 else "")
    except (OSError, RuntimeError):
        return "Card unavailable"


def evidence_card(path, roots):
    text = card(path, roots)
    if not text or text == "Card unavailable":
        return text
    # Keep the evidence a viewer needs. Executable reproduction steps stay at the source.
    sections = re.split(r"(?m)(?=^## )", text)
    display = [s for s in sections if re.match(r"## (Question|Setup|Outcome|Limitations|Lessons|Answer)\b",s,re.I)]
    return re.sub(r"<!--.*?-->", "", "\n".join(display), flags=re.S).strip() or "See the linked claim for the recorded result."


def setting(home, key, default):
    if os.getenv(key):
        return os.environ[key]
    try:
        for line in (home/"lab.env").read_text().splitlines():
            if line.startswith(key+"="):
                return line.split("=",1)[1].strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return default


def datasets(home):
    return rows(home,"datasets.db","SELECT "+",".join(DATA_FIELDS)+" FROM datasets ORDER BY id")


def bookshelf(home):
    root = Path(setting(home, "LAB_LIT_DIR", str(home/"literature"))).resolve()
    papers = rows(home,"literature.db","SELECT "+",".join(PAPER_FIELDS)+",card,verified FROM papers ORDER BY title,id")
    for paper in papers:
        ref = paper["card"]
        verified = paper.pop("verified") == "1"
        body = card(root/ref, [root]) if ref else ""
        if body and "<!-- fill" in body:
            body = "Card awaiting notes."
        elif body and body != "Card unavailable":
            body = ("Checked card\n\n" if verified else "Draft card\n\n")+body
        paper["card"] = body
    return papers


def knowledge(home, *, include_claims=True):
    roots = [Path(s).resolve() for s in setting(home,"LAB_PORTAL_CARD_ROOTS",str(home)).split(os.pathsep) if s]
    # A single read transaction keeps aims, attached claims and pending proposals consistent.
    with closing(sqlite3.connect((home/"knowledge.db").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        pending = {}
        for r in db.execute("SELECT aim_id,op,rationale FROM aim_pending WHERE status='pending' ORDER BY pid"):
            pending.setdefault(r["aim_id"],[]).append(" · ".join(filter(None,(r["op"],r["rationale"]))))
        out = []
        def add(**fields):
            out.append({k:str(fields.get(k) or "") for k in MAP_FIELDS})
        for a in db.execute("SELECT id,title,verdict,note,verdict_why,updated_by FROM aim ORDER BY id"):
            add(kind="aim",id=a["id"],parent=a["id"].rpartition(".")[0],title=a["title"],status=a["verdict"],detail=a["note"],setting=a["verdict_why"],author=a["updated_by"],review="\n".join(pending.get(a["id"],[])))
        if not include_claims:
            return out
        cards = {}
        for c in db.execute("SELECT id,aim,statement,status,detail,evidence,setting,author,card,source,status_reason FROM claim ORDER BY id"):
            ref = c["card"]
            if ref and ref not in cards:
                cards[ref] = evidence_card(ref,roots)
            add(kind="claim",id=c["id"],parent=c["aim"],title=c["statement"],status=c["status"],detail="\n".join(filter(None,(c["detail"],c["evidence"],c["status_reason"]))),setting=c["setting"],author=c["author"],card=cards.get(ref,""),source=c["source"])
    return out


def agents(home):
    roster = Path(__file__).with_name("lab-roster")
    run = subprocess.run([sys.executable,str(roster),"portal-json"],env=dict(os.environ,LAB_HOME=str(home),LAB_ROSTER_MODE='registered'),capture_output=True,text=True,timeout=25,check=True)
    return json.loads(run.stdout)


READERS = {"agents":agents,"knowledge":knowledge,"data":datasets,"bookshelf":bookshelf}


def calendar(home):
    return rows(home, "calendar.db", "SELECT id,title,on_date,at_time,tz,owner,kind,status FROM cal ORDER BY on_date,at_time,id")


def tasks(home):
    return rows(home, "tasks.db", "SELECT * FROM tasks ORDER BY status NOT IN ('open','taken'), id DESC")
