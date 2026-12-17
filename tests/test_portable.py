"""Exercise the shipped bootstrap with synthetic homes. Never contact a real service."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
THREAD = "12345678-1234-4234-9234-123456789123"


class Portable(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="lab test ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "user"
        self.home.mkdir()
        self.data = self.home / "lab"
        self.entry = self.home / ".local/bin/lab"
        self.code = self.home/".local/share/pi-simulator"
        self.tools = self.root / "cli"
        self.tools.mkdir()
        for runtime in ("codex", "claude"):
            tool = self.tools / runtime
            tool.write_text('#!/bin/sh\nexit 42\n')
            tool.chmod(0o700)
        self.env = dict(HOME=str(self.home), PATH=f"{self.entry.parent}:{self.tools}:{Path(sys.executable).parent}:/bin:/usr/bin",
                        LANG="C.UTF-8", PYTHONDONTWRITEBYTECODE="1")

    def invoke(self, *args, ok=True, **env):
        r = subprocess.run(args, env={**self.env, **env}, text=True, cwd=self.root,
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=20)
        self.assertEqual(r.returncode == 0, ok, (args,r.stdout,r.stderr))
        return r.stdout + r.stderr

    def lab(self, *args, **env):
        return self.invoke("lab", *args, **env)

    def install(self, *args, **env):
        return self.invoke(ROOT/"install.sh", *args, **env)

    def test_preflight_install_reinstall_doctor(self):
        self.install("--check")
        self.assertFalse(list(self.home.iterdir()))
        self.install("--runtime", "codex")
        self.assertEqual(self.data.stat().st_mode & 0o777, 0o700)
        self.assertFalse((self.home/".claude").exists())
        for name in ("lab-use","lab-setup","lab-install"):
            self.assertTrue((self.home/".agents/skills"/name/"SKILL.md").is_file())
        self.assertTrue(json.loads(self.lab("doctor","--json"))["ok"])
        self.lab("register","--codex","first", CODEX_THREAD_ID=THREAD)
        config = self.data/"lab.env"
        saved = config.read_text()+"\n# keep settings\n"
        config.write_text(saved)
        self.lab("install")
        self.assertEqual(config.read_text(),saved)
        self.assertEqual(self.lab("name",CODEX_THREAD_ID=THREAD).strip(),"first")
        (self.data/"calendar.db").unlink()
        self.assertFalse(json.loads(self.lab("doctor","--json",ok=False))["ok"])
        self.assertFalse((self.data/"calendar.db").exists())

    def test_missing_slurm_leaves_no_partial_install(self):
        stubs = self.root / "only-local"
        stubs.mkdir()
        import shutil
        for tool in ("env", "bash", "dirname", "python3", "flock"):
            (stubs/tool).symlink_to(shutil.which(tool))
        self.assertIn("Load Slurm", self.install("--profile", "slurm", ok=False, PATH=str(stubs)))
        self.assertFalse(self.entry.exists())
        self.assertFalse(self.data.exists())

    def test_existing_data_or_commands_are_preserved(self):
        self.entry.parent.mkdir(parents=True)
        self.entry.write_text("unrelated command")
        self.install(ok=False)
        self.assertFalse(self.data.exists())
        self.assertEqual(self.entry.read_text(),"unrelated command")
        self.entry.unlink()
        self.data.mkdir(mode=0o700)
        (self.data/"old").touch()
        self.install(ok=False)
        self.assertFalse(self.entry.exists())
        self.assertEqual(list(self.data.iterdir()),[self.data/"old"])

    def test_existing_skill_is_preserved(self):
        skill = self.home/".agents/skills/lab-use"
        skill.mkdir(parents=True)
        (skill/"SKILL.md").write_text("personal")
        self.install(ok=False)
        self.assertEqual((skill/"SKILL.md").read_text(),"personal")
        self.assertFalse(self.data.exists())

    def test_two_homes_and_explicit_enrollment(self):
        self.install()
        jobs = self.home/".claude/jobs"
        for job in ("one","other"):
            (jobs/job).mkdir(parents=True)
            (jobs/job/"state.json").write_text(json.dumps({"name":job}))
        self.assertEqual(self.lab("roster","portal-json").strip(),"[]")
        self.lab("name", CLAUDE_JOB_DIR=str(jobs/"other"), ok=False)
        self.lab("register","wrong",CLAUDE_JOB_DIR=str(jobs/"one"),ok=False)
        self.lab("register","one",CLAUDE_JOB_DIR=str(jobs/"one"))
        self.lab("register","--codex","one",CODEX_THREAD_ID=THREAD,ok=False)
        self.lab("register","--codex","two",CODEX_THREAD_ID=THREAD)
        self.assertEqual({r["id"] for r in json.loads(self.lab("roster","portal-json"))},{"one","two"})
        self.assertFalse((self.home/".claude/settings.json").exists())
        mock = self.entry.parent / "claude"
        mock.write_text("""#!/bin/sh
