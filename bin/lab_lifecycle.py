"""Manage the private software copy. Never initialize, migrate or delete lab records."""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import lab_install as api


def private_directory(path):
    if (not path.is_absolute() or path.resolve() != path or not path.is_dir()
            or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077):
        raise ValueError(f"Expected a private, installer-owned directory at {path}.")


def check_contents(code, names):
    # Check against the OLD manifest. A newer release may have dropped files.
    allowed = set(names) | {api.RELEASE, ".pi-ready"}
    dirs = {str(p) for name in names for p in Path(name).parents}
    for path in code.rglob("*"):
        name = str(path.relative_to(code))
        if not path.is_symlink():
            if path.is_dir() and (name in dirs or path.name == "__pycache__"):
                continue
            if path.is_file():
                if name in allowed:
                    continue
                if path.parent.name == "__pycache__" and re.fullmatch(
                        r".+\.(?:cpython|pypy)-[\w-]+(?:\.opt-\d+)?\.pyc", path.name):
                    continue
        raise ValueError(f"Unrecognized file or link {path}. Move personal files out of the managed copy first.")


def inspect_installation(requested=None):
    code = api.install_root()
    private_directory(code)
    for path in (code/api.RELEASE, code/".pi-ready"):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Incomplete managed installation. Repair with its original release first.")
    record = json.loads((code/api.RELEASE).read_text())
    home = Path(record["home"])
    private_directory(home)
    for supplied in (requested, os.environ.get("LAB_HOME")):
        if supplied and Path(supplied).expanduser().resolve() != home:
            raise ValueError("Conflicting lab home. Check the installation before continuing.")
    if home == code or home in code.parents or code in home.parents:
        raise ValueError("Installation and lab data overlap.")
    if (home/api.MARKER).is_symlink():
        raise ValueError("Refusing symlinked lab metadata.")
    meta = api.load_meta(home)
    if (not meta or meta != record["installation"] or meta["source"] != str(code)
            or meta["runtime"] not in (*api.PARTICIPANTS, "both")):
        raise ValueError("Lab and software installation records disagree. Restore the matching records.")
    if os.path.lexists(home/"host.json"):
        raise ValueError("Recorded Slurm host. Keep the existing installation through handoff. "
                         "Retire it separately and archive host.json only after verifying the job has ended.")
    from lab_browser import control_path
    lock = control_path(home).with_suffix(".lock")
    if lock.exists():
        with lock.open("rb") as fd:
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Browser portal in use. Close it with lab portal stop before continuing.")
    names = api.release_files(code)
    if api.fingerprint(code, names) != meta["release"]:
        raise ValueError("Modified managed software. Preserve local changes and restore the matching release first.")
    check_contents(code, names)
    entry = Path(meta["entry"])
    if (not entry.is_absolute() or entry.name != "lab" or entry.parent.resolve() != entry.parent
            or home in entry.parents or code in entry.parents or entry in (code, home)):
        raise ValueError("Invalid recorded launcher path.")
    if os.path.lexists(entry) and (entry.is_symlink() or not entry.is_file()
                                 or entry.read_text() != api.launcher(home, code)):
        raise ValueError(f"Preserving changed launcher at {entry}.")
    links = [(link, target) for link, target in api.skill_links(meta["runtime"], source_root=code)
             if link.is_symlink() and os.readlink(link) == str(target)]
    return api.Plan(home, entry, code, meta, names, links, True)


def write_record(path, contents):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(contents)
        tmp = Path(f.name)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def upgrade(args, current):
    args.home = current.home
    plan = api.plan_install(args)
    if not plan.entry.is_file() or any(not link.is_symlink() for link, _ in plan.links):
        raise ValueError("Repair missing links or launcher with the original installer first.")
    version = (api.ROOT/"VERSION").read_text().strip()
    if (current.code/"VERSION").is_file():
        old = (current.code/"VERSION").read_text().strip()
        if tuple(map(int, version.split("."))) < tuple(map(int, old.split("."))):
            raise ValueError("This release is older than the installation. Use a newer release.")
    if current.metadata == plan.metadata:
        print("Already running this release. No changes.")
        return
    if plan.code == api.ROOT or plan.code in api.ROOT.parents:
        raise ValueError("Use a separate extracted release for upgrades.")
    print(f"Upgrade {plan.code} to PI-simulator {version}")
    print(f"Keep {plan.home}, settings, launcher and {plan.runtime} skills.")
    if args.check:
        print("Preflight only. No files changed.")
        return

    marker = plan.home/api.MARKER
    with api.installation_lock(plan.code), api.stage_code(plan) as staged:
        (staged/".pi-ready").touch()
        if current != inspect_installation(plan.home) or plan != api.plan_install(args):
            raise ValueError("Installation changed during upgrade. Retry.")
        before = marker.read_bytes()
        # Keep the original outside the staging directory until verification succeeds.
        backup = Path(tempfile.mkdtemp(dir=plan.code.parent, prefix=".pi-rollback-"))
        previous = backup/"previous"
        (backup/api.MARKER).write_bytes(before)
        plan.code.rename(previous)
        try:
            staged.rename(plan.code)
            write_record(marker, json.dumps(plan.metadata, indent=2).encode())
            api.verify_identity(plan)
            api.verify_install(plan)
        except BaseException:
            if plan.code.exists():
                plan.code.rename(staged)
            previous.rename(plan.code)
            write_record(marker, before)
            print("Upgrade failed. Previous installation restored.")
            raise
        finally:
            if not previous.exists():
                (backup/api.MARKER).unlink()
                backup.rmdir()
        shutil.rmtree(backup)
    print("Upgrade verified. Lab data and settings retained.")


def uninstall(args, current):
    print(f"Remove managed software {current.code}")
    if current.entry.exists():
        print(f"Remove launcher {current.entry}")
    for link, _ in current.links:
        print(f"Remove link {link}")
    print(f"Keep lab data and settings at {current.home}. Project settings and custom skill directories stay intact.")
    if not args.yes:
        print("Preview only. Add --yes to apply.")
        return
    with api.installation_lock(current.code):
        if current != inspect_installation(current.home):
            raise ValueError("Installation changed. Preview again.")
        # Unlink only exact installer-created targets. Preserve personal replacements.
        for link, target in current.links:
            if link.is_symlink() and os.readlink(link) == str(target):
                link.unlink()
        if current.entry.is_file() and not current.entry.is_symlink():
            if current.entry.read_text() != api.launcher(current.home, current.code):
                raise ValueError("Launcher changed. Preserving it.")
            current.entry.unlink()
        shutil.rmtree(current.code)
    print("Uninstalled. Run the matching installer to reconnect to the retained lab.")


def run(args):
    if args.cmd == "upgrade":
        installer = args.directory.expanduser().resolve()/"install.sh"
        if not installer.is_file() or installer.is_symlink():
            raise ValueError("Supply the path to a verified, extracted PI-simulator release.")
        return subprocess.run([installer, "--upgrade", *(["--check"] if args.check else [])]).returncode
    if args.cmd == "install":
        if any((args.bin_dir, args.destination, args.profile, args.runtime, args.skills_dir)):
            raise ValueError("Upgrades and removal keep the original installation settings.")
        if args.yes and (args.upgrade or args.check):
            raise ValueError("Use --yes only to apply --uninstall.")
    os.umask(0o077)
    current = inspect_installation(getattr(args, "home", None))
    if args.cmd == "uninstall" or args.uninstall:
        return uninstall(args, current)
    return upgrade(args, current)
