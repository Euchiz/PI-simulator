"""Unattended installer drills using disposable accounts, no services or real identities."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SLURM = ("sbatch", "squeue", "srun")


class AutoInstall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="pi's install ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root/"user"
        self.home.mkdir()
        self.entry = self.home/".local/bin/lab"
        self.data = self.home/"lab"
        self.code = self.home/".local/share/pi-simulator"
        self.tools = self.root/"tools"
        self.tools.mkdir()
        self.env = dict(HOME=str(self.home), LANG="C.UTF-8", PYTHONDONTWRITEBYTECODE="1",
                        PATH=f"{self.entry.parent}:{self.tools}:{Path(sys.executable).parent}:/bin:/usr/bin")
        self.stub("codex")

    def stub(self, *names):
        for name in names:
            exe = self.tools/name
            exe.write_text('#!/bin/sh\ntouch "$HOME/attempted-live-action"\nexit 42\n')
            exe.chmod(0o700)

    def tearDown(self):
        self.assertFalse((self.home/"attempted-live-action").exists())

    def invoke(self, *args, ok=True, **env):
        p = subprocess.run(args, cwd=self.root, env={**self.env, **env}, capture_output=True,
                           timeout=40, stdin=subprocess.DEVNULL, text=True)
        self.assertEqual(p.returncode == 0, ok, (args, p.stdout, p.stderr))
        return p.stdout + p.stderr

    def auto(self, *args, **kw):
        return self.invoke(ROOT/"install.sh", "--auto", *args, **kw)

    def metadata(self):
        return json.loads((self.data/".pi-install.json").read_text())

    def test_download_can_move_and_unlisted_files_stay_out(self):
        self.stub(*SLURM)
        src = self.root/"download"
        for name in (ROOT/"scripts/release-files.txt").read_text().splitlines():
            (src/name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT/name, src/name)
        (src/"lab.env").write_text("private")
        (src/"portal/.openai").mkdir(parents=True)
        (src/"portal/.openai/hosting.json").write_text("{}")
        self.assertIn("Profile slurm | runtime codex", self.invoke(src/"install.sh", "--auto", "--check"))
        self.assertEqual(list(self.home.iterdir()), [])
        # A weak caller drops every flag between checking and installing.
        report = self.invoke(src/"install.sh")
        self.assertIn("READY |", report)
        self.assertEqual(self.metadata()["profile"], "slurm")
        self.assertEqual(self.metadata()["runtime"], "codex")
        self.assertEqual(self.metadata()["source"], str(self.code))
        self.assertFalse((self.code/"lab.env").exists())
        self.assertFalse((self.code/"portal").exists())
        for name in ("web/local.js","web/portal.js","web/index.html","bin/lab_browser.py"):
            self.assertTrue((self.code/name).is_file())
        self.assertFalse((self.code/"web/worker.js").exists())
        self.assertFalse((self.code/"skills/lab-site").exists())
        self.assertFalse((self.home/".claude").exists())
        src.rename(self.root/"moved")
        self.assertTrue(json.loads(self.invoke("lab","doctor","--json"))["ok"])
        self.assertEqual(self.invoke("lab","roster","portal-json").strip(),"[]")
        self.assertIn("disabled", self.invoke("lab","portal","status"))
        self.assertIn("READY |", self.invoke("lab","install","--auto"))
        for name in ("lab-install","lab-use","lab-setup"):
            self.assertEqual((self.home/".agents/skills"/name).resolve(), self.code/"skills"/name)
        self.assertFalse((self.data/"host.json").exists())
        self.assertFalse((self.data/"portal.json").exists())

    def test_queue_reader_is_optional_and_generic_stays_local(self):
        self.stub("squeue")
        self.assertIn("Local mode | Profile slurm", self.auto("--check"))
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertIn("Profile generic", self.auto("--profile","generic"))
        self.stub("claude","srun","sbatch")
        self.assertIn("Profile generic | runtime codex",self.auto())
        self.assertIn("Existing installation",self.auto("--runtime","both",ok=False))

    def test_missing_runtime_wrong_runtime_and_claude_only(self):
        (self.tools/"codex").unlink()
        self.stub("agy")
        self.assertIn("No supported",self.auto(ok=False))
        self.stub("claude")
        self.assertIn("Detected a codex session", self.auto(ok=False, CODEX_THREAD_ID="sample"))
        self.assertIn("Missing codex", self.auto("--runtime","both",ok=False))
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertIn("Profile generic | runtime claude", self.auto())
        self.assertFalse((self.home/".agents").exists())
        self.assertTrue((self.home/".claude/skills/lab-use/SKILL.md").is_file())

    def test_existing_command_other_directory_and_unusable_parent(self):
        self.stub("lab")
        self.assertIn("Another lab", self.auto(ok=False))
        self.assertEqual(list(self.home.iterdir()), [])
        (self.tools/"lab").unlink()
        blocked = self.home/".agents"
        blocked.write_text("keep")
        for args in (("--check",), ()):
            self.assertIn("writable directory", self.auto(*args, ok=False))
        self.assertEqual(list(self.home.iterdir()), [blocked])
        self.assertEqual(blocked.read_text(), "keep")

    def test_inactive_shell_and_strict_doctor(self):
        path = self.env["PATH"].split(":",1)[1]
        output = self.auto(PATH=path)
        self.assertIn("PATH setup required", output)
        self.assertNotIn("READY |", output)
        self.assertIn("export PATH=", output)
        self.assertTrue(json.loads(self.invoke(self.entry,"doctor","--json"))["ok"])
        (self.tools/"codex").unlink()
        self.stub("lab")
        report = json.loads(self.invoke(self.entry,"doctor","--json",PATH=path,ok=False))
        self.assertFalse(report["ok"])
        self.assertEqual({c["check"] for c in report["checks"] if c["status"]=="error"}, {"codex","PATH"})

    def test_foreign_managed_directory_and_edited_release_preserved(self):
        self.code.mkdir(parents=True,mode=0o700)
        (self.code/"other").write_text("untouched")
        self.auto(ok=False)
        self.assertFalse(self.data.exists())
        self.assertEqual((self.code/"other").read_text(),"untouched")
        self.code.rename(self.home/"unrelated")
        self.auto()
        edited = self.code/"README.md"
        edited.write_text("local change")
        self.assertIn("modified release",self.auto(ok=False))
        self.assertEqual(edited.read_text(),"local change")

    def test_early_and_late_interruptions_resume_without_reset(self):
        # Terminate at two publication boundaries without adding test switches to production.
        script = """
