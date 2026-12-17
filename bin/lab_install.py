"""Local PI-simulator bootstrap, hook setup and read-only diagnostics."""
import argparse
import contextlib
import fcntl
import hashlib
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "bin/lab"
SKILLS = ("lab-install", "lab-setup", "lab-use")


@dataclass(frozen=True)
class Runtime:
    skills: Optional[str] = None
    hooks: Optional[str] = None


# A reserved runtime gets an explicit skill destination only. Never infer another
# runtime's hooks, identity or mailbox from a missing adapter.
RUNTIMES = {
    "codex": Runtime(".agents/skills", ".codex/hooks.json"),
    "claude": Runtime(".claude/skills", ".claude/settings.json"),
    "antigravity": Runtime(),
}
PARTICIPANTS = ("codex", "claude")

REGISTRIES = {"knowledge": "aim", "calendar": "cal", "literature": "papers",
              "datasets": "datasets", "tools": "tools", "tasks": "tasks",
              "supply": "stock", "decision-requests": "reminders"}
MARKER = ".pi-install.json"


def runtimes(choice):
    return PARTICIPANTS if choice == "both" else (choice,)


def skill_links(choice, directory=None, source_root=ROOT):
    for runtime in runtimes(choice):
        default = RUNTIMES[runtime].skills
        if directory is None and not default:
            raise ValueError(f"{runtime} needs an explicit --skills-dir")
        root = directory if directory is not None else Path.home() / default
        for name in SKILLS:
            yield root / name, source_root / "skills" / name


def launcher(home, code=ROOT):
    return ("#!/usr/bin/env bash\n# PI-simulator personal launcher\n"
            "set -eu\n"
            f"default_home={shlex.quote(str(home))}\n"
            'if [[ -n "${LAB_HOME:-}" && "$LAB_HOME" != "$default_home" && ! "$LAB_HOME" -ef "$default_home" ]]; then\n'
            '  echo "lab: LAB_HOME conflicts with this installation ($default_home)." >&2; exit 1\n'
            'fi\nexport LAB_HOME="$default_home"\n'
            f'exec {shlex.quote(str(code / "bin/lab"))} "$@"\n')


def dependencies():
    try:
        import curses
    except ImportError:
        raise ValueError("Select a Python build with curses for the terminal portal.")
    if sys.version_info < (3, 9):
        raise ValueError("Use Python 3.9 or newer.")
    for program in ("bash", "flock"):
        if not shutil.which(program):
            raise ValueError(f"Missing {program}.")
    with contextlib.closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE t USING fts5(x)")


def load_meta(home):
    record = home / MARKER
    if record.is_file():
        return json.loads(record.read_text())
    return None


def check_skills(runtime, directory=None, source_root=ROOT):
    links = list(skill_links(runtime, directory, source_root))
    for link, source in links:
        require_directory(link.parent)
        if not (ROOT/"skills"/link.name/"SKILL.md").is_file():
            raise ValueError(f"Missing skill: {source}")
        if (link.exists() or link.is_symlink()) and (not link.is_symlink() or link.resolve() != source):
            raise ValueError(f"Preserving existing skill at {link}. Resolve the conflict first.")
    return links


def link_skills(links):
    for link, source in links:
        if link.is_symlink() and link.resolve() != source:
            raise ValueError(f"Skill link changed during setup. Preserving {link}.")
        if not link.is_symlink():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(source, target_is_directory=True)


