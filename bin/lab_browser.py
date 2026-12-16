"""Per-node loopback portal with a private control socket and interactive launcher."""
import fcntl
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from pathlib import Path
import secrets
import socket
import sqlite3
import stat
import tempfile
import subprocess
import sys
import threading
import time

import lab_desktop
from lab_web_api import Conflict, Dashboard, VIEWS

WEB = Path(__file__).resolve().parents[1] / "web"
CODE_SECONDS = 90
IDLE_SECONDS = 600
PAGES = {"/", *("/" + name for name in VIEWS)}
ASSETS = ("local.js", "local.css", "portal.css", "visuals.js", "aim-map.js",
          "apps.js", "inventory.js", "portal.js", "tasks.js")


class Sessions:
    def __init__(self):
        self.lock = threading.Lock()
        self.codes = {}
        self.launches = {}
        self.tabs = {}

    def _issue_locked(self, expires):
        code = secrets.token_urlsafe(16)
        self.codes[code] = expires
        return code

    def issue(self):
        with self.lock:
            return self._issue_locked(time.monotonic() + CODE_SECONDS)

    def desktop(self, path, host, route):
        # The server owns every file, even for short-lived repeat launches.
        if route not in PAGES and route != "/supply?scope=orders":
            raise ValueError("Unknown browser view.")
        ticket = secrets.token_urlsafe(32)
        html = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="referrer" content="no-referrer"><title>Opening local lab portal</title>
