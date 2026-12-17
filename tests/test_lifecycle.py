"""Exercise upgrades, rollback and software-only removal with a synthetic prior release."""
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


class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="pi user's ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root/"owner"
        self.home.mkdir()
        self.data = self.home/"my lab"
        self.bin = self.home/"my bin"
        self.bin.mkdir()
        self.entry = self.bin/"lab"
        self.code = self.home/".local/share/pi-simulator"
        self.link = self.home/".agents/skills/lab-use"
        self.env = dict(HOME=str(self.home), LANG="C.UTF-8", PYTHONDONTWRITEBYTECODE="1",
                        PATH=f"{self.bin}:{Path(sys.executable).parent}:/bin:/usr/bin")
        for name in ("codex", "claude", "sbatch", "squeue", "srun"):
            path = self.bin/name
            path.write_text('#!/bin/bash\ntouch "$HOME/tried-to-run"\nexit 42\n')
            path.chmod(0o700)
        self.old = self.root/"before"
        manifest = "scripts/release-files.txt"
        for f in (ROOT/manifest).read_text().splitlines():
            (self.old/f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT/f, self.old/f)
        (self.old/"VERSION").write_text("0.0.1\n")
        (self.old/"retired").write_text("obsolete")
        with (self.old/manifest).open("a") as out:
            out.write("retired\n")
        self.call(self.old/"install.sh","--auto","--home",self.data,"--bin-dir",self.bin)
        self.call("lab","register","--codex","reader",CODEX_THREAD_ID="12345678-1234-4234-9234-123456789123")
        (self.data/"inbox/reader/keep.md").write_text("keep")
        with (self.data/"lab.env").open("a") as f:
            f.write("\n# custom\n")
        self.call("lab","supply","add","--name","labels","--qty","3","--unit","rolls","--location","A", LAB_FROM="tester")

    def tearDown(self):
        self.assertFalse((self.home/"tried-to-run").exists())

    def call(self,*args,ok=True,**env):
        result = subprocess.run(args,env={**self.env,**env},cwd=self.root,capture_output=True,
                                text=True,stdin=subprocess.DEVNULL,timeout=40)
        self.assertEqual(result.returncode==0,ok,(args,result.stdout,result.stderr))
        return result.stdout+result.stderr

    def records(self):
        return {str(p.relative_to(self.data)):p.read_bytes() for p in self.data.rglob("*")
                if p.is_file() and p.name!=".pi-install.json"}

    def test_upgrade_remove_reinstall(self):
        data = self.records()
        old = self.data/".pi-install.json"
        before = old.read_bytes()
        self.assertIn("Preflight", self.call("lab","upgrade",ROOT,"--check"))
        self.assertEqual(before,old.read_bytes())
        self.assertTrue((self.code/"retired").exists())
        self.assertIn("Upgrade verified", self.call(ROOT/"install.sh","--upgrade"))
        self.assertNotEqual(before,old.read_bytes())
        self.assertEqual(data,self.records())
        self.assertFalse((self.code/"retired").exists())
        self.assertIn((ROOT/"VERSION").read_text().strip(), self.call("lab","--version"))
        self.assertIn("Already running",self.call("lab","upgrade",ROOT))
        self.assertIn("Preview only", self.call("lab","uninstall"))
        self.assertTrue(self.link.is_symlink())
        self.assertTrue(self.entry.exists())
        (self.home/".bashrc").write_text("personal settings")
        self.call("lab","uninstall","--yes")
        self.assertFalse(self.code.exists())
        self.assertFalse(self.entry.exists())
        self.assertFalse(os.path.lexists(self.link))
        self.assertFalse(os.path.lexists(self.home/".claude/skills/lab-install"))
        self.assertEqual((self.home/".bashrc").read_text(),"personal settings")
        self.assertEqual(data,self.records())
        self.call(ROOT/"install.sh","--auto","--home",self.data)
        self.assertTrue(json.loads(self.call("lab","doctor","--json"))["ok"])
        self.assertEqual(data,self.records())

    def test_failed_validation_restores_old_code_and_marker(self):
        record = self.data/".pi-install.json"
        old = record.read_bytes()
        # Only the new release fails the health check after the directory switch.
        with (self.data/"lab.env").open("a") as settings:
            settings.write('if [[ "$1" == doctor && ! -e "$HOME/.local/share/pi-simulator/retired" ]]; then exit 76; fi\n')
        data = self.records()
        self.assertIn("Previous installation restored",self.call("lab","upgrade",ROOT,ok=False))
        self.assertEqual(data,self.records())
        self.assertEqual(old,record.read_bytes())
        self.assertTrue((self.code/"retired").exists())
        self.assertTrue(json.loads(self.call("lab","doctor","--json"))["ok"])

    def test_browser_lock_blocks_upgrade_and_uninstall(self):
        sys.path.insert(0, str(ROOT/"bin"))
        self.addCleanup(sys.path.pop, 0)
        import lab_browser
        lock = lab_browser.control_path(self.data, create=True).with_suffix(".lock")
        self.addCleanup(lock.unlink, missing_ok=True)
        with lock.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            for args in (("upgrade",ROOT),("uninstall","--yes")):
                self.assertIn("lab portal stop",self.call("lab",*args,ok=False))
        self.assertTrue((self.code/"retired").exists())
        self.assertTrue(self.entry.exists())

    def test_protect_host_custom_files_and_launcher(self):
        for path, text in [(self.data/"host.json","{}"),(self.code/"important","my notes"),
                           (self.code/"README.md","local edits"),(self.entry,"another CLI")]:
            saved = path.read_bytes() if path.exists() else None
            path.write_text(text)
            for action in [("--upgrade",),("--uninstall","--yes")]:
                self.call(ROOT/"install.sh",*action,ok=False)
                self.assertEqual(path.read_text(),text)
                self.assertTrue(self.link.is_symlink())
            if saved is not None:
                path.write_bytes(saved)
            else:
                path.unlink()
        with (self.code.parent/".pi-install.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            self.assertIn("Another lab installation",self.call("lab","uninstall","--yes",ok=False))
            self.assertIn("Another lab installation",self.call("lab","upgrade",ROOT,ok=False))
        self.link.unlink()
        self.link.mkdir()
        (self.link/"personal").touch()
        self.call(ROOT/"install.sh","--uninstall","--yes")
        self.assertTrue((self.link/"personal").exists())
        self.assertTrue((self.data/"supply.db").exists())