def install_extension(a):
    if a.home or a.bin_dir or a.destination or a.profile:
        raise ValueError("This runtime supports a skills-only installation. Omit lab and profile options.")
    print(f"{a.runtime}: skills only. Native registration, hooks and wake-ups are reserved.")
    if a.skills_dir is None:
        print("Supply --skills-dir PATH to link the shared skills in a confirmed discovery directory.")
        return 0 if a.check else 2
    directory = a.skills_dir.expanduser()
    if not directory.is_absolute():
        raise ValueError("Supply an absolute skill discovery path.")
    directory = directory.resolve()
    if directory == ROOT or ROOT in directory.parents:
        raise ValueError("Keep installed skills outside the source checkout.")
    managed = install_root()
    source = managed if (managed / RELEASE).is_file() else ROOT
    if directory == source or source in directory.parents:
        raise ValueError("Keep installed skills outside the managed code.")
    links = check_skills(a.runtime, directory, source)
    if any(not (target/"SKILL.md").is_file() for _, target in links):
        raise ValueError("Missing shared skills. Repair the lab installation first.")
    for link, _ in links:
        print(link)
    if a.check:
        print("Preflight only. No files changed.")
        return
    os.umask(0o077)
    link_skills(links)


SLURM = ("squeue",)
RELEASE = ".pi-release.json"
MANIFEST = "scripts/release-files.txt"


def install_root():
    return Path.home().resolve() / ".local/share/pi-simulator"


def require_directory(path):
    """Check ancestors too. A file in place of a parent must fail before setup."""
    parent = path
    while not parent.exists() and not parent.is_symlink():
        parent = parent.parent
    if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
        raise ValueError(f"Expected a writable directory at {parent}. No files replaced.")


def on_path(name, expected):
    found = shutil.which(name)
    return bool(found and Path(found).resolve() == expected.resolve())


def release_files(root=ROOT):
    manifest = root / MANIFEST
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("Missing release manifest. Extract a complete PI-simulator archive.")
    names = manifest.read_text().splitlines()
    required = {MANIFEST, "bin/lab", "bin/lab_install.py", "install.sh",
                "profiles/base.env", "profiles/generic.env", "profiles/slurm.env"}
    if not (root/"bin/lab").stat().st_mode & 0o111:
        raise ValueError("The launcher lost executable permissions. Extract the original archive with tar.")
    if not required.issubset(names) or len(set(names)) != len(names):
        raise ValueError("Incomplete or duplicate entries in the release manifest.")
    for name in names:
        path = Path(name)
        if (not name or path.is_absolute() or ".." in path.parts or path.as_posix() != name
                or name in (RELEASE, MARKER) or any(c in name for c in "\r\n")):
            raise ValueError("Invalid path in release manifest.")
    return names


def fingerprint(root, names):
    digest = hashlib.sha256()
    for name in names:
        path = root / name
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Missing or symlinked release file {path}. Extract a clean release.")
        digest.update(name.encode() + b"\0")
        digest.update(bytes([bool(path.stat().st_mode & 0o111)]))
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def choose_profile(requested):
    # A profile selects a queue reader. Neither profile allocates a host.
    profile = requested or ("slurm" if shutil.which("squeue") else "generic")
    if profile == "slurm" and not shutil.which("squeue"):
        raise ValueError("Missing squeue. Load Slurm or select --profile generic.")
    return profile


def choose_runtime(requested):
    available = [name for name in PARTICIPANTS if shutil.which(name)]
    if not requested:
        active = {"codex": os.getenv("CODEX_THREAD_ID"),
                  "claude": os.getenv("CLAUDE_JOB_DIR") or os.getenv("CLAUDE_CODE_SESSION_ID")}
        for name, session in active.items():
            if session and name not in available:
                raise ValueError(f"Detected a {name} session but {name} is missing on PATH. Load it before setup.")
    if not available:
        raise ValueError("No supported agent CLI on PATH. Make codex or claude available and retry.")
    runtime = requested or ("both" if len(available) == 2 else available[0])
    for name in runtimes(runtime):
        if name not in available:
            raise ValueError(f"Missing {name} on PATH. Load that CLI or select an available --runtime.")
    return runtime


@dataclass
class Plan:
    home: Path
    entry: Path
    code: Path
    metadata: dict
    files: list
    links: list
    existing: bool

    @property
    def runtime(self):
        return self.metadata["runtime"]


