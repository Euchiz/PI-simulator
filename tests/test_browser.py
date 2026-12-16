"""Disposable lab and real loopback server. No live display, scheduler or lab."""
import concurrent.futures
import http.client
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

BIN = Path(__file__).resolve().parents[1]/"bin"
sys.path.insert(0, str(BIN))
import lab_browser
import lab_desktop


class Presence(unittest.TestCase):
    def test_refuse_forwarded_missing_locked_and_unattended(self):
        with patch.dict(os.environ, {}, clear=True), patch("lab_desktop.subprocess.run") as run:
            for display in ("", "localhost:10.0", "node:0"):
                os.environ["DISPLAY"] = display
                with self.assertRaisesRegex(ValueError, "refused"):
                    lab_desktop.confirm()
            run.assert_not_called()
            os.environ.update(DISPLAY=":3", XDG_SESSION_ID="33")
            with patch("lab_desktop.shutil.which", return_value="/test/launcher"):
                for hint in ("Active=no", "LockedHint=yes", "State=closing"):
                    run.return_value = subprocess.CompletedProcess([],0,hint)
                    with self.assertRaisesRegex(ValueError, "refused"):
                        lab_desktop.confirm()
                del os.environ["XDG_SESSION_ID"]
                run.return_value = subprocess.CompletedProcess([],1)
                with self.assertRaisesRegex(ValueError, "approval"):
                    lab_desktop.confirm()
                run.side_effect = subprocess.TimeoutExpired([], 32)
                with self.assertRaisesRegex(ValueError, "approval"):
                    lab_desktop.confirm()

    def test_session_deadlines_are_independent_of_polling(self):
        s = lab_browser.Sessions()
        with patch("lab_browser.time.monotonic",return_value=100) as clock:
            code = s.issue()
            clock.return_value += lab_browser.CODE_SECONDS
            self.assertIsNone(s.login(code))
            self.assertFalse(s.active())
            a, b = ["Bearer " + s.login(s.issue())["token"] for _ in range(2)]
            clock.return_value += lab_browser.IDLE_SECONDS - 1
            self.assertTrue(s.check(a))
            self.assertTrue(s.check(b, "/api/activity"))
            clock.return_value += 1
            self.assertFalse(s.check(a))
            self.assertTrue(s.check(b))
            self.assertTrue(s.check(b, "/api/logout"))
            self.assertFalse(s.active())

    def test_expiry_removes_unused_desktop_files(self):
        with tempfile.TemporaryDirectory() as temp, patch("lab_browser.time.monotonic",return_value=100) as clock:
            sessions = lab_browser.Sessions()
            path = Path(temp)/"sample.sock"
            with self.assertRaisesRegex(ValueError, "Unknown browser view"):
                sessions.desktop(path,"127.0.0.1:9000","//invalid")
            uri = sessions.desktop(path,"127.0.0.1:9000","/")
            file = Path(urlsplit(uri).path)
            self.assertTrue(file.is_file())
            ticket = re.search(r'name="ticket" value="([^"]+)"',file.read_text())[1]
            clock.return_value += lab_browser.CODE_SECONDS
            self.assertFalse(sessions.active())
            self.assertFalse(file.exists())
            self.assertIsNone(sessions.exchange(ticket))


