"""Withdraw a pending lab notice through the Codex app-server API."""
import itertools
import json
import os
from pathlib import Path


def cancel_notice(thread, text):
    from websockets.exceptions import WebSocketException
    from websockets.sync.client import connect, unix_connect

    remote = os.environ.get("LAB_CODEX_QUEUE_REMOTE", "")
    try:
        if remote.startswith(("ws://", "wss://")):
            bearer = os.environ.get(os.environ.get("LAB_CODEX_QUEUE_TOKEN_ENV", ""))
            headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
            connection = connect(remote, additional_headers=headers, open_timeout=2, close_timeout=0.2)
        else:
            home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
            default = home / "app-server-control/app-server-control.sock"
            path = remote.removeprefix("unix://") or str(default)
            connection = unix_connect(path, open_timeout=2, close_timeout=0.2)

        with connection as sock:
            withdraw_pending(sock, thread, text)
    except WebSocketException as exc:
        raise RuntimeError("Codex queue connection failed") from exc


def withdraw_pending(sock, thread, text):
    ids = itertools.count(1)

    def request(method, params):
        rid = next(ids)
        sock.send(json.dumps(dict(method=method, id=rid, params=params)))
        while True:
            response = json.loads(sock.recv(timeout=2))
            if response.get("id") == rid and "method" not in response:
                if "error" in response:
                    raise RuntimeError(f"Codex rejected {method}: {response['error'].get('code')}")
                return response["result"]

    request("initialize", {"clientInfo": {"name": "lab-mail", "version": "1"},
                           "capabilities": {"experimentalApi": True}})
    sock.send(json.dumps({"method": "initialized"}))
    # Collect IDs before deleting so mutations don't invalidate pagination.
    matches = []
    params = {"threadId": thread}
    while True:
        page = request("thread/queue/list", params)
        for item in page["data"]:
            content = item["input"]
            if (len(content) == 1 and content[0].get("type") == "text"
                    and content[0].get("text") == text and not content[0].get("text_elements")):
                matches.append(item["id"])
        if not page.get("nextCursor"):
            break
        params["cursor"] = page["nextCursor"]
    for item_id in matches:
        request("thread/queue/delete", {"threadId": thread, "queuedSubmissionId": item_id})