def plan_install(a):
    home = a.home.expanduser().resolve()
    if (home/"portal.json").exists() or (home/"supply-outbox.db").exists():
        raise ValueError("Existing Site pairing or outbox. Keep that lab intact and use a fresh home.")
    if os.environ.get("LAB_HOME") and Path(os.environ["LAB_HOME"]).resolve() != home:
        raise ValueError("Conflicting LAB_HOME. Check the intended lab location first.")
    if home.exists() and (not home.is_dir() or home.stat().st_uid != os.getuid()
                          or home.stat().st_mode & 0o077):
        raise ValueError(f"Choose a private lab directory owned by you (mode 700): {home}")
    if (home/MARKER).is_symlink() or (home/"lab.env").is_symlink():
        raise ValueError("Refusing symlinked installation metadata or lab.env.")
    previous = load_meta(home)
    if home.exists() and previous is None and any(home.iterdir()):
        raise ValueError("Lab directory already contains data. Choose a fresh --home. No automatic migration.")
    if previous is not None and (not previous or not (home/"lab.env").is_file()):
        raise ValueError("Existing installation is incomplete. Restore its metadata and lab.env first.")

    if previous is not None:
        if subprocess.run(["bash", "-n", home/"lab.env"], capture_output=True).returncode:
            raise ValueError(f"Fix shell syntax in {home/'lab.env'} before retrying.")
        for registry in REGISTRIES:
            db = home / (registry + ".db")
            if not db.is_file():
                raise ValueError(f"Missing existing registry {db}. Restore it from backup before retrying.")

    # Preserve earlier checkout-based installations only from their original directory.
    legacy = previous is not None and "release" not in previous
    code = ROOT if legacy else install_root()
    if legacy and (a.auto or previous.get("source") != str(ROOT)):
        raise ValueError("Existing checkout-based installation. Use its original lab install or plan a migration.")
    if code.resolve() != code or (code.exists() and not legacy and
            (not code.is_dir() or code.stat().st_uid != os.getuid() or code.stat().st_mode & 0o077)):
        raise ValueError(f"Preserving unrecognized or shared code directory {code}.")

    files = [] if legacy else release_files()
    saved = previous or {}
    if not legacy and code.exists():
        record = code / RELEASE
        if not record.is_file() or record.is_symlink():
            raise ValueError(f"Preserving existing directory {code}. Missing installer record.")
        installed = json.loads(record.read_text())
        if installed.get("home") != str(home):
            raise ValueError(f"Existing installation belongs to another lab directory. Check {record}.")
        # A previous run can be interrupted after the code is committed, before the data is ready.
        saved = installed["installation"]
        if (code/".pi-ready").is_symlink():
            raise ValueError("Refusing a symlinked completion record.")
        if previous is None and (code/".pi-ready").exists():
            raise ValueError(f"Missing existing lab data at {home}. Restore it before retrying.")

    dest = a.bin_dir or a.destination
    entry = (dest.expanduser().resolve() / "lab" if dest else
             Path(saved["entry"]) if saved else Path.home().resolve() / ".local/bin/lab")
    if entry.name != "lab" or not entry.is_absolute():
        raise ValueError("Invalid launcher in the installation record.")
    entry = entry.parent.resolve() / entry.name
    for path in (home, entry, ROOT, code):
        if any(c in str(path) for c in "\r\n"):
            raise ValueError("Paths must fit on a single line.")
    for source in (ROOT, code):
        if source == home or source in home.parents or home in source.parents:
            raise ValueError("Keep the lab data directory separate from the code.")
        if source in entry.parents or source == entry or entry in source.parents:
            raise ValueError("Keep the launcher outside the release.")
    if entry == home or entry in home.parents or home in entry.parents:
        raise ValueError("Keep the launcher and lab data directory separate.")
    for directory in (entry.parent, home, code.parent):
        require_directory(directory)
    if not previous:
        require_directory(home.parent)
    if entry.is_symlink() or (entry.exists() and
            (not entry.is_file() or entry.read_text() != launcher(home, code))):
        raise ValueError(f"Preserving existing command at {entry}. Check --bin-dir.")
    if shutil.which("lab") and not on_path("lab", entry):
        raise ValueError(f"Another lab is on PATH at {shutil.which('lab')}. Resolve this conflict before installing {entry}.")

    dependencies()
    profile = choose_profile(a.profile or saved.get("profile"))
    runtime = choose_runtime(a.runtime or saved.get("runtime"))
    links = check_skills(runtime, source_root=code)
    for link, _ in links:
        resolved = link.parent.resolve() / link.name
        if any(parent in resolved.parents or resolved == parent or resolved in parent.parents
               for parent in (ROOT, code, entry, home)):
            raise ValueError(f"Overlapping skill or installation path {link}.")
    metadata = dict(entry=str(entry), profile=profile, runtime=runtime, source=str(code))
    if not legacy:
        metadata["release"] = fingerprint(ROOT, files)
        if code.exists() and not a.upgrade and fingerprint(code, files) != metadata["release"]:
            raise ValueError(f"Different or modified release at {code}. Preserving it. Use ./install.sh --upgrade from a verified newer release.")
    if a.upgrade:
        if not previous or legacy or saved != previous or dict(previous, release=metadata["release"]) != metadata:
            raise ValueError("An upgrade must retain the managed installation paths, profile and runtimes.")
    elif (saved and saved != metadata) or (previous is not None and previous != metadata):
        raise ValueError("Existing installation differs. Retry with the original release, paths, profile and runtime.")
    return Plan(home, entry, code, metadata, files, links, previous is not None)


