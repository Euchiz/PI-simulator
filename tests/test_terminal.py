"""Exercise the terminal as a real tty, including confirmation and cancellation."""
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unittest

BIN = Path(__file__).resolve().parents[1]/"bin"
sys.path.insert(0,str(BIN))
from lab_dashboard import clean, plot, tree


class Terminal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = dict(HOME=tmp.name,LAB_HOME=tmp.name,LAB_FROM="sample",TERM="xterm-256color",
                        LANG="C.UTF-8",PATH=f"{tmp.name}:{Path(sys.executable).parent}:/usr/bin:/bin",
                        PYTHONDONTWRITEBYTECODE="1")
        self.lab("init")

    def lab(self,*args):
        return subprocess.check_output([BIN/"lab",*args],env=self.env,text=True,timeout=15)

    def play(self,view,keys,width=80):
        master,slave = pty.openpty()
        fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack("HHHH",24,width,0,0))
        proc = subprocess.Popen([BIN/"lab","portal",view],stdin=slave,stdout=slave,stderr=slave,env=self.env)
        os.close(slave)
        buf = bytearray()
        try:
            end = time.monotonic()+12
            sent = False
            while time.monotonic()<end:
                if select.select([master],[],[],0.2)[0]:
                    try:
                        chunk = os.read(master,8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    buf.extend(chunk)
                if not sent and b"REFRESHED" in buf:
                    os.write(master,keys)
                    sent = True
            self.assertEqual(proc.wait(timeout=2),0,bytes(buf[-512:]))
            self.assertTrue(sent)
            return bytes(buf)
        finally:
            os.close(master)
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_terminal_keyboard_stock_decisions_and_tasks(self):
        self.lab("supply","plan","--name","Labels","--qty","2.25","--unit","sheets")
        self.play("supply",b"obqq")  # cancel review
        self.assertEqual(json.loads(self.lab("supply","orders","--json"))["orders"][0]["status"],"planned")
        self.play("supply",b"obsvShelf\rA\r\rssq",110)
        self.assertEqual(json.loads(self.lab("supply","list","--json"))["items"][0]["total"],2.25)
        self.play("supply",b"u0.25\rsq")
        self.assertEqual(json.loads(self.lab("supply","list","--json"))["items"][0]["total"],2)
        self.lab("decision","Review layout?")
        self.play("overview",b"dsq")
        self.assertEqual(json.loads(self.lab("decision","--list","--json")),[])
        self.play("tasks",b"nReview\rRead report\rhigh\rstsf\rsq")
        self.assertIn("done",self.lab("task","list","--all"))

    def test_plain_and_keyboard_views_without_network(self):
        for name in ("squeue","codex","claude","curl","wget"):
            path=self.home/name
            path.write_text('#!/bin/sh\ntouch "$HOME/unexpected"\nexit 1\n')
            path.chmod(0o700)
        for view in ("overview","agents","jobs","calendar","data","knowledge","bookshelf","tasks","supply","decisions"):
            self.assertTrue(self.lab("portal",view,"--plain"))
        self.play("overview",b"2345678901q",112)
        self.assertFalse((self.home/"unexpected").exists())
        self.assertFalse((self.home/"portal.json").exists())

    def test_direct_collectors_only_show_registered_agents(self):
        job = self.home/".claude/jobs/synthetic"
        job.mkdir(parents=True)
        (job/"state.json").write_text('{"name":"unrelated"}')
        src = ("import sys;sys.path.insert(0,sys.argv[1]);from pathlib import Path;"
               "from lab_portal_feeds import agents;print(agents(Path.home()))")
        result = subprocess.check_output([sys.executable,"-I","-c",src,BIN],env=self.env,text=True)
        self.assertEqual(result.strip(),"[]")
        self.assertNotIn("unrelated",self.lab("portal","agents","--plain"))

    def test_slurm_uses_current_account_only(self):
        path=self.home/"squeue"
        path.write_text('#!/bin/bash\n[[ "$*" == *"--local --me"* ]] || exit 1\n'
                        'printf "42\\037RUNNING\\0371\\0379\\037None\\037cpu\\03742\\0370\\037lab-agent:reader\\037sample\\n"\n')
        path.chmod(0o700)
        with (self.home/"lab.env").open("a") as f:
            f.write("LAB_PROFILE=slurm\n")
        report=self.lab("portal","jobs","--plain")
        self.assertIn("reader",report)
        self.assertIn("1 run",report)
        self.assertIn("cpu",report)

    def test_fold_tree_and_terminal_escape_filter(self):
        records=[dict(id=n,parent=p,kind=k,status="open",title=n,review="") for n,p,k in
                 [("1","","aim"),("1.10","1","aim"),("1.2","1","aim"),("C","1.2","claim")]]
        self.assertEqual([r.data["id"] for r in tree(records,set())],["1","1.2","C","1.10"])
        self.assertEqual(len(tree(records,{"1"})),1)
        self.assertNotIn("\x1b",clean("\x1b[2J"))
        self.assertEqual(len(plot([dict(partition="one",state="RUNNING"),dict(partition="two",state="PENDING")])),2)
