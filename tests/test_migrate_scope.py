"""Run with python3 tests/test_migrate_scope.py. lab migrate must only wrap up, stop and move the
sessions that live in the allocation being drained — never the rest of the account's sessions.

Uses real child processes with chosen SLURM_JOB_ID values, so the /proc check is the production one,
and a fake `claude` that lists sessions and logs every `claude stop`."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


MIGRATE = Path(__file__).resolve().parents[1] / "bin" / "lab-migrate"
FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
sessions = json.load(open(os.environ["TEST_SESSIONS"]))
if sys.argv[1:3] == ["agents", "--json"]:
    print(json.dumps(sessions))
elif sys.argv[1:2] == ["stop"]:
    with open(os.environ["TEST_STOPS"], "a") as log:
        log.write(sys.argv[2] + "\n")
'''


class MigrateScope(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.claude = self.root / "claude"
        self.lab = self.root / "lab"
        self.stops = self.root / "stops.log"
        bindir = self.root / "bin"
        bindir.mkdir()
        (bindir / "claude").write_text(FAKE_CLAUDE)
        (bindir / "claude").chmod(0o700)
        # alpha lives in the host job being drained, beta in some other job on this node,
        # gamma has no local process at all (a cloud or other-machine session)
        self.alpha = self.child("4242")
        self.beta = self.child("5555")
        self.sessions = self.root / "sessions.json"
        sessions = [dict(id="aaaa1111", name="alpha", sessionId="sid-alpha", state="done", pid=self.alpha),
                    dict(id="bbbb2222", name="beta", sessionId="sid-beta", state="done", pid=self.beta),
                    dict(id="cccc3333", name="gamma", sessionId="sid-gamma", state="working"),
                    dict(id="dddd4444", name="unregistered", sessionId="sid-delta", state="done", pid=self.child("4242")),
                    dict(id="eeee5555", name="login", sessionId="sid-login", state="done", pid=self.child(None)),
                    dict(id="ffff6666", name="wrong-job-id", sessionId="sid-wrong", state="done", pid=self.child("4242"))]
        self.sessions.write_text(json.dumps(sessions))
        self.lab.mkdir()
        (self.lab / ".roster.tsv").write_text("aaaa1111\talpha\nbbbb2222\tbeta\ncccc3333\tgamma\neeee5555\tlogin\nffff7777\twrong-job-id\n")
        project = self.claude / "projects" / "proj"
        project.mkdir(parents=True)
        for s in sessions:                                    # every session is resumable
            (project / f"{s['sessionId']}.jsonl").write_text("{}\n")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("SLURM_", "CLAUDE_", "LAB_"))}
        self.env.update(LAB_EXPERIMENTAL_HOST="1", CLAUDE_CONFIG_DIR=str(self.claude), LAB_HOME=str(self.lab), PATH=f"{bindir}:{os.environ['PATH']}",
                        TEST_SESSIONS=str(self.sessions), TEST_STOPS=str(self.stops))

    def child(self, job):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SLURM_", "CLAUDE_"))}
        if job:
            env["SLURM_JOB_ID"] = job
        proc = subprocess.Popen(["sleep", "120"], env=env)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        return proc.pid

    def migrate(self, *args, job=None):
        env = dict(self.env)
        if job:
            env["SLURM_JOB_ID"] = job
        return subprocess.run([sys.executable, str(MIGRATE), *args], env=env,
                              capture_output=True, text=True, timeout=120)

    def recorded(self):
        return sorted(p.stem for p in self.lab.glob("migrate/*/status/*.json"))

    def stopped(self):
        return self.stops.read_text().split() if self.stops.exists() else []

    def test_host_job_migration_records_and_stops_only_its_own_sessions(self):
        out = self.migrate("start", "--new-job", "9999", "--no-notify", job="4242").stdout
        self.assertEqual(self.recorded(), ["alpha"])
        self.assertIn("left alone", out)
        self.migrate("force", job="4242")
        self.assertEqual(self.stopped(), ["aaaa1111"])

    def test_without_slurm_only_registered_sessions_outside_any_job_are_in_scope(self):
        self.migrate("start", "--new-job", "9999", "--no-notify")
        self.assertEqual(self.recorded(), ["login"])
        self.migrate("force")
        self.assertEqual(self.stopped(), ["eeee5555"])

    def test_a_job_that_owns_no_session_touches_nothing(self):
        out = self.migrate("start", "--new-job", "9999", "--no-notify", job="7777").stdout
        self.assertIn("Nothing will be wrapped up, stopped or moved", out)
        self.assertEqual(self.recorded(), [])
        self.migrate("force", job="7777")
        self.assertEqual(self.stopped(), [])

    def test_force_rechecks_that_prechecked_session_still_belongs_to_the_job(self):
        self.migrate("start", "--new-job", "9999", "--no-notify", job="4242")
        rows = json.loads(self.sessions.read_text())
        rows[0]["pid"] = self.beta
        self.sessions.write_text(json.dumps(rows))
        self.migrate("force", job="4242")
        self.assertEqual(self.stopped(), [])

    def test_force_on_another_job_is_rejected_even_with_a_valid_manifest(self):
        self.migrate("start", "--new-job", "9999", "--no-notify", job="4242")
        result = self.migrate("force", job="5555")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("departing lab host", result.stderr)
        self.assertEqual(self.stopped(), [])

    def test_move_refuses_legacy_rows_and_requires_successful_slurm_lookup(self):
        self.migrate("start", "--id", "pilot", "--new-job", "9999", "--no-notify", job="4242")
        status = self.lab / "migrate" / "pilot" / "status"
        legacy = json.loads((status / "alpha.json").read_text())
        del legacy["scope_node"]
        del legacy["scope_job"]
        legacy.update(agent="beta", short_id="bbbb2222", session_id="sid-beta")
        (status / "beta.json").write_text(json.dumps(legacy))
        fake_squeue = self.root / "bin" / "squeue"
        fake_squeue.write_text("#!/bin/sh\nexit 1\n")
        fake_squeue.chmod(0o700)
        result = self.migrate("move", "--id", "pilot", "--dry-run", job="9999")
        self.assertIn("UNVERIFIED", result.stdout)
        self.assertIn("alpha", result.stdout)
        self.assertNotIn("beta", result.stdout)
        fake_squeue.write_text("#!/bin/sh\nexit 0\n")
        result = self.migrate("move", "--id", "pilot", "--dry-run", job="9999")
        self.assertIn("WOULD MOVE", result.stdout)
        self.assertNotIn("beta", result.stdout)


if __name__ == "__main__":
    unittest.main()