@contextlib.contextmanager
def stage_code(plan):
    with tempfile.TemporaryDirectory(dir=plan.code.parent, prefix=".pi-code-") as tmp:
        staged = Path(tmp) / "code"
        staged.mkdir()
        for name in plan.files:
            src, dst = ROOT / name, staged / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            dst.chmod(0o700 if src.stat().st_mode & 0o111 else 0o600)
        if fingerprint(staged, plan.files) != plan.metadata["release"]:
            raise ValueError("Release changed during installation. Extract a clean archive.")
        (staged/RELEASE).write_text(json.dumps(dict(home=str(plan.home), installation=plan.metadata)))
        yield staged


def publish_code(plan):
    if plan.code.exists():
        return
    with stage_code(plan) as staged:
        if plan.code.exists() or plan.code.is_symlink():
            raise ValueError("Installation directory changed during setup. Retry.")
        staged.rename(plan.code)


def initialize_data(plan):
    if plan.existing:
        return  # Never recreate missing databases or reset settings on repair.
    home = plan.home
    home.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=home.parent, prefix=".pi-init-") as tmp:
        staged = Path(tmp)/"lab"
        staged.mkdir()
        (staged/MARKER).write_text(json.dumps(plan.metadata, indent=2))
        config = "".join((plan.code/"profiles"/(key+".env")).read_text()
                         for key in ("base", plan.metadata["profile"]))
        (staged/"lab.env").write_text(config + f"LAB_RUNTIME={plan.runtime}\n")
        subprocess.run([plan.code/"bin/lab", "init", staged], check=True, stdout=subprocess.DEVNULL,
                       env=dict(os.environ, LAB_HOME=str(staged), PYTHONDONTWRITEBYTECODE="1"))
        if home.is_symlink() or (home.exists() and any(home.iterdir())):
            raise ValueError("Lab directory changed during setup. Preserving it.")
        staged.rename(home)


def publish_launcher(plan):
    entry = plan.entry
    body = launcher(plan.home, plan.code)
    if entry.exists():
        if entry.is_symlink() or not entry.is_file() or entry.read_text() != body:
            raise ValueError("Launcher changed during installation. Preserving it.")
        entry.chmod(0o700)
        return
    entry.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=entry.parent) as f:
        f.write(body)
        f.flush()
        os.fchmod(f.fileno(), 0o700)
        os.link(f.name, entry)  # Exclusive, never replace another command.


