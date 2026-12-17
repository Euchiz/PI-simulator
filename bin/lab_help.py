"""Read the shipped command guide and render flags without calling command handlers."""
from pathlib import Path
import difflib
import os
import runpy
import sys
import textwrap

BIN = Path(__file__).resolve().parent
GUIDE = BIN.parent / "docs/commands.md"

# Preserve both CLI aliases and the original help topic names.
ALIASES = {
    "msg": "messaging", "message": "messaging", "mail": "messaging",
    "agents": "who", "registration": "register", "tasks": "task", "meetings": "meeting",
    "calendar": "cal", "deadlines": "cal", "dataset": "data", "datasets": "data",
    "tools": "tool", "software": "tool", "literature": "lit", "paper": "lit",
    "papers": "lit", "claims": "claim", "aims": "aim", "cards": "card",
    "announce": "board", "supplies": "supply", "orders": "supply",
    "decisions": "decision", "jobs": "node", "slurm": "node", "browser": "portal",
}
TOPICS = {
    "knowledge": ("claim", "aim", "card", "map"),
    "messaging": ("who", "inbox", "send"),
    "admin": ("install", "upgrade", "uninstall", "register", "setup", "doctor", "node", "portal"),
}
# Only these parser factories may be loaded, never a path supplied by the caller.
PARSERS = {
    "data": ("lab-data", "build_parser"), "tool": ("lab-tool", "build_parser"),
    "task": ("lab-task", "build"), "cal": ("lab-cal", "build_parser"),
    "lit": ("lab-lit", "build_parser"),
    "supply": ("lab_supply.py", "parser"), "decision": ("lab_decision.py", "build_parser"),
    "portal": ("lab_portal.py", "build_parser"),
}
INSTALL = ("install", "upgrade", "uninstall", "configure", "doctor")
KNOW = ("claim", "know", "aim", "card", "map", "branch", "facts")


def guide():
    """Level two headings group work. Level three headings list the commands sharing a page."""
    groups, pages = {}, {}
    for section in GUIDE.read_text(encoding="utf-8").split("\n## ")[1:]:
        group, *entries = section.split("\n### ")
        names = groups[group.strip()] = []
        for entry in entries:
            heading, body = entry.split("\n", 1)
            page = heading + "\n\n" + body.strip().replace("`", "")
            for name in heading.split(" · "):
                names.append(name)
                pages[name] = page
    return groups, pages


def flags(name, args):
    """Reuse argparse's own help action. A parser result is never dispatched."""
    if name in INSTALL:
        parser = runpy.run_path(str(BIN / "lab_install.py"))["build_parser"]()
        args = [name, *args]
    elif name in KNOW:
        build = runpy.run_path(str(BIN / "lab-know"))["build_parser"]
        parser = build("lab " + name if name in ("claim", "know") else "lab")
        if name not in ("claim", "know"):
            args = [name, *args]
    elif name in PARSERS:
        filename, factory = PARSERS[name]
        parser = runpy.run_path(str(BIN / filename))[factory]()
    else:
        return
    parser.parse_args([*args, "--help"])


def main(args):
    groups, pages = guide()
    direct = bool(args and args[0] not in ("help", "-h", "--help"))
    if not direct:
        args = args[1:]
    if not args or args[0] in ("help", "-h", "--help"):
        print("PI-simulator · lab commands\n")
        for group, names in groups.items():
            print(textwrap.fill("  ".join(names), width=80, initial_indent=f"  {group:14} ",
                                subsequent_indent=" " * 17, break_on_hyphens=False))
        print("\n  lab help COMMAND          Examples and effects, e.g. lab help cal")
        print("  lab help COMMAND ACTION   Exact flags, e.g. lab help supply plan")
        print("  lab COMMAND --help        Command help without running it")
        print("  Related topics            " + "  ".join(TOPICS))
        print("\nNew session? Ask your agent to use lab-setup. Check with lab name and lab who.")
        return 0

    topic, *rest = args
    name = ALIASES.get(topic, topic)
    if name not in pages and name not in TOPICS:
        matches = difflib.get_close_matches(topic, [*pages, *ALIASES, *TOPICS], n=1)
        hint = f"lab help {matches[0]}" if matches else "lab help"
        print(f"Unknown help topic {topic!r}. Try {hint}.", file=sys.stderr)
        return 2

    # For natural shell forms such as 'lab task add --help' and 'lab help task add',
    # argparse renders the same specific options, even when the action normally writes.
    if rest and rest[0] not in ("-h", "--help"):
        flags(name, rest)
    print("\n\n".join(pages[key] for key in TOPICS.get(name, (name,))))
    if direct or rest:
        flags(name, [])
    return 0


if __name__ == "__main__":
    # Invalid site-specific values must not break the parser defaults used by help.
    for key in list(os.environ):
        if key.startswith("LAB_"):
            del os.environ[key]
    sys.path.insert(0, str(BIN))  # -I excludes the current project and PYTHONPATH.
    sys.exit(main(sys.argv[1:]))
