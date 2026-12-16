"""Exercise the public CLI, including help for commands that normally change state."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "bin" / "lab"


def dispatch_groups():
    dispatch = LAB.read_text().split('case "$cmd" in')[1]
    for aliases, action in re.findall(r"^  ([a-z][a-z|]*)\) +(.+)", dispatch, re.MULTILINE):
        names = aliases.split("|")
        # Messaging forwards distinct verbs together. Other alternatives are aliases.
        if '"$cmd"' in action:
            for name in names:
                yield [name]
        else:
            yield names


class HelpIndex(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="lab help ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.lab = self.home / "lab"
        self.lab.mkdir()
        (self.lab / "lab.env").write_text('touch "$HOME/config-was-executed"\n')
        (self.lab / "BOARD.md").write_text("existing board\n")
        (self.lab / "inbox/help").mkdir(parents=True)
        (self.lab / "inbox/help/unread.md").write_text("unread\n")
        tools = self.home / "tools"
        tools.mkdir()
        for name in ("sbatch", "srun", "squeue", "scancel", "claude", "codex", "notify-send"):
            stub = tools / name
            stub.write_text('#!/bin/sh\ntouch "$HOME/tried-live-action"\nexit 42\n')
            stub.chmod(0o700)
        self.env = dict(HOME=str(self.home), LAB_HOME=str(self.lab), LANG="C.UTF-8",
                        PATH=f"{tools}:{Path(sys.executable).parent}:/bin:/usr/bin",
                        CODEX_THREAD_ID="00000000-0000-4000-8000-000000000001")

    def snapshot(self):
        return {p.relative_to(self.home): (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file()
                else None for p in self.home.rglob("*")}

    def help(self, *args, code=0):
        before = self.snapshot()
        result = subprocess.run([LAB, *args], cwd=self.home, env=self.env, text=True,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        self.assertEqual(before, self.snapshot(), args)
        self.assertEqual(result.returncode, code, (args, result.stdout, result.stderr))
        self.assertTrue(result.stdout if code == 0 else result.stderr, args)
        return result.stdout if code == 0 else result.stderr

    def test_every_dispatched_command_and_alias_has_read_only_help(self):
        index = self.help("help")
        self.assertEqual(index, self.help())
        self.assertEqual(index, self.help("-h"))
        self.assertEqual(index, self.help("--help"))
        for names in dispatch_groups():
            primary = names[0]
            self.assertRegex(index, rf"\b{primary}\b")
            page = self.help("help", primary)
            self.assertNotEqual(index, page)
            self.assertIn(f"lab {primary}", page)
            for name in names:
                with self.subTest(command=name):
                    if name != primary:
                        self.assertEqual(page, self.help("help", name))
                    for flag in ("-h", "--help"):
                        self.assertIn(page, self.help(name, flag))

    def test_nested_flags_and_side_effects(self):
        for args, text in [
            (("note", "a title", "--help"), "lab note"),
            (("setup", "--help"), "lab setup"),
            (("read", "--notice", "--help"), "lab read"),
            (("register", "--codex", "owner", "-h"), "lab register"),
            (("health", "--help"), "live calendar"),
            (("refresh", "--all", "--help"), "--dry-run"),
            (("node", "start", "--help"), "lab node start"),
            (("ext", "review", "send", "--help"), "lab ext"),
            (("meeting", "close", "-h"), "lab meeting close"),
            (("portal", "stop", "--help"), "--browser"),
            (("decision", "--clear", "test", "--help"), "--clear"),
            (("migrate", "depart", "--stop-sessions", "--help"), "--no-notify"),
            (("install", "--auto", "-h"), "--check"),
        ]:
            with self.subTest(args=args):
                self.assertIn(text, self.help(*args))

    def test_both_spellings_render_the_real_action_flags(self):
        for cmd, action, flag in [
            ("aim", "log", "--setting"), ("card", "new", "--claim"),
            ("claim", "add", "--statement"), ("supply", "receive", "--location"),
            ("task", "add", "--desc"), ("cal", "tick", "--dry-run"),
            ("lit", "grep", "--all"), ("data", "add", "--study-name"),
            ("tool", "add", "--invocation"), ("know", "app", "--fragment"),
        ]:
            page = self.help("help", cmd, action)
            self.assertEqual(page, self.help(cmd, action, "--help"))
            self.assertIn(f"lab {cmd} {action}", page)
            self.assertIn(flag, page)
        self.assertIn("--unit", self.help("supply", "--json", "plan", "-h"))

    def test_legacy_topics_typos_and_fresh_home(self):
        index = self.help("help")
        for topic in ("msg message messaging tasks meetings dataset datasets software tools "
                      "claims knowledge facts branch announce literature paper papers admin setup").split():
            self.assertNotEqual(index, self.help("help", topic))
        for args in [("meeting", "help"), ("ext", "help"), ("ext", "review", "help"),
                     ("roster", "help"), ("health", "help"), ("cal", "help", "list")]:
            self.assertNotEqual(index, self.help(*args))
        self.env.update(LAB_HOST_WARN_HOURS="invalid", LAB_TOOL_VERIFY_STALE_DAYS="invalid")
        self.assertIn("--invocation", self.help("help", "tool", "add"))
        self.assertIn("--deadline-hours", self.help("help", "migrate", "depart"))
        self.assertIn("lab help calendar", self.help("help", "calendr", code=2))
        self.assertIn("invalid choice", self.help("help", "task", "bogus", code=2))
        self.env["LAB_HOME"] = str(self.home / "missing")
        self.assertIn("lab portal", self.help("portal", "--help"))
        self.assertFalse((self.home / "missing").exists())

    def test_command_guide_covers_only_current_verbs(self):
        guide = (ROOT / "docs/commands.md").read_text()
        sections = re.findall(r"^### (.+)$", guide, re.MULTILINE)
        names = [name for group in sections for name in group.split(" · ")]
        self.assertCountEqual(names, [group[0] for group in dispatch_groups()])


if __name__ == "__main__":
    unittest.main()