def verify_identity(plan):
    """Exercise real name resolution against isolated fixtures, never the user's roster."""
    with tempfile.TemporaryDirectory(prefix="pi-identity-") as tmp:
        base = Path(tmp)
        env = dict(HOME=tmp, LAB_HOME=tmp, LAB_ROSTER_MODE="registered", PATH=os.environ["PATH"],
                   PYTHONDONTWRITEBYTECODE="1", LANG="C.UTF-8")
        for runtime in runtimes(plan.runtime):
            if runtime == "codex":
                thread = str(uuid.uuid4())
                (base/".codex-roster.json").write_text(json.dumps({"sample": thread}))
                identity = dict(CODEX_THREAD_ID=thread)
            else:
                job = base/".claude/jobs/example"
                job.mkdir(parents=True)
                (job/"state.json").write_text('{"name":"sample"}')
                (base/".roster.tsv").write_text("example\tsample\n")
                identity = dict(CLAUDE_JOB_DIR=str(job))
            result = subprocess.check_output([plan.code/"bin/lab", "name"], env={**env, **identity}, text=True)
            if result.strip() != "sample":
                raise ValueError(f"Failed local identity check for {runtime}.")


@contextlib.contextmanager
def installation_lock(code):
    lock = code.parent / ".pi-install.lock"
    with os.fdopen(os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "r+") as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another lab installation is running. Wait for it to finish and retry.")
        yield


