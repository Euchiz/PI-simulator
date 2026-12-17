#!/usr/bin/env python3
"""Package one committed PI-simulator revision, excluding local files and history."""
import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args]).decode().strip()


# Check release paths against the reviewed list in the same commit. A new
# tracked file must be explicitly selected before it can enter a distribution.
LIST = "scripts/release-files.txt"
SITE_LIST = "scripts/site-files.txt"
BLOCKED = re.compile(
    rb"(?i)(?:https?://[a-z0-9.-]+\.chatgpt\.site\b|appg(?:prj|dep)_[0-9a-z]{12,}"
    rb"|(?:/home|/users|/mnt/[^/\s]+|/scr\d+/users)/[a-z0-9][a-z0-9_-]*/"
    rb"|[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----"
    rb"|(?:xox[baprs]-|xapp-|sk-(?:proj-)?|gh[pousr]_|github_pat_)[a-z0-9_-]{16,}"
    rb"|(?:password|api_key|access_token|secret_key|bearer_token)[\"']?\s*[:=]\s*[\"'][^\"'\n]{8,}[\"'])"
)


def verify(path, selected, prefix="PI-simulator"):
    site = prefix == "lab-site"
    with tarfile.open(path, "r:gz") as archive:
        found = set()
        for item in archive:
            name = Path(item.name)
            if name.is_absolute() or ".." in name.parts or name.parts[0] != prefix:
                raise ValueError(f"Unexpected path: {name}")
            if item.isdir():
                continue
            relative = name.relative_to(prefix).as_posix()
            if not item.isfile() or relative not in selected or relative in found:
                raise ValueError(f"Unapproved release entry: {name}")
            found.add(relative)
            if not site and (relative.startswith(("portal/","assets/portal/","skills/lab-site/")) or
                             name.name in ("relay.py","lab-portal-sync","hosting.example.json",
                                           "lab-node","lab-migrate","codex-lab-host.sh")):
                raise ValueError(f"Unexpected local state or optional Site asset: {name}")
            if name.name in {"lab.env", "portal.json", "host.json", ".pi-install.json", "agent.env",
                             ".pi-ready", ".pi-release.json", ".roster.tsv", ".codex-roster.json", ".env", "registry.md", "BOARD.md",
                             "auth.json", "credentials.json", "hosting.json"} \
                    or name.suffix in {".db", ".sqlite", ".sqlite3", ".pem", ".key", ".log", ".jsonl"} \
                    or (name.name.startswith((".env.", "lab.env.", "credentials.", "secrets.")) and relative != "examples/lab.env.example") \
                    or (relative.startswith("skills/") and name.parts[2] not in {"lab-install", "lab-setup", "lab-use"}) \
                    or (relative.startswith("profiles/") and relative not in {"profiles/generic.env", "profiles/base.env", "profiles/slurm.env"}) \
                    or ".local." in name.name \
                    or set(name.parts).intersection({"node_modules", "dist", ".git", ".portal", "inbox",
                                                     ".openai", ".claude", ".codex", ".agents", ".gemini",
                                                     ".antigravity", ".aws", ".ssh", "secrets", "private", "roles"}):
                raise ValueError(f"Unexpected local state: {name}")
            if BLOCKED.search(archive.extractfile(item).read()):
                # Never echo matched secrets.
                raise ValueError(f"Possible private identifier or credential in {name}")
        if found != set(selected):
            raise ValueError("Missing release files: " + ", ".join(sorted(set(selected)-found)))
        if site:
            manifest = json.load(archive.extractfile("lab-site/assets/portal/hosting.example.json"))
            if manifest != {"d1":"DB","r2":"BUCKET"}:
                raise ValueError("The distribution requires an unpaired portal template.")
            required = ("SKILL.md","scripts/relay.py","assets/portal/src/worker.js","references/hosting.md")
        else:
            required = ("install.sh","bin/lab","bin/lab_portal.py","bin/lab_store.py",
                        "bin/lab_browser.py", "bin/lab_web_api.py", "web/index.html", "web/local.js",
                        "skills/lab-install/SKILL.md","profiles/slurm.env")
        for entry in required:
            archive.getmember(prefix + "/" + entry)


def archive_skill(path, commit, selected):
    # Build a standalone template from the same UI as the local browser.
    # Only the reviewed shared files go into both distributions.
    shared = {"assets/portal/src/" + f for f in (
        "aim-map.js", "apps.js", "index.html", "inventory.js", "portal.css", "portal.js", "visuals.js")}
    paths = {("web/" + Path(f).name if f in shared else "skills/lab-site/" + f): f for f in selected}
    source = path.with_suffix(".tar")
    git("archive", "--format=tar", "--output="+str(source), commit, "--", *paths)
    timestamp = int(git("log", "-1", "--format=%ct", commit))
    with tarfile.open(source, "r:") as tree, path.open("xb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream:
            with tarfile.open(fileobj=stream, mode="w|") as bundle:
                for member in tree:
                    if member.isdir():
                        continue
                    member.name = "lab-site/" + paths[member.name]
                    member.mtime = timestamp
                    member.pax_headers.pop("mtime", None)
                    bundle.addfile(member, tree.extractfile(member) if member.isfile() else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--site",action="store_true",help="Build the standalone lab-site skill instead of the core")
    args=parser.parse_args()
    out = args.directory.resolve()
    prefix = "lab-site" if args.site else "PI-simulator"
    commit = git("rev-parse", "HEAD")
    selected = git("show", commit + ":" + (SITE_LIST if args.site else LIST)).splitlines()
    if not selected or any(not re.fullmatch(r"[A-Za-z0-9_./-]+", f)
                           or Path(f).is_absolute() or ".." in Path(f).parts for f in selected):
        parser.error("Invalid release allowlist.")
    name = f"{prefix}-{commit[:12]}.tar.gz"
    out.mkdir(parents=True, exist_ok=True)
    package = out / name
    checksum = out / (name + ".sha256")
    if package.exists() or checksum.exists():
        parser.error("Destination already contains this revision.")
    with tempfile.TemporaryDirectory(dir=out) as stage:
        path = Path(stage) / name
        if args.site:
            archive_skill(path, commit, selected)
        else:
            git("archive", "--format=tar.gz", "--prefix=PI-simulator/", "--output="+str(path),
                commit, "--", *selected)
        verify(path, selected, prefix)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with checksum.open("x") as f:
            print(digest, " " + name, file=f)
        path.rename(package)
    print(package)
    print(checksum)


if __name__ == "__main__":
    main()
