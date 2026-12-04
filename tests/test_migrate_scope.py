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
        self.home = self.root / "home"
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
        sessions = [dict(id="aaaa1111", name="alpha", sessionId="sid-alpha", state="done", pid=self.alpha),
                    dict(id="bbbb2222", name="beta", sessionId="sid-beta", state="done", pid=self.beta),
                    dict(id="cccc3333", name="gamma", sessionId="sid-gamma", state="working")]
        (self.root / "sessions.json").write_text(json.dumps(sessions))
        project = self.home / ".claude" / "projects" / "proj"
        project.mkdir(parents=True)
        for s in sessions:                                    # every session is resumable
            (project / f"{s['sessionId']}.jsonl").write_text("{}\n")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("SLURM_", "CLAUDE_", "LAB_"))}
        self.env.update(HOME=str(self.home), LAB_HOME=str(self.lab), PATH=f"{bindir}:{os.environ['PATH']}",
                        TEST_SESSIONS=str(self.root / "sessions.json"), TEST_STOPS=str(self.stops))

    def child(self, job):
        proc = subprocess.Popen(["sleep", "120"], env={**os.environ, "SLURM_JOB_ID": job})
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

    def test_without_slurm_every_local_session_is_in_scope_but_not_remote_ones(self):
        self.migrate("start", "--new-job", "9999", "--no-notify")
        self.assertEqual(self.recorded(), ["alpha", "beta"])
        self.migrate("force")
        self.assertEqual(sorted(self.stopped()), ["aaaa1111", "bbbb2222"])

    def test_a_job_that_owns_no_session_touches_nothing(self):
        out = self.migrate("start", "--new-job", "9999", "--no-notify", job="7777").stdout
        self.assertIn("Nothing will be wrapped up, stopped or moved", out)
        self.assertEqual(self.recorded(), [])
        self.migrate("force", job="7777")
        self.assertEqual(self.stopped(), [])


if __name__ == "__main__":
    unittest.main()
