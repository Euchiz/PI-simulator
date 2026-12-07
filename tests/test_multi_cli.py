"""Run with python3 tests/test_multi_cli.py. Uses disposable inboxes and fake CLIs."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys
from unittest.mock import Mock
import unittest


LAB = Path(__file__).resolve().parents[1] / "bin" / "lab"
THREAD = "0199a213-81c0-7800-8aa1-bbab2a035a53"


class QueueCleanup(unittest.TestCase):
    def test_only_exact_single_input_notices_are_removed_across_pages(self):
        sys.path.insert(0, str(LAB.parent))
        self.addCleanup(sys.path.pop, 0)
        from lab_codex_queue import withdraw_pending

        text = "exact lab notice"
        notice = {"type": "text", "text": text}
        def entry(item_id, *inputs):
            return {"id": item_id, "input": list(inputs)}

        first = [entry("notice", notice), entry("edited", dict(notice, text=text + "!")),
                 entry("mixed", notice, {"type": "image"}), entry("other", dict(notice, text="hello"))]
        pages = [{"data": first, "nextCursor": "next"},
                 {"data": [entry("retry", notice)], "nextCursor": None}]
        sock = Mock()
        responses = [{}, *pages, {"deleted": True}, {"deleted": False}]
        sock.recv.side_effect = [json.dumps({"id": i, "result": r}) for i, r in enumerate(responses, 1)]
        withdraw_pending(sock, THREAD, text)
        requests = [json.loads(call.args[0]) for call in sock.send.call_args_list]
        self.assertEqual([r["params"]["queuedSubmissionId"] for r in requests
                          if r["method"] == "thread/queue/delete"], ["notice", "retry"])
        self.assertEqual(requests[3]["params"]["cursor"], "next")


class MixedLab(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "lab"
        config = self.root / "claude-config"
        self.claude_job = config / "jobs" / "abc123"
        self.claude_job.mkdir(parents=True)
        self.claude_state = self.claude_job / "state.json"
        self.write_claude_state()
        self.calls_path = self.root / "calls.jsonl"
        self.env = dict(os.environ)
        for key in ("CLAUDE_JOB_DIR", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID",
                    "LAB_FROM", "SLURM_JOB_ID", "LAB_CODEX_QUEUE_REMOTE", "LAB_CODEX_QUEUE_TOKEN_ENV"):
            self.env.pop(key, None)
        self.env.update(CODEX_HOME=str(self.root / "codex-home"), LAB_HOME=str(self.home), CLAUDE_CONFIG_DIR=str(config),
                        LAB_HOST_CODEX="0", LAB_CLAUDE_REMOTE_WAKE="0",
                        TEST_CLI_CALLS=str(self.calls_path))
        stub = '''#!/usr/bin/env python3
import json, os, pathlib, sys
with open(os.environ['TEST_CLI_CALLS'], 'a') as out:
    out.write(json.dumps([pathlib.Path(sys.argv[0]).name, *sys.argv[1:]]) + '\\n')
if os.environ.get('TEST_CLI_WARN'):
    print('Warning: thread was queued but not resumed', file=sys.stderr)
sys.exit(int(os.environ.get('TEST_CLI_EXIT', '0')))
'''
        for name, setting in [("codex", "LAB_CODEX_HOST_BIN"), ("claude", "LAB_CLAUDE_BIN")]:
            path = self.root / name
            path.write_text(stub)
            path.chmod(0o700)
            self.env[setting] = str(path)
        self.run_lab("register", "--codex", "coder", CODEX_THREAD_ID=THREAD)

    def write_claude_state(self, name="Technician", updated=None):
        self.claude_state.write_text(json.dumps({
            "name": name, "daemonShort": "abc123", "state": "done",
            "updatedAt": updated or datetime.now(timezone.utc).isoformat(),
            "bridgeSessionId": "cse_test", "bridgeOutboundOnly": False,
        }))

    def run_lab(self, *args, check=True, **env):
        return subprocess.run([LAB, *args], env={**self.env, **env}, check=check,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)

    def calls(self):
        return [json.loads(line) for line in self.calls_path.read_text().splitlines()] if self.calls_path.exists() else []

    def inbox(self, name):
        return self.home / "inbox" / name

    def test_claude_to_codex_uses_binding_and_only_owner_consumes(self):
        self.run_lab("send", f"@{THREAD}", "review", "private to the lab inbox",
                     CLAUDE_JOB_DIR=str(self.claude_job))
        call, = self.calls()
        self.assertEqual(call[:5], ["codex", "queue", "--thread", THREAD, "--resume"])
        self.assertNotIn("private to the lab inbox", " ".join(call))
        peek = self.run_lab("read", "coder", CLAUDE_JOB_DIR=str(self.claude_job)).stdout
        self.assertIn("private to the lab inbox", peek)
        self.assertEqual(len(list(self.inbox("coder").glob("*.md"))), 1)
        read = self.run_lab("read", CODEX_THREAD_ID=THREAD).stdout
        self.assertIn("from: technician", read)
        self.assertEqual(len(list((self.inbox("coder") / ".read").glob("*.md"))), 1)
        self.assertEqual(self.run_lab("name", CODEX_THREAD_ID=THREAD).stdout.strip(), "coder")

    def test_codex_to_claude_remote_and_native_fallback(self):
        manual = self.run_lab("send", "technician", "manual", "first", CODEX_THREAD_ID=THREAD)
        self.assertIn('SendMessage(to: "Technician"', manual.stdout)
        self.assertFalse(self.calls())
        remote = self.run_lab("send", "technician", "remote", "second", CODEX_THREAD_ID=THREAD,
                              LAB_CLAUDE_REMOTE_WAKE="1")
        self.assertIn("wake-up accepted", remote.stdout)
        call, = self.calls()
        self.assertEqual(call[:2], ["claude", "-p"])
        self.assertEqual(call[-2:], ["--cloud", "cse_test"])
        read = self.run_lab("read", CLAUDE_JOB_DIR=str(self.claude_job)).stdout
        self.assertEqual(read.count("from: coder"), 2)

    def test_stale_claude_bridge_requires_an_explicit_force_send(self):
        self.write_claude_state(updated="2020-01-01T00:00:00+00:00")
        env = dict(CODEX_THREAD_ID=THREAD, LAB_CLAUDE_REMOTE_WAKE="1")
        rejected = self.run_lab("send", "technician", "stale", "should refuse", check=False, **env)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("stale", rejected.stderr)
        self.assertIn("stale", next(line for line in self.run_lab("who", **env).stdout.splitlines()
                                    if "technician" in line))
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.inbox("technician").exists())
        self.run_lab("send", "--force", "technician", "explicit", "can be queued", **env)
        self.assertEqual(len(list(self.inbox("technician").glob("*.md"))), 1)
        self.assertEqual(len(self.calls()), 1)

    def test_failed_and_warned_wakes_leave_mail_and_retry_does_not_copy_it(self):
        result = self.run_lab("send", "coder", "daemon down", "mail survives", TEST_CLI_EXIT="1")
        self.assertIn("wake-up rejected", result.stdout)
        retry = self.run_lab("wake", "coder", TEST_CLI_WARN="1")
        self.assertIn("Check whether the thread resumed", retry.stdout)
        self.assertEqual(len(list(self.inbox("coder").glob("*.md"))), 1)

    def test_collision_neither_routes_nor_consumes(self):
        self.run_lab("send", "coder", "initial", "queued before collision")
        self.write_claude_state(name="Coder")
        self.assertIn("collision", self.run_lab("who").stdout)
        rejected = self.run_lab("send", "--force", "coder", "collision", "stop", check=False)
        self.assertNotEqual(rejected.returncode, 0)
        read = self.run_lab("read", CODEX_THREAD_ID=THREAD, check=False)
        self.assertNotEqual(read.returncode, 0)
        self.assertEqual(len(list(self.inbox("coder").glob("*.md"))), 1)

    def test_codex_identity_is_used_by_task_registries(self):
        self.run_lab("task", "add", "--title", "Mixed task", "--desc", "one",
                     CODEX_THREAD_ID=THREAD, LAB_FROM="wrong")
        task = self.run_lab("task", "show", "1").stdout
        self.assertIn("coder", task)
        self.assertNotIn("wrong", task)

    def test_concurrent_same_subject_sends_are_distinct(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = pool.map(lambda i: self.run_lab("send", "coder", "same", f"message {i}"), range(4))
            list(results)
        self.assertEqual(len(list(self.inbox("coder").glob("*.md"))), 4)
        self.assertEqual(len(self.calls()), 1)
        first_notice = self.calls()[0][-1]
        self.assertIn("lab read --notice", first_notice)
        self.run_lab("wake", "coder")
        self.assertEqual(self.calls()[1][-1], first_notice)
        read = self.run_lab("read", CODEX_THREAD_ID=THREAD)
        self.assertEqual(read.stdout.count("subject: same"), 4)
        late = self.run_lab("read", "--notice", CODEX_THREAD_ID=THREAD)
        self.assertIn("already collected", late.stdout)
        self.run_lab("send", "coder", "next batch", "new mail")
        self.assertNotEqual(self.calls()[-1][-1], first_notice)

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


if __name__ == "__main__":
    unittest.main()