echo '[{"id":"one"},{"id":"other"}]'
""")
        mock.chmod(0o700)
        refresh = self.lab("refresh", "--all", "--dry-run")
        self.assertIn("one (one)", refresh)
        self.assertNotIn("other", refresh)
        other = self.root/"second"
        other.mkdir()
        second = dict(HOME=str(other), PATH=str(other/".local/bin")+":"+self.env["PATH"].split(":",1)[1])
        self.install("--runtime","claude",**second)
        self.assertEqual(self.lab("roster","portal-json",**second).strip(),"[]")
        self.lab("who", LAB_HOME=str(self.data), ok=False, **second)

    def test_portable_hooks_preserve_project(self):
        home = self.home/"custom home"
        self.install("--home",home)
        project = self.root/"example's project"
        (project/".codex").mkdir(parents=True)
        hooks = project/".codex/hooks.json"
        hooks.write_text('{"hooks":{"SessionStart":[{"hooks":[{"command":"echo hello"}]}]},"extra":42}')
        for runtime in ("codex","claude"):
            for _ in range(2):
                self.lab("configure","--hooks",runtime,"--project",project)
        data = json.loads(hooks.read_text())
        self.assertEqual(data["extra"],42)
        entries = data["hooks"]["SessionStart"]
        self.assertEqual(len(entries),2)
        self.assertEqual(entries[0]["hooks"][0]["command"],"echo hello")
        command = entries[1]["hooks"][0]["command"]
        self.assertEqual(command,json.loads((project/".claude/settings.json").read_text())["hooks"]["SessionStart"][0]["hooks"][0]["command"])
        self.assertIn("lab-use", self.invoke("bash","-c",command))
        self.lab("configure","--hooks","codex","--project",project,"--remove")
        after = json.loads(hooks.read_text())
        self.assertEqual(after["hooks"]["SessionStart"],entries[:1])
        self.assertEqual(after["extra"],42)
        self.lab("uninstall","--yes")
        self.assertEqual(self.invoke("bash","-c",command),"")
        self.assertFalse(self.data.exists())
        self.assertFalse((home/"portal.json").exists())

    def test_antigravity_is_explicit_and_skills_only(self):
        args = ("--runtime", "antigravity")
        self.assertIn("skills only", self.install(*args, "--check"))
        self.install(*args, ok=False)
        for value in ("", "relative"):
            self.assertIn("absolute", self.install(*args, "--skills-dir", value, ok=False))
        self.assertFalse(list(self.home.iterdir()))
        dest = self.home / "custom skills"
        self.install(*args, "--skills-dir", dest, "--check")
        self.assertFalse(dest.exists())
        for _ in range(2):
            self.install(*args, "--skills-dir", dest)
        self.assertEqual(set(self.home.iterdir()), {dest})
        for name in ("lab-install","lab-use","lab-setup"):
            self.assertEqual((dest/name).resolve(), ROOT/"skills"/name)
        dest = self.home / "managed skills"
        self.install("--runtime","both")
        config = (self.data/"lab.env").read_bytes()
        self.install(*args, "--skills-dir", dest)
        self.assertEqual((dest/"lab-use").resolve(), self.code/"skills/lab-use")
        self.assertEqual((self.data/"lab.env").read_bytes(), config)
        self.assertIn("skill links only", self.lab("register", "--antigravity", "test", ok=False))
        self.lab("configure","--hooks","antigravity","--project",self.root,ok=False)
        self.assertFalse((self.root/".claude").exists())
        self.assertFalse((self.root/".codex").exists())

    def test_antigravity_conflict_preserves_user_skills(self):
        dest = self.home / "custom"
        (dest/"lab-use").mkdir(parents=True)
        self.install("--runtime","antigravity","--skills-dir",dest,ok=False)
        self.assertEqual(list(dest.iterdir()),[dest/"lab-use"])

    def test_packaged_host_actions_stay_disabled_even_with_legacy_flags(self):
        for name in ("squeue","sbatch","srun","scancel","tmux","codex","claude"):
            exe = self.tools/name
            exe.write_text('#!/bin/bash\ntouch "$HOME/attempted"\nexit 42\n')
            exe.chmod(0o700)
        self.assertIn("Local mode", self.install())
        config = self.data/"lab.env"
        with config.open("a") as f:
            f.write("LAB_HOST_CODEX=1\nLAB_EXPERIMENTAL_HOST=1\n")
        self.assertIn("Local mode", self.lab("node","status"))
        for name in ("bin/lab-node","bin/lab-migrate","examples/codex-lab-host.sh"):
            self.assertFalse((self.code/name).exists())
        for args in (("node","enter"),("node","attach"),("node","start"),("node","rotate"),
                     ("node","stop"),("node","_run"),("node","_register"),("migrate","depart"),
                     ("migrate","move"),("roster","dispatch-codex")):
            with self.subTest(args=args):
                self.assertIn("disabled",self.lab(*args,ok=False,LAB_EXPERIMENTAL_HOST="1"))
        self.assertFalse((self.home/"attempted").exists())
        self.assertFalse((self.data/"host.json").exists())

    def test_optional_slurm_preflight_does_not_submit_jobs(self):
        self.entry.parent.mkdir(parents=True)
        for cmd in ("sbatch","squeue","srun"):
            file = self.entry.parent/cmd
            file.write_text('#!/bin/bash\ntouch "$HOME/side-effect"\n')
            file.chmod(0o700)
        self.install("--profile","slurm")
        self.assertNotIn("\nLAB_HOST_PARTITION=", (self.data/"lab.env").read_text())
        self.assertFalse((self.home/"side-effect").exists())

    def test_terminal_by_default_and_no_hosting_materials(self):
        self.install()
        self.assertIn("Terminal portal ready",self.lab("portal","status"))
        self.assertIn("interactive terminal",self.lab("portal",ok=False))
        self.lab("portal","sync","--once",ok=False)
        self.lab("portal","setup","https://site.invalid",ok=False)
        for file in ("supply.db","decision-requests.db"):
            self.assertTrue((self.data/file).is_file())
        for file in ("portal.json","supply-outbox.db",".portal"):
            self.assertFalse((self.data/file).exists())
        for file in ("portal","bin/lab-portal-sync","skills/lab-site"):
            self.assertFalse((self.code/file).exists())
        self.lab("decision","Question?",ok=False)
        self.lab("register","--codex","reader",CODEX_THREAD_ID=THREAD)
        self.lab("decision","Question?",CODEX_THREAD_ID=THREAD)
        self.assertIn("Question?",self.lab("portal","--plain"))
        self.assertFalse((self.data/"portal.json").exists())
