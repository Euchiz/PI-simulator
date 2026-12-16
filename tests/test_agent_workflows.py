"""Run agent workflows against a fresh installation without external services."""
from datetime import date, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AgentWorkflows(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="lab workflow ")
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.project = self.home / "example project"
        self.project.mkdir()
        tools = self.home / "tools"
        tools.mkdir()
        for cli in ("codex", "claude"):
            path = tools / cli
            path.write_text('#!/bin/sh\ntouch "$HOME/contacted-runtime"\nexit 42\n')
            path.chmod(0o700)
        self.env = dict(HOME=str(self.home), LANG="C.UTF-8", PYTHONDONTWRITEBYTECODE="1",
                        PATH=f"{self.home}/.local/bin:{tools}:{Path(sys.executable).parent}:/usr/bin:/bin")
        self.invoke(ROOT / "install.sh", "--auto", "--profile", "generic")
        self.env["CODEX_THREAD_ID"] = "00000000-0000-4000-8000-000000000001"
        self.lab("register", "--codex", "analysis", self.project)
        self.assertEqual("analysis", self.lab("name").strip())

    def tearDown(self):
        self.assertFalse((self.home / "contacted-runtime").exists())

    def invoke(self, *args, status=0):
        p = subprocess.run(args, env=self.env, cwd=self.project, text=True,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        self.assertEqual(p.returncode, status, (args, p.stdout, p.stderr))
        return p.stdout

    def lab(self, *args, status=0):
        return self.invoke("lab", *args, status=status)

    def test_installed_skill_and_calendar_lookup(self):
        index = self.lab("help")
        code = self.home / ".local/share/pi-simulator"
        self.assertTrue((code / "docs/commands.md").is_file())
        for runtime in (".agents", ".claude"):
            skill = (self.home / runtime / "skills/lab-use/SKILL.md").read_text()
            for stage in re.findall(r"^## (.+)$", skill, re.MULTILINE):
                self.assertIn(stage, index)
        self.assertIn("lab-use", self.lab("startup"))
        self.assertIn("--within", self.lab("help", "calendar", "list"))
        for days, title in [(-1, "Late"), (3, "Review"), (9, "Later")]:
            self.lab("cal", "add", "--title", title, "--on", str(date.today() + timedelta(days=days)),
                     "--owner", "analysis")
        result = self.lab("cal", "list", "--within", "7")
        self.assertIn("Late", result)
        self.assertIn("Review", result)
        self.assertIn("analysis", result)
        self.assertNotIn("Later", result)
        self.assertIn("Review", self.lab("portal", "calendar", "--plain"))
        self.assertIn("lab portal", self.lab("help", "portal"))
        self.assertTrue(json.loads(self.lab("doctor", "--json"))["ok"])

    def test_search_then_register_and_reuse(self):
        self.assertIn("no tool matches", self.lab("tool", "find", "formatter", status=1))
        self.assertIn("--invocation", self.lab("tool", "add", "--help"))
        self.lab("tool", "add", "--id", "pretty", "--name", "JSON formatter",
                 "--desc", "Pretty print", "--invocation", "python3 -m json.tool")
        self.assertIn("pretty", self.lab("tool", "find", "formatter"))
        self.assertIn("Status 1", self.lab("help", "data"))
        self.lab("data", "check", "REPORT-001")
        self.lab("data", "add", "--id", "draft", "--study-name", "Report",
                 "--location", self.project, "--status-line", "Draft",
                 "--usage", "Example", "--accession", "REPORT-001")
        self.assertIn("draft", self.lab("data", "check", "REPORT-001", status=1))
        self.assertIn(str(self.project), self.lab("data", "show", "draft"))

    def test_notice_tasks_and_reminders(self):
        inbox = self.home / "lab/inbox/analysis"
        sample = inbox / "message.md"
        sample.write_text("Review the report\n")
        self.assertIn("1 unread", self.lab("inbox", "analysis"))
        self.lab("read", "--help")
        self.lab("setup", "--help")
        self.assertTrue(sample.exists())
        self.assertIn("Review the report", self.lab("read", "--notice"))
        self.assertIn("already collected", self.lab("read", "--notice"))
        self.lab("task", "add", "--title", "Review", "--desc", "Check report")
        self.lab("task", "take", "1")
        self.assertIn("Review", self.lab("task", "list", "--mine"))
        self.lab("task", "done", "1", "--note", "Checked")
        reminder = json.loads(self.lab("decision", "Publish the report?", "--json"))
        self.assertIn("Publish the report?", self.lab("portal", "decisions", "--plain"))
        self.lab("decision", "--clear", reminder["id"])
        self.assertEqual([], json.loads(self.lab("decision", "--list", "--json")))

    def test_supply_order_and_receipt_replay(self):
        self.assertIn("--operation", self.lab("help", "supply", "plan"))
        request = ("supply", "plan", "--name", "Paper", "--unit", "packs", "--qty", "2",
                   "--operation", "example-order", "--json")
        plan = json.loads(self.lab(*request))
        self.assertEqual(plan, json.loads(self.lab("supply", "receipt", "example-order", "--json")))
        self.assertEqual(plan, json.loads(self.lab(*request)))
        self.assertIn("Paper", self.lab("portal", "supply", "--orders", "--plain"))
        self.lab("supply", "ordered", plan["order"])
        self.lab("supply", "receive", plan["order"], "--location", "Shelf")
        items = json.loads(self.lab("supply", "list", "--json"))["items"]
        self.assertEqual([(i["name"], i["total"]) for i in items], [("Paper", 2)])


if __name__ == "__main__":
    unittest.main()