import os, runpy, sys
stage = sys.argv.pop()
m = runpy.run_path(sys.argv[1])
def interrupt(*args):
    os._exit(76)
m['install'].__globals__[stage] = interrupt
sys.argv = ['lab', 'install', '--auto']
m['main']()
"""
        for stage in ("initialize_data","publish_launcher"):
            r = subprocess.run([sys.executable,"-I","-c",script,ROOT/"bin/lab_install.py",stage],
                               env=self.env,cwd=self.root,capture_output=True,timeout=40)
            self.assertEqual(r.returncode,76,(r.stdout,r.stderr))
            self.assertFalse(self.entry.exists())
            self.assertTrue((self.code/".pi-release.json").is_file())
            self.assertFalse((self.code/".pi-ready").exists())
            self.assertEqual(self.data.exists(),stage=="publish_launcher")
        config = self.data/"lab.env"
        original = config.read_bytes()+b"\n# keep settings\n"
        config.write_bytes(original)
        self.assertIn("READY |",self.auto())
        self.assertEqual(config.read_bytes(),original)
        self.assertTrue((self.code/".pi-ready").is_file())
        self.entry.unlink()
        (self.home/".agents/skills/lab-setup").unlink()
        self.assertIn("READY |",self.auto())
        self.assertEqual(config.read_bytes(),original)
        self.assertTrue((self.home/".agents/skills/lab-setup").is_symlink())
        (self.data/"calendar.db").unlink()
        self.auto(ok=False)
        self.assertFalse((self.data/"calendar.db").exists())

    def test_concurrent_installer_cannot_publish(self):
        self.code.parent.mkdir(parents=True)
        with (self.code.parent/".pi-install.lock").open("w") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            self.assertIn("Another lab installation", self.auto(ok=False))
            self.assertFalse(self.code.exists())
            self.assertFalse(self.entry.exists())
            self.assertFalse(self.data.exists())

    def test_no_unintended_lab_home_or_project_changes(self):
        self.stub("claude")
        self.assertIn("runtime both",self.auto(CODEX_THREAD_ID="12345678-1234-4234-9234-123456789123"))
        self.assertEqual(self.invoke("lab","roster","portal-json").strip(),"[]")
        self.assertFalse((self.home/".claude/settings.json").exists())
        self.assertFalse((self.home/".codex/hooks.json").exists())
        self.assertFalse((self.home/".bashrc").exists())
        self.auto("--home",self.home/"other",ok=False)
        self.assertFalse((self.home/"other").exists())
        self.data.rename(self.home/"saved")
        self.assertIn("Restore", self.auto(ok=False))
        self.assertFalse(self.data.exists())
