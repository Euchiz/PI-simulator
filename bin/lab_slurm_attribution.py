"""Resolve submitting agents locally. Only the agent label leaves the cluster."""
import datetime
import json
import os
import re
import shlex
import sqlite3
import time
from contextlib import closing
from pathlib import Path

TAG = re.compile(r"lab-agent:([a-z0-9][a-z0-9-]{0,49})")
RECEIPT = re.compile(r"(?:Submitted batch job )?([0-9]+)(?:;[\w.-]+)?")
_cache = {}


def direct_sbatch(command):
    try:
        args = shlex.split(command)
        if len(args) == 3 and Path(args[0]).name in {"bash", "sh"} and args[1] in {"-c", "-lc"}:
            command = args[2]
        # Exclude shell chains, redirections, and substitutions. A later command's
        # numeric output is not proof that sbatch returned that job ID.
        if re.search(r"[;&|<>\n`]|\$\(", command):
            return False
        args = shlex.split(command)
        return bool(args) and Path(args[0]).name == "sbatch"
    except ValueError:
        return False


def agents_for(submissions):
    now = time.monotonic()
    for old in _cache.keys() - submissions:
        del _cache[old]
    missing = {k for k in submissions if k not in _cache or now >= _cache[k][1]}
    if missing and os.environ.get("LAB_CODEX_ATTRIBUTION_HISTORY") == "1":
        matches = {k: set() for k in missing}
        try:
            lab = Path(os.environ.get("LAB_HOME") or Path.home() / "lab")
            bindings = json.loads((lab / ".codex-roster.json").read_text())
            home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
            with closing(sqlite3.connect((home / "thread_history_1.sqlite").as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
                for job, stamp in missing:
                    # Collector requests scheduler timestamps in UTC.
                    ts = datetime.datetime.fromisoformat(stamp).replace(tzinfo=datetime.timezone.utc).timestamp()
                    for agent, thread in bindings.items():
                        for cmd, output in db.execute("""
                            SELECT json_extract(item_json,'$.command'), json_extract(item_json,'$.aggregatedOutput')
                            FROM thread_items WHERE thread_id=? AND item_type='commandExecution'
                              AND completed_at_ms BETWEEN ? AND ? AND started_at_ms <= ?
                              AND json_extract(item_json,'$.exitCode')=0
                            """, (thread, (ts-2)*1000, (ts+120)*1000, (ts+2)*1000)):
                            receipt = RECEIPT.fullmatch((output or "").strip())
                            if receipt and receipt[1] == job and direct_sbatch(cmd or ""):
                                matches[job, stamp].add(agent)
        except (OSError, ValueError, sqlite3.Error):
            pass
        for key, names in matches.items():
            label = next(iter(names)) if len(names) == 1 else ""
            _cache[key] = (label, float("inf") if label else now + 300)
    return {key: _cache[key][0] for key in submissions if key in _cache}
