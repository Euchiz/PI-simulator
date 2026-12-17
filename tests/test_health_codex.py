"""Run with python3 tests/test_health_codex.py. The Codex host-daemon section of lab-healthcheck,
against a disposable lab and a fake `codex` that answers `app-server daemon version`."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest


CHECK = Path(__file__).resolve().parents[1] / "bin" / "lab-healthcheck"
THREAD = "00000000-0000-4000-8000-000000000001"
JOB = "4242"


class CodexHealth(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.lab = root / "lab"
        (self.lab / "inbox" / "coder").mkdir(parents=True)
        (self.lab / ".codex-roster.json").write_text(json.dumps({"coder": THREAD}))
        self.jobs = root / "claude-config" / "jobs"
        self.jobs.mkdir(parents=True)
        self.stub = root / "codex"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("CLAUDE_", "CODEX_", "LAB_", "SLURM_"))}
        self.env.update(LAB_EXPERIMENTAL_HOST="1", LAB_HOME=str(self.lab), CLAUDE_CONFIG_DIR=str(root / "claude-config"),
                        LAB_HOST_CODEX="1", LAB_CODEX_HOST_BIN=str(self.stub))
        self.daemon("running", "0.174.0", "0.174.0")
        self.host(os.uname().nodename)

    def daemon(self, status, cli, server):
        reply = json.dumps(dict(status=status, cliVersion=cli, appServerVersion=server))
        self.stub.write_text(f"#!/bin/sh\necho '{reply}'\n")
        self.stub.chmod(0o700)

    def host(self, node):
        (self.lab / "host.json").write_text(json.dumps(dict(job=JOB, node=node)))

    def mail(self, hours_old):
        path = self.lab / "inbox" / "coder" / f"mail-{hours_old}h.md"
        path.write_text("---\nfrom: technician\n---\nbody\n")
        stamp = time.time() - hours_old * 3600
        os.utime(path, (stamp, stamp))
        return path.name

    def check(self):
        out = subprocess.run([str(CHECK)], env=self.env, capture_output=True, text=True,
                             timeout=60, check=True).stdout
        section = out.split("Codex host daemon:")[1].split("\n\n")[0] if "Codex host daemon:" in out else ""
        return section, out.split("HEURISTIC_FLAGS:")[1]

    def test_running_daemon_is_quiet(self):
        section, flags = self.check()
        self.assertIn("running", section)
        self.assertNotIn("Codex", flags)

    def test_stopped_daemon_on_the_host_is_flagged(self):
        self.daemon("stopped", "0.174.0", None)
        _, flags = self.check()
        self.assertIn("Codex daemon: expected on host", flags)

    def test_cli_failure_reports_the_probe_exit_code(self):
        self.stub.write_text("#!/bin/sh\nexit 127\n")
        _, flags = self.check()
        self.assertIn("probe exited 127", flags)

    def test_version_mismatch_is_reported_not_flagged(self):
        self.daemon("running", "0.173.0", "0.174.0")
        section, flags = self.check()
        self.assertIn("version mismatch", section)
        self.assertNotIn("Codex daemon", flags)

    def test_old_undispatched_mail_is_flagged_until_this_host_job_wakes_it(self):
        name = self.mail(5)
        _, flags = self.check()
        self.assertIn("Codex dispatch: mail for 'coder'", flags)
        (self.lab / ".codex-wakes").mkdir()
        (self.lab / ".codex-wakes" / "coder").write_text(json.dumps(dict(job=JOB, thread=THREAD, files=[name])))
        _, flags = self.check()
        self.assertNotIn("Codex dispatch", flags)

    def test_a_previous_host_jobs_dispatch_does_not_count(self):
        name = self.mail(5)
        (self.lab / ".codex-wakes").mkdir()
        (self.lab / ".codex-wakes" / "coder").write_text(json.dumps(dict(job="1111", thread=THREAD, files=[name])))
        _, flags = self.check()
        self.assertIn("Codex dispatch", flags)

    def test_fresh_mail_is_not_flagged_yet(self):
        self.mail(1)
        section, flags = self.check()
        self.assertIn("not yet dispatched", section)
        self.assertNotIn("Codex dispatch", flags)

    def test_draining_for_rotation_is_quiet(self):
        self.daemon("stopped", "0.174.0", None)
        self.mail(5)
        (self.lab / ".codex-wakes").mkdir()
        (self.lab / ".codex-wakes" / f".paused-{JOB}").touch()
        _, flags = self.check()
        self.assertNotIn("Codex", flags)

    def test_other_node_is_unverifiable_and_never_probes(self):
        self.host("some-other-node")
        self.stub.write_text("#!/bin/sh\nexit 99\n")
        section, flags = self.check()
        self.assertIn("not verifiable from", section)
        self.assertNotIn("Codex daemon", flags)

    def test_name_collision_is_flagged_not_reported_as_dispatch_failure(self):
        job = self.jobs / "abc123"
        job.mkdir()
        (job / "state.json").write_text(json.dumps(dict(name="coder", state="idle")))
        self.mail(5)
        _, flags = self.check()
        self.assertIn("collides with a Claude session name", flags)
        self.assertNotIn("Codex dispatch", flags)

    def test_section_absent_when_codex_is_not_used(self):
        (self.lab / ".codex-roster.json").write_text("{}")
        self.env["LAB_HOST_CODEX"] = "0"
        section, _ = self.check()
        self.assertEqual(section, "")


if __name__ == "__main__":
    unittest.main()