class Browser(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = dict(HOME=tmp.name, LAB_HOME=tmp.name, LAB_FROM="sample",
                        LANG="C.UTF-8", PATH=f"{tmp.name}:{Path(sys.executable).parent}:/usr/bin:/bin",
                        PYTHONDONTWRITEBYTECODE="1")
        self.lab("init")
        for name, body in (("zenity", 'exit 0'), ("xdg-open", 'echo "$@" > "$HOME/opened"'),
                           ("squeue", 'touch "$HOME/unexpected"')):
            stub = self.home/name
            stub.write_text("#!/bin/sh\n"+body+"\n")
            stub.chmod(0o700)
        self.path = lab_browser.control_path(self.home)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        if self.path.exists():
            self.lab("portal", "stop")
            self.wait_stopped()
        lab_browser.clear_launches(self.path)
        for f in (self.path, self.path.with_suffix(".lock")):
            f.unlink(missing_ok=True)
        self.assertFalse((self.home/"unexpected").exists())

    def lab(self,*args):
        return subprocess.check_output([BIN/"lab",*args],env=self.env,text=True,timeout=15)

    def wait_stopped(self, timeout=5):
        end = time.monotonic()+timeout
        while self.path.exists() and time.monotonic()<end:
            time.sleep(.02)
        self.assertFalse(self.path.exists())

    def start(self, *args, first=True):
        browser = "--browser" in args
        opened = self.home/"opened"
        if browser:
            opened.unlink(missing_ok=True)
        master,slave = pty.openpty()
        proc = subprocess.Popen([BIN/"lab","portal",*args],stdin=slave,stdout=slave,stderr=slave,env=self.env)
        os.close(slave)
        def close():
            nonlocal master
            if proc.poll() is None:
                proc.terminate()
                proc.wait(5)
            if master is not None:
                os.close(master)
                master = None
        self.addCleanup(close)
        buf = bytearray()
        end = time.monotonic()+10
        while time.monotonic()<end and select.select([master],[],[],3)[0]:
            try:
                buf.extend(os.read(master,4096))
            except OSError:
                break
            suffix = rb"Opening a signed-in tab" if browser else rb"One-time code .*?  (\S+)\s"
            match = re.search(rb"http://(127\.0\.0\.1:\d+)(/\S*)\s+" + suffix, buf)
            if match:
                host,route = [x.decode() for x in match.groups()[:2]]
                if first:
                    self.host = host
                else:
                    self.assertEqual(host,self.host)
                if first and "--foreground" in args:
                    self.assertIsNone(proc.poll())
                    self.server = proc
                else:
                    self.assertEqual(proc.wait(5),0)
                    close()  # Close the launching terminal before using any ticket or code.
                if not browser:
                    return match[3].decode()
                for _ in range(100):
                    if opened.exists() and opened.stat().st_size:
                        break
                    time.sleep(.02)
                uri = opened.read_text().strip()
                file = Path(urlsplit(uri).path)
                self.assertEqual(uri,file.as_uri())
                self.assertEqual(file.parent,self.path.parent)
                self.assertEqual(file.stat().st_mode & 0o777,0o600)
                self.assertNotIn(b"One-time code",buf)
                self.assertNotIn(uri.encode(),buf)
                self.assertEqual(urlsplit(uri).query,"")
                self.assertEqual(urlsplit(uri).fragment,"")
                self.assertIn(f'action="http://{host}/desktop"',file.read_text())
                self.assertNotIn(b"ticket=",buf)
                return file
        self.fail("Portal failed to start: " + bytes(buf).decode().split("One-time code")[0])

    def request(self,path,token="",data=None,status=200,**extra):
        conn = http.client.HTTPConnection(self.host, timeout=8)
        headers = {}
        if token:
            headers["Authorization"] = "Bearer " + token
        if data is not None:
            headers.update({"Content-Type":"application/json","Origin":"http://"+self.host})
        try:
            body = json.dumps(data) if isinstance(data,dict) else data
            conn.request("POST" if data is not None else "GET",path,body,{**headers,**extra})
            r = conn.getresponse()
            content = r.read()
            self.assertIn(r.status,status if isinstance(status,tuple) else (status,),(path,content[:120]))
            self.assertEqual(r.headers.get("Cache-Control"),"no-store")
            self.assertNotIn("Set-Cookie",r.headers)
            if isinstance(status,tuple):
                return r.status
            return json.loads(content) if r.headers.get_content_type()=="application/json" else content
        finally:
            conn.close()

    def login(self,code):
        return self.request("/api/login",data={"code":code})["token"]

    def redeem(self, file, route):
        ticket = re.search(r'name="ticket" value="([^"]+)"',file.read_text())[1]
        data = ("ticket="+ticket).encode()
        headers = {"Content-Type":"application/x-www-form-urlencoded","Origin":"null",
                   "Sec-Fetch-Mode":"navigate","Sec-Fetch-Dest":"document"}
        self.request("/api/login",data={"code":ticket},status=401)
        self.request("/api/login",data={"code":ticket},Origin="null",status=403)
        for key, value in (("Origin","http://example.invalid"),("Sec-Fetch-Mode","cors"),
                           ("Sec-Fetch-Dest","iframe"),("Host","example.invalid")):
            self.request("/desktop",data=data,status=403,**{**headers,key:value})
        html = self.request("/desktop",data=data,**headers)
        self.assertFalse(file.exists())
        self.assertIn(b'class="locked signing-in"',html)
        self.assertNotIn(ticket.encode(),html)
        self.assertIn(f'data-route="{route}"'.encode(),html)
        self.request("/desktop",data=data,status=401,**headers)
        code = re.search(rb'name="lab-launch" content="([^"]+)"',html)[1].decode()
        self.assertNotIn(code.encode(),self.request("/"))
        token = self.login(code)
        self.request("/api/login",data={"code":code},status=401)
        return token

    def test_explicit_desktop_and_single_instance(self):
        for mode in ("--browser","--serve"):
            p = subprocess.run([BIN/"lab","portal",mode],stdin=subprocess.DEVNULL,env=self.env,capture_output=True)
            self.assertNotEqual(p.returncode,0)
            self.assertNotIn(b"One-time code",p.stdout)
        self.assertFalse(self.path.exists())
        self.env["DISPLAY"]=":33"
        file = self.start("supply","--browser","--orders")
        a = self.redeem(file, "/supply?scope=orders")
        other = self.start("jobs","--browser",first=False)
        self.assertNotEqual(file,other)
        c = self.redeem(other, "/queue")
        self.assertNotEqual(a,c)
        self.assertEqual(self.path.stat().st_mode & 0o077,0)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777,0o700)
        self.assertIn("running",self.lab("portal","status"))
        b = self.login(self.start("--serve",first=False))
        self.assertNotEqual(a,b)
        self.request("/api/logout",a,{})
        self.request("/api/session",a,status=401)
        self.request("/api/session",b)
        self.request("/api/session",c)
        unused = self.start("--browser",first=False)
        self.assertIn("Stopped",self.lab("portal","stop"))
        self.wait_stopped()
        self.assertIn("stopped",self.lab("portal","status"))
        self.assertFalse(unused.exists())
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1",int(self.host.split(":")[1])),timeout=1)

    def test_unclean_exit_and_lab_isolation(self):
        token = self.login(self.start("--serve","--foreground"))
        self.env["DISPLAY"]=":33"
        file = self.start("--browser",first=False)
        other = self.home/"other"
        other.mkdir()
        self.assertIn("stopped",lab_browser.status(other))
        self.server.kill()
        self.server.wait(5)
        self.assertIn("stopped",self.lab("portal","status"))
        code = self.start("--serve")
        self.assertFalse(file.exists())
        self.request("/api/session",token,status=401)
        self.request("/api/session",self.login(code))
        self.lab("portal","stop")
        self.wait_stopped()

    def test_foreground_requires_a_browser_mode(self):
        for args in [(), ("--plain",), ("status",), ("stop",)]:
            result = subprocess.run([BIN/"lab","portal",*args,"--foreground"],
                                    env=self.env,capture_output=True)
            self.assertIn(b"--foreground requires",result.stderr)

    def test_cancelled_or_failed_desktop_open_leaves_no_server(self):
        self.env["DISPLAY"]=":33"
        for confirmation in (1,0):
            (self.home/"zenity").write_text(f"#!/bin/sh\nexit {confirmation}\n")
            (self.home/"xdg-open").write_text("#!/missing/browser-launcher\n")
            master,slave = pty.openpty()
            try:
                result = subprocess.run([BIN/"lab","portal","--browser"],env=self.env,
                                        stdin=slave,stdout=slave,stderr=slave,timeout=5)
                self.assertNotEqual(result.returncode,0)
            finally:
                os.close(master)
                os.close(slave)
            self.wait_stopped()
            self.assertFalse(list(self.path.parent.glob(self.path.stem+"-open-*.html")))
            self.assertEqual(self.path.with_suffix(".lock").exists(),confirmation==0)

    def test_background_desktop_stops_on_lock(self):
        self.env.update(DISPLAY=":33",XDG_SESSION_ID="test")
        loginctl = self.home/"loginctl"
        loginctl.write_text('#!/bin/sh\nif test -f "$HOME/locked"; then echo LockedHint=yes; else echo Active=yes; fi\n')
        loginctl.chmod(0o700)
        token = self.redeem(self.start("--browser"), "/")
        self.request("/api/session",token)
        (self.home/"locked").touch()
        self.wait_stopped(timeout=15)
        self.assertIn("stopped",self.lab("portal","status"))

    def test_foreground_server_stops_with_interrupt(self):
        self.env["DISPLAY"]=":33"
        file = self.start("--browser","--foreground")
        self.request("/api/session",self.redeem(file, "/"))
        self.server.send_signal(signal.SIGINT)
        self.assertEqual(self.server.wait(5),130)
        self.wait_stopped()

    def test_api_and_access(self):
        self.lab("decision","Synthetic reminder")
        code=self.start("--serve")
        self.assertFalse((self.home/"opened").exists())
        html=self.request("/")
        self.assertNotIn(code.encode(),html)
        self.assertNotIn(b"Synthetic reminder",html)
        self.request("/api/decisions",status=401)
        self.request("/api/login",data={"code":code},Origin="http://example.invalid",status=403)
        self.request("/",Host="example.invalid",status=403)
        token=self.login(code)
        self.request("/api/login",data={"code":code},status=401)
        self.request("/supply.db",token,status=404)
        self.request("/api/tasks",token,{"action":"new task"},status=400)
        for view in ("overview","calendar","agents","data","knowledge","queue","bookshelf","tasks"):
            self.assertTrue(self.request("/api/views/"+view,token))
        entry=self.request("/api/decisions",token)["requests"][0]
        self.request("/api/decisions/"+entry["id"],token,{},Origin="null",status=403)
        self.request("/api/decisions/"+entry["id"],token,{})
        self.assertFalse(json.loads(self.lab("decision","--list","--json")))
        self.request("/api/tasks",token,dict(action="new task",title="Draft",desc="Review"))
        for action in ("take","release","take","finish"):
            self.request("/api/tasks",token,dict(action=action,id="1"))
        self.assertIn("done",self.lab("task","list","--all"))
        self.assertFalse((self.home/"portal.json").exists())

    def test_shared_stock_replay_and_conflicting_writes(self):
        a = self.login(self.start("--serve"))
        b = self.login(self.start("--serve",first=False))
        def save(token, action, status=200, **fields):
            data=dict(action=action,operation=str(uuid4()))
            data.update(fields)
            return self.request("/api/supply",token,data,status)
        plan=dict(newItem=True,name="Labels",unit="boxes",amount="2.5",operation=str(uuid4()))
        saved=save(a,"plan",**plan)
        self.assertEqual(saved,save(a,"plan",**plan))
        order=saved["item"]["orders"][0]["id"]
        save(a,"ordered",orderId=order,expectedRevision=1)
        save(b,"cancel-order",409,orderId=order,expectedRevision=1)
        item=save(b,"receive",orderId=order,expectedRevision=2,location="Shelf")["item"]
        self.assertEqual(item["lots"][0]["balance"],2500)
        fields=dict(itemId=item["id"],lotId=order,amount="0.25")
        save(a,"use",400,**fields)
        def use(t):
            return save(t,"use",(200,409),expectedRevision=3,**fields)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(use,[a,b]),[200,409])
        self.assertEqual(json.loads(self.lab("supply","list","--json"))["items"][0]["total"],2.25)
        self.assertEqual(len(self.request("/api/supply/history/"+item["id"],a)),4)
        self.request("/api/logout",a,{})
        self.request("/api/logout",b,{})
        self.wait_stopped()


if __name__ == "__main__":
    unittest.main()