<p>Opening your local portal… If this page stays open, run lab portal --serve.</p>
<form method="post" action="http://{host}/desktop" autocomplete="off">
<input type="hidden" name="ticket" value="{ticket}"></form>
<script>document.forms[0].submit()</script></html>"""
        with self.lock:
            fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.stem+"-open-", suffix=".html")
            file = Path(name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as out:
                    out.write(html)
                self.launches[ticket] = (time.monotonic() + CODE_SECONDS, file, route)
            except BaseException:
                file.unlink(missing_ok=True)
                raise
            return file.as_uri()

    def exchange(self, ticket):
        # Only a fresh, same-origin login may receive the long-lived tab token.
        with self.lock:
            launch = self.launches.pop(ticket, None)
            if launch:
                expires, file, route = launch
                file.unlink(missing_ok=True)
                if expires > time.monotonic():
                    return self._issue_locked(expires), route

    def login(self, code):
        with self.lock:
            if self.codes.pop(code, 0) > time.monotonic():
                token = secrets.token_urlsafe(32)
                self.tabs["Bearer " + token] = time.monotonic() + IDLE_SECONDS
                return dict(token=token, idle=IDLE_SECONDS)

    def check(self, auth, action=""):
        with self.lock:
            now = time.monotonic()
            if self.tabs.get(auth, 0) <= now:
                return False
            if action == "/api/activity":
                self.tabs[auth] = now + IDLE_SECONDS
            elif action == "/api/logout":
                del self.tabs[auth]
            return True

    def active(self):
        with self.lock:
            for group in (self.codes, self.tabs):
                for key, expires in list(group.items()):
                    if expires <= time.monotonic():
                        del group[key]
            for key, (expires, file, _) in list(self.launches.items()):
                if expires <= time.monotonic():
                    file.unlink(missing_ok=True)
                    del self.launches[key]
            return bool(self.launches or self.codes or self.tabs)


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass  # Never log paths, secrets or data.

    def send_error(self, code, message=None, explain=None):
        self.reply(code, {"error": "Request refused."})

    def reply(self, code, data, mime="application/json"):
        if mime == "application/json":
            data = json.dumps(data).encode("ascii")
        self.send_response_only(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                         "style-src 'self'; connect-src 'self'; img-src 'self' data:; "
                         "frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def read_body(self, limit):
        sizes = self.headers.get_all("Content-Length", [])
        if len(sizes) != 1 or "Transfer-Encoding" in self.headers:
            raise ValueError("Expected a content length.")
        size = int(sizes[0])
        if not 0 <= size <= limit:
            raise ValueError("Invalid request size.")
        return self.rfile.read(size)

    def body(self):
        raw = self.read_body(16384)
        if not raw:
            return {}
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Expected JSON.")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object.")
        return data

    def desktop(self, origins):
        # A file: form has an opaque origin. Restrict this exception to a
        # top-level navigation with a single-use secret. API checks stay intact.
        if (origins != ["null"] or self.headers.get("Sec-Fetch-Mode") != "navigate"
                or self.headers.get("Sec-Fetch-Dest") != "document"
                or self.headers.get_content_type() != "application/x-www-form-urlencoded"):
            return self.send_error(403)
        try:
            match = re.fullmatch(rb"ticket=([A-Za-z0-9_-]{43})", self.read_body(128))
        except ValueError:
            return self.send_error(400)
        result = self.server.sessions.exchange(match[1].decode()) if match else None
        if not result:
            return self.reply(401, b"Launch expired or already used. Run lab portal --browser again.",
                              "text/plain")
        code, route = result
        # Both values are server-generated from a URL-safe alphabet / fixed route list.
        meta = f'<meta name="lab-launch" content="{code}" data-route="{route}">'
        html = self.server.index.replace(b"<head>", b"<head>" + meta.encode(), 1)
        self.reply(200, html.replace(b'class="locked"', b'class="locked signing-in"', 1), "text/html")

    def do_GET(self):
        server = self.server
        post = self.command == "POST"
        origins = self.headers.get_all("Origin", [])
        if self.headers.get_all("Host") != [server.host]:
            return self.send_error(403)
        if post and self.path == "/desktop":
            return self.desktop(origins)
        if (post or origins) and origins != ["http://" + server.host]:
            return self.send_error(403)
        if not post:
            path = self.path.partition("?")[0]
            if path in PAGES:
                return self.reply(200, server.index, "text/html")
            if path in server.assets:
                return self.reply(200, server.assets[path],
                                  "text/css" if path.endswith(".css") else "text/javascript")
        try:
            if post and self.path == "/api/login":
                result = server.sessions.login(self.body().get("code"))
                return self.reply(200, result) if result else self.send_error(401)
            if not server.sessions.check(self.headers.get("Authorization"), self.path if post else ""):
                return self.send_error(401)
            if (post and self.path in ("/api/logout", "/api/activity")) or (
                    not post and self.path == "/api/session"):
                return self.reply(200, {})
            result = server.app.request(self.command, self.path, self.body() if post else {})
            if result is None:
                return self.send_error(404)
            self.reply(200, result)
        except Conflict as exc:
            self.reply(409, {"error": str(exc)})
        except (KeyError, TypeError, OverflowError, RecursionError, UnicodeError, json.JSONDecodeError):
            self.send_error(400)
        except ValueError as exc:
            self.reply(400, {"error": str(exc)})
        except (OSError, sqlite3.Error, subprocess.SubprocessError):
            self.reply(503, {"error": "Lab data unavailable. Try Refresh."})

    do_POST = do_GET


class PortalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    request_queue_size = 32
    daemon_threads = False  # Let accepted writes finish during orderly shutdown.

    def __init__(self, app):
        self.sessions = Sessions()
        self.app = app
        self.assets = {"/" + name: (WEB / name).read_bytes() for name in ASSETS}
        html = (WEB / "index.html").read_text()
        self.index = html.replace("<head>", '<head><link rel="stylesheet" href="/local.css">'
                                 '<script defer src="/local.js"></script>').replace(
            "<body>", '<body class="locked">' + (WEB / "login.html").read_text()).encode()
        self.slots = threading.BoundedSemaphore(32)
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = "127.0.0.1:" + str(self.server_port)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            print("Portal request failed. Try Refresh.", file=sys.stderr)


def control_path(home, create=False):
    root = Path("/tmp") / f"pi-portal-{os.getuid()}"
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if root.exists() or root.is_symlink():
        info = root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Unsafe portal runtime directory.")
    key = hashlib.sha256(os.fsencode(home.resolve()) + b"\0" + socket.gethostname().encode())
    return root / (key.hexdigest()[:32] + ".sock")


def contact(path, command):
    if not path.exists():
        return None
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(4)
        try:
            conn.connect(str(path))
        except (FileNotFoundError, ConnectionRefusedError):
            return None
        conn.sendall(command + b"\n")
        with conn.makefile("rb") as stream:
            return json.loads(stream.readline(1024))


def status(home):
    running = contact(control_path(home), b"status")
    return "Local browser on this node · " + ("running" if running else "stopped")


def stop(home):
    running = contact(control_path(home), b"stop")
    print("Stopped local browser server for all tabs on this node." if running else "Already stopped on this node.")


def prepare(server, path, command):
    result = {"host": server.host}
    if command == b"open":
        result["code"] = server.sessions.issue()
    elif command.startswith(b"browser "):
        route = command.split(b" ", 1)[1].decode("ascii")
        result["file"] = server.sessions.desktop(path, server.host, route)
    return result


def present(result, route, opener):
    print("http://" + result["host"] + route)
    if not opener:
        print(f"One-time code ({CODE_SECONDS} seconds)  {result['code']}", flush=True)
        return
    if not result.get("file"):
        raise ValueError("Restart the local portal to enable desktop sign-in.")
    try:
        subprocess.Popen([*opener, result["file"]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        raise ValueError("Could not start the browser." + lab_desktop.MANUAL) from None
    print("Opening a signed-in tab. If the browser cannot open it, use lab portal --serve.", flush=True)


def clear_launches(path):
    # Caller holds this lab's lifetime lock. Recover files from a killed server, too.
    for file in path.parent.glob(path.stem + "-open-*.html"):
        file.unlink(missing_ok=True)


def serve(control, server, desktop, path, initial, ready):
    control.listen(8)
    control.settimeout(0.5)
    worker = threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True)
    worker.start()
    check_at = time.monotonic() + 10
    try:
        ready(prepare(server, path, initial))
        while server.sessions.active():
            if desktop and time.monotonic() >= check_at:
                if lab_desktop.inactive():
                    print("Desktop locked or inactive. Stopping the portal.")
                    break
                check_at = time.monotonic() + 10
            try:
                conn, _ = control.accept()
            except socket.timeout:
                continue
            with conn:
                conn.settimeout(2)
                try:
                    with conn.makefile("rb") as stream:
                        command = stream.readline(32).strip()
                    if command == b"stop":
                        server.shutdown()
                        server.socket.close()
                        try:
                            conn.sendall(b'{"stopped":true}\n')
                        except OSError:
                            pass
                        break
                    try:
                        result = prepare(server, path, command)
                    except (OSError, ValueError):
                        result = {"error": "Could not prepare the local browser. Try lab portal --serve."}
                    conn.sendall(json.dumps(result).encode() + b"\n")
                except OSError:
                    continue
    finally:
        server.shutdown()
        worker.join()


def background(start, present_first, lock):
    """Fork the single-threaded Linux launcher before creating any server threads."""
    parent, child = socket.socketpair()
    with parent, child:
        if os.fork() == 0:
            # Keep the inherited flock until the server finishes all accepted writes.
            # Only the launcher may print a code or ask the desktop to open a file.
            status_code = 1
            try:
                parent.close()
                os.setsid()
                with open(os.devnull, "r+b", buffering=0) as null:
                    for fd in (0, 1, 2):
                        os.dup2(null.fileno(), fd)
                keep = sorted((child.fileno(), lock.fileno()))
                for lo, hi in zip([2, *keep], [*keep, os.sysconf("SC_OPEN_MAX")]):
                    os.closerange(lo+1, hi)

                def ready(result):
                    child.settimeout(10)
                    child.sendall(json.dumps(result).encode() + b"\n")
                    if child.recv(1) != b"+":
                        raise OSError("Portal launch cancelled.")
                    child.close()

                start(ready)
                status_code = 0
            finally:
                os._exit(status_code)

        child.close()
        parent.settimeout(10)
        with parent.makefile("rb") as stream:
            response = stream.readline(4096)
        if not response:
            raise ValueError("Portal could not start. Retry with --foreground for details.")
        present_first(json.loads(response))
        parent.sendall(b"+")
    print("Portal running in the background. Tabs lock after 10 idle minutes.")
    print("Use the same launcher with 'portal status' to check or 'portal stop' to close all tabs.")


def launch(home, browser, view, orders, task_edit, *, foreground=False):
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("Use an interactive terminal. No browser opened or code printed.")
    opener = lab_desktop.confirm() if browser else None
    route = "/" + {"overview": "", "jobs": "queue"}.get(view, view)
    if orders:
        route += "?scope=orders"
    command = b"browser " + route.encode("ascii") if browser else b"open"
    path = control_path(home, create=True)
    with path.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            for _ in range(20):
                existing = contact(path, command)
                if existing:
                    if "error" in existing:
                        raise ValueError(existing["error"])
                    print("Reusing this lab's browser server on this node.")
                    present(existing, route, opener)
                    return
                time.sleep(0.05)
            raise ValueError("Local portal starting or stopping. Please retry.")

        def start(ready):
            clear_launches(path)
            with PortalServer(Dashboard(home, task_edit)) as server, socket.socket(socket.AF_UNIX) as control:
                path.unlink(missing_ok=True)  # Stale socket under the lifetime lock.
                control.bind(str(path))
                try:
                    serve(control, server, browser, path, command, ready)
                finally:
                    path.unlink(missing_ok=True)
                    clear_launches(path)

        def present_first(result):
            present(result, route, opener)

        if foreground:
            print("Keep this terminal open. Ctrl-C stops all tabs. Each tab locks after 10 idle minutes.")
            start(present_first)
        else:
            background(start, present_first, lock)