def verify_install(plan):
    # An installer cannot change its parent's PATH. Verify the exact launcher and say
    # when the interactive shell still needs activation.
    active = on_path("lab", plan.entry)
    path = os.environ["PATH"] if active else f"{plan.entry.parent}:{os.environ['PATH']}"
    env = dict(os.environ, LAB_HOME=str(plan.home), PATH=path, PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([plan.entry, "doctor"], env=env, check=True)
    subprocess.run([plan.entry, "portal", "status"], env=env, check=True)
    subprocess.run([plan.entry, "who"], env=env, check=True, stdout=subprocess.DEVNULL)
    return active


def install(a):
    plan = plan_install(a)
    print(f"Local mode | Profile {plan.metadata['profile']} | runtime {plan.runtime} | home {plan.home}")
    print(f"Code {plan.code}\nCommand {plan.entry}", flush=True)
    if a.check:
        tools = list(runtimes(plan.runtime))
        if plan.metadata["profile"] == "slurm":
            tools.extend(SLURM)
        for name in tools:
            print(name, shutil.which(name) or "optional, unavailable")
        print("Preflight only. No files changed.")
        return
    os.umask(0o077)
    # Serialize concurrent installs by different agents, including across shared-home nodes.
    plan.code.parent.mkdir(parents=True, exist_ok=True)
    with installation_lock(plan.code):
        if plan != plan_install(a):
            raise ValueError("Installation paths changed. Retry after the other installer finishes.")
        publish_code(plan)
        verify_identity(plan)
        initialize_data(plan)
        link_skills(plan.links)
        publish_launcher(plan)
        active = verify_install(plan)
        if plan.files and not (plan.code/".pi-ready").exists():
            (plan.code/".pi-ready").touch(exist_ok=False)
    print("Verified local CLI, eight registries, skills, roster and isolated identity resolution.")
    if active:
        print("READY | lab resolves to the installed launcher.")
    else:
        print("INSTALLED | PATH setup required in this shell. Use the absolute command above or run")
        print(f'export PATH={shlex.quote(str(plan.entry.parent))}:"$PATH"\nlab doctor')
    print("No agents enrolled by setup. Live delivery, host allocation and web deployment were not started.")


def doctor(home, as_json):
    checks = []
    def check(key, ok, detail, optional=False):
        status = "ok" if ok else "optional" if optional else "error"
        checks.append(dict(check=key, status=status, detail=str(detail)))
    dependencies()
    check("dependencies", True, "Python, SQLite FTS5, Bash, flock")
    check("mode", True, "local · managed Slurm hosting disabled")
    info = load_meta(home)
    check("home", home.is_dir() and home.stat().st_uid == os.getuid()
          and home.stat().st_mode & 0o077 == 0, home)
    check("lab.env", (home/"lab.env").is_file() and
          subprocess.run(["bash", "-n", home/"lab.env"], capture_output=True).returncode == 0,
          "configuration syntax")
    check("installation", bool(info) and info.get("source") == str(ROOT), "installer record and code directory")
    if info:
        check("configuration", info["runtime"] == os.getenv("LAB_RUNTIME") and
              info["profile"] == os.getenv("LAB_PROFILE") and os.getenv("LAB_ROSTER_MODE") == "registered",
              f'{info["profile"]} / {info["runtime"]} / registered roster')
        entry = Path(info["entry"])
        check("launcher", entry.is_file() and os.access(entry, os.X_OK)
              and entry.read_text() == launcher(home), entry)
        check("PATH", on_path("lab", entry), f"{shutil.which('lab') or 'missing'}, expected {entry}")
        for link, target in skill_links(info["runtime"]):
            check(str(link), link.resolve() == target and (link/"SKILL.md").is_file(), target)
        for runtime in runtimes(info["runtime"]):
            check(runtime, bool(shutil.which(runtime)), shutil.which(runtime) or "CLI absent here")
    for name, table in REGISTRIES.items():
        path = home / (name+".db")
        try:
            with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
                db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
            check(name, True, "readable")
        except sqlite3.Error as error:
            check(name, False, error)
    roster = subprocess.run([CLI, "roster", "portal-json"], capture_output=True, text=True)
    check("roster", roster.returncode == 0,
          f"{len(json.loads(roster.stdout))} agents" if not roster.returncode else "check roster files")
    if os.environ.get("LAB_PROFILE") == "slurm":
        for tool in SLURM:
            check(tool, bool(shutil.which(tool)), shutil.which(tool) or "missing on this node")
    ui = ("bin/lab_portal.py", "bin/lab_browser.py", "bin/lab_desktop.py", "bin/lab_web_api.py",
          "web/index.html", "web/local.js", "web/local.css", "web/login.html", "web/tasks.js",
          "web/aim-map.js", "web/apps.js", "web/inventory.js", "web/portal.js", "web/portal.css", "web/visuals.js")
    check("portal", all((ROOT/name).is_file() for name in ui) and not (home/"portal.json").exists(),
          "terminal and local browser files, local storage")
    ok = all(c["status"] != "error" for c in checks)
    if as_json:
        print(json.dumps(dict(ok=ok, checks=checks)))
    else:
        for c in checks:
            print(f'[{c["status"]}] {c["check"]}  {c["detail"]}')
    return int(not ok)


def configure(home, runtime, project, remove=False):
    """Add only a briefing. Leave existing project settings, hooks and mail intact."""
    project = project.expanduser().resolve(strict=True)
    if not project.is_dir():
        raise ValueError("Choose a project directory.")
    info = load_meta(home)
    if info and runtime not in runtimes(info["runtime"]):
        raise ValueError("Runtime is not enabled for this installation.")
    command = " ".join(("env", "LAB_HOME="+shlex.quote(str(home)), shlex.quote(str(CLI)), "startup"))
    # A project may outlive a personal installation. Leave a dormant briefing on removal.
    guarded = f"test ! -x {shlex.quote(str(CLI))} || {command}"
    target = project / RUNTIMES[runtime].hooks
    if target.is_symlink() or target.parent.is_symlink():
        raise ValueError("Refusing to replace a symlinked project configuration.")
    original = target.read_bytes() if target.exists() else None
    data = json.loads(original) if original is not None else {}
    startup = data.setdefault("hooks", {}).setdefault("SessionStart", [])
    if remove:
        owned = [{"hooks":[{"type":"command", "command":value, "timeout":15}]}
                 for value in (command, guarded)]
        retained = [entry for entry in startup if entry not in owned]
        if len(retained) == len(startup):
            print(f"No matching PI-simulator briefing in {target}.")
            return
        startup[:] = retained
    for entry in (() if remove else startup):
        for hook in entry.get("hooks", []):
            old = hook.get("command", "")
            if old in (command, guarded):
                print(f"Already configured: {target}")
                return
            if "lab startup" in old or "lab read" in old:
                raise ValueError(f"Existing lab hook at {target}. Review it before changing this project.")
    if not remove:
        startup.append({"hooks":[{"type":"command", "command":guarded, "timeout":15}]})
    target.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, mode="w", delete=False) as f:
        tmp = Path(f.name)
        json.dump(data, f, indent=2)
        f.write("\n")
    try:
        if original is None:
            os.link(tmp, target)
        else:
            if target.read_bytes() != original:
                raise ValueError("Settings changed during setup. Retry.")
            tmp.chmod(target.stat().st_mode & 0o777)
            os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"Removed SessionStart briefing from {target}." if remove else
          f"Installed SessionStart briefing in {target}. Review runtime trust prompts.")


