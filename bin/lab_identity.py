"""Shared lab identity for Claude sessions, bound Codex threads and CLI callers."""

import json
import os
from pathlib import Path
import re
import uuid


LAB = Path(os.environ.get("LAB_HOME") or Path.home() / "lab")
CLAUDE_JOBS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "jobs"
CODEX_ROSTER = LAB / ".codex-roster.json"


def pkey(name):
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:50]


def thread_id(value):
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError):
        return ""


def codex_bindings():
    try:
        return json.loads(CODEX_ROSTER.read_text())
    except FileNotFoundError:
        return {}


def _state(path):
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def claude_jobs():
    for path in CLAUDE_JOBS.glob("*/state.json"):
        state = _state(path)
        if pkey(state.get("name")):
            yield path.parent.name, state


def claude_name():
    job = os.environ.get("CLAUDE_JOB_DIR")
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    paths = []
    if job:
        paths.extend((Path(job) / "state.json", Path(job).parent / "state.json"))
    if session:
        paths.append(CLAUDE_JOBS / session.partition("-")[0] / "state.json")
    for path in paths:
        name = _state(path).get("name")
        if name:
            return name
    if job:
        # The lab records Claude renames here. Preserve identity if the job state is absent.
        ids = {Path(job).name, Path(job).parent.name}
        try:
            with (LAB / ".roster.tsv").open() as roster:
                for line in roster:
                    fields = line.rstrip("\n").split("\t")
                    if len(fields) >= 2 and fields[0] in ids:
                        return fields[1]
        except FileNotFoundError:
            pass
    return ""


def session_name():
    name = claude_name()
    if name:
        return name
    thread = thread_id(os.environ.get("CODEX_THREAD_ID"))
    if thread:
        return next((key for key, bound in codex_bindings().items() if bound == thread), "")
    return ""


def resolve_self():
    return pkey(session_name() or os.environ.get("LAB_FROM"))
