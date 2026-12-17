"""Developer-only tests with a fake scheduler and disposable inboxes."""
import json
import os
import subprocess
import unittest
from test_multi_cli import LAB, LabFixture


class ManagedHost(LabFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.env["LAB_EXPERIMENTAL_HOST"] = "1"

    def test_slurm_dispatch_only_on_host_and_resets_on_new_host_job(self):
        self.run_lab("send", "coder", "from another node", "check the inbox", LAB_HOST_CODEX="1")
        self.assertEqual(self.calls(), [])
        host = self.home / "host.json"
        host.write_text(json.dumps(dict(job="100", node=os.uname().nodename)))
        bad = self.run_lab("roster", "dispatch-codex", SLURM_JOB_ID="99", check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.run_lab("roster", "dispatch-codex", SLURM_JOB_ID="100", TEST_CLI_EXIT="1")
        self.run_lab("roster", "dispatch-codex", SLURM_JOB_ID="100")
        self.run_lab("roster", "dispatch-codex", SLURM_JOB_ID="100")
        self.assertEqual(len(self.calls()), 2)
        (self.home / ".codex-wakes" / ".paused-100").touch()
        self.run_lab("send", "coder", "during rotation", "check later", LAB_HOST_CODEX="1")
        self.run_lab("roster", "dispatch-codex", SLURM_JOB_ID="100")
        self.assertEqual(len(self.calls()), 2)
        host.write_text(json.dumps(dict(job="101", node=os.uname().nodename)))
        self.run_lab("roster", "dispatch-codex", SLURM_JOB_ID="101")
        self.assertEqual(len(self.calls()), 3)
        self.assertEqual(len(list(self.inbox("coder").glob("*.md"))), 2)

    def test_successor_waits_for_a_successful_scheduler_check(self):
        migration = self.home / "migrate" / "test"
        (migration / "status").mkdir(parents=True)
        (migration / "manifest.json").write_text(json.dumps(dict(old_job="100", new_job="101")))
        for name, source in {
            "scontrol": 'echo "EndTime=2026-12-31T23:59:59"',
            "squeue": '''
                state="$LAB_HOME/scheduler-checks"
                count=$(cat "$state" 2>/dev/null || echo 0)
                echo "$((count + 1))" > "$state"
                case "$count" in
                    0) exit 1;;
                    1) echo 100;;
                esac
            ''',
            "sleep": '''[ "$1" != 60 ] || kill -TERM "$PPID"''',
            "claude": '''echo '[]' ''',
        }.items():
            stub = self.root / "fake-scheduler" / name
            stub.parent.mkdir(exist_ok=True)
            stub.write_text("#!/usr/bin/env bash\n" + source + "\n")
            stub.chmod(0o700)
        result = subprocess.run([LAB.with_name("lab-node"), "_run", "100"], capture_output=True,
                                text=True, timeout=10, env={**self.env, "SLURM_JOB_ID": "101",
                                "LAB_HOST_CODEX": "1", "PATH": f"{stub.parent}:{os.environ['PATH']}"})
        self.assertIn("GREENLIT", result.stdout)
        self.assertGreaterEqual(int((self.home / "scheduler-checks").read_text()), 3)
        self.assertEqual(self.calls(), [["codex", "app-server", "daemon", "start"]])

    def test_managed_host_rejects_unpinned_binary_before_submission(self):
        for binary in ("", "codex", str(self.root / "missing")):
            with self.subTest(binary=binary):
                result = self.run_lab("node", "start", check=False, LAB_HOST_CODEX="1", LAB_CODEX_HOST_BIN=binary)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("LAB_CODEX_HOST_BIN", result.stderr)
                self.assertFalse((self.home / "host.json").exists())