def build_parser():
    p = argparse.ArgumentParser(prog="lab")
    actions = p.add_subparsers(dest="cmd", required=True)
    i = actions.add_parser("install", help="install a private lab in this account")
    i.add_argument("--auto", action="store_true", help="detect runtimes and optional squeue, install a permanent local copy")
    lifecycle = i.add_mutually_exclusive_group()
    lifecycle.add_argument("--upgrade", action="store_true", help="upgrade the installed code from this extracted release")
    lifecycle.add_argument("--uninstall", action="store_true", help="preview removal of managed software, keeping data")
    i.add_argument("--yes", action="store_true", help="apply --uninstall")
    i.add_argument("destination", nargs="?", type=Path, help="legacy positional bin directory")
    i.add_argument("--bin-dir", type=Path)
    i.add_argument("--home", type=Path)
    i.add_argument("--skills-dir", type=Path, help="explicit directory for Antigravity skill links only")
    i.add_argument("--profile", choices=("generic", "slurm"))
    i.add_argument("--runtime", choices=(*RUNTIMES, "both"), help="both = Codex + Claude. Antigravity is skills only.")
    i.add_argument("--check", action="store_true", help="check requirements and conflicts without writing")
    u = actions.add_parser("upgrade", help="install a verified extracted release, keeping your data")
    u.add_argument("directory", type=Path, help="path to the extracted PI-simulator directory")
    u.add_argument("--check", action="store_true", help="preview the upgrade")
    remove = actions.add_parser("uninstall", help="remove only managed software and preserve lab data")
    r = remove.add_mutually_exclusive_group()
    r.add_argument("--check", action="store_true", help="preview removal (default)")
    r.add_argument("--yes", action="store_true", help="apply the removal")
    d = actions.add_parser("doctor", help="read-only installation check")
    d.add_argument("--json", action="store_true")
    c = actions.add_parser("configure", help="enable the startup briefing for one project")
    c.add_argument("--hooks", required=True, choices=PARTICIPANTS)
    c.add_argument("--remove", action="store_true", help="remove only the exact lab briefing for this project")
    c.add_argument("--project", required=True, type=Path)
    return p


def main():
    home = Path(os.environ.get("LAB_HOME") or Path.home()/"lab").resolve()
    p = build_parser()
    a = p.parse_args()
    if a.cmd in ("upgrade", "uninstall") or (a.cmd == "install" and (a.upgrade or a.uninstall)):
        sys.path.insert(0, str(ROOT/"bin"))
        import lab_lifecycle
        return lab_lifecycle.run(a)
    if a.cmd == "install":
        if a.yes:
            p.error("--yes applies only to --uninstall.")
        if a.runtime in RUNTIMES and a.runtime not in PARTICIPANTS:
            if a.auto:
                p.error("Antigravity is a separate skills-only extension. Omit --auto.")
            return install_extension(a)
        if a.skills_dir is not None:
            p.error("--skills-dir is only for Antigravity.")
        a.home = a.home or home
        if a.bin_dir and a.destination:
            p.error("Use only one launcher directory.")
        return install(a)
    if a.cmd == "configure":
        return configure(home, a.hooks, a.project, a.remove)
    return doctor(home, a.json)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, sqlite3.Error, subprocess.CalledProcessError, AttributeError, TypeError, KeyError) as e:
        sys.exit(f"lab: {e}")
