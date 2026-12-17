"""Shared lab identity for Claude sessions, bound Codex threads and CLI callers."""

import fcntl
import json
import tempfile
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


def experimental_host():
    # A release, including a managed copy installed from Git, has no host backend.
    root = Path(__file__).resolve().parents[1]
    return (os.getenv("LAB_EXPERIMENTAL_HOST") == "1" and (root / ".git").exists()
            and (root / "bin/lab-node").is_file() and (root / "bin/lab-migrate").is_file())


def registered_only():
    # A portable installation stays opt-in even when invoked outside the shell dispatcher.
    return os.environ.get("LAB_ROSTER_MODE") == "registered" or (LAB / ".pi-install.json").exists()


def enrolled():
    try:
        rows = (LAB / ".roster.tsv").read_text().splitlines()
    except FileNotFoundError:
        return {}
    return {f[0]: f[1] for row in rows if len(f := row.split("\t")) >= 2}


def enroll(job, name, previous=None):
    """Bind one Claude job, or move an existing binding during a confirmed handoff."""
    if not job or Path(job).name != job or job in (".", "..") or not name:
        raise ValueError("Run lab register from the named Claude job.")
    if previous is None and pkey(_state(CLAUDE_JOBS / job / "state.json").get("name")) != name:
        raise ValueError("Use this Claude job's current name. Rename it in Claude first if necessary.")
    with (LAB / ".codex-roster.lock").open("a") as common, (LAB / ".roster.lock").open("a") as lock:
        fcntl.flock(common, fcntl.LOCK_EX)
        fcntl.flock(lock, fcntl.LOCK_EX)
        jobs = enrolled()
        if previous and jobs.pop(previous, None) != name:
            raise ValueError("Previous job no longer owns this mailbox.")
        if name in codex_bindings() or any(j != job and k == name for j, k in jobs.items()):
            raise ValueError("Lab name is already registered to another session.")
        if job in jobs and jobs[job] != name:
            raise ValueError("Use lab read to reconcile a renamed job.")
        jobs[job] = name
        with tempfile.NamedTemporaryFile(mode="w", dir=LAB, delete=False) as out:
            for jid, key in jobs.items():
                print(jid, key, sep="\t", file=out)
        os.replace(out.name, LAB / ".roster.tsv")


def claude_jobs():
    if registered_only():
        paths = (CLAUDE_JOBS / key / "state.json" for key in enrolled() if Path(key).name == key)
    else:
        paths = CLAUDE_JOBS.glob("*/state.json")
    for path in paths:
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
    allowed = enrolled() if registered_only() else None
    for path in paths:
        if allowed is not None and path.parent.name not in allowed:
            continue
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
