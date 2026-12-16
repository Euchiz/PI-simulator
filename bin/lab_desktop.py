"""Require a short-lived, positive response inside the target desktop."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

MANUAL = " Run lab portal --serve in an interactive terminal for manual access."


def inactive():
    session = os.getenv("XDG_SESSION_ID", "")
    if not re.fullmatch("[a-zA-Z0-9_-]+", session) or not shutil.which("loginctl"):
        return False
    try:
        check = subprocess.run(["loginctl", "show-session", session, "-p", "Active",
                                "-p", "LockedHint", "-p", "State"],
                               capture_output=True, text=True, timeout=2)
        hints = set(check.stdout.splitlines()) if check.returncode == 0 else set()
        return bool(hints & {"Active=no", "LockedHint=yes", "State=closing"})
    except (OSError, subprocess.TimeoutExpired):
        return False  # Some VNC desktops have no logind session. Still require a click.


def confirm():
    display = os.getenv("DISPLAY", "")
    wayland = os.getenv("WAYLAND_DISPLAY", "")
    runtime = os.getenv("XDG_RUNTIME_DIR", "")
    local_x = re.fullmatch(r"(?:unix)?:[0-9]+(?:\.[0-9]+)?", display)
    local_wayland = (runtime and re.fullmatch(r"wayland-\d+", wayland)
                     and (Path(runtime) / wayland).is_socket())
    if (display and not local_x) or not (local_x or local_wayland) or inactive():
        raise ValueError("No active local desktop detected. Browser launch refused." + MANUAL)
    opener = next(([p, *args] for name, *args in (("xdg-open",), ("gio", "open"), ("firefox",), ("chromium",))
                   if (p := shutil.which(name))), None)
    if not opener:
        raise ValueError("Desktop browser launcher unavailable." + MANUAL)
    prompt = ["zenity", "--question", "--title=PI-simulator", "--timeout=30", "--default-cancel",
              "--text=Open the local lab portal in this desktop?", "--ok-label=Open"]
    if not shutil.which("zenity"):
        prompt = [sys.executable, "-I", str(Path(__file__).resolve())]
    print("Confirm Open on this desktop within 30 seconds.", flush=True)
    try:
        reply = subprocess.run(prompt, timeout=32, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if reply.returncode == 0 and not inactive():
            return opener
    except (OSError, subprocess.TimeoutExpired):
        pass
    raise ValueError("Desktop approval missing, cancelled or expired. Check Zenity or Python Tk." + MANUAL)


def dialog():
    import tkinter as tk
    window = tk.Tk()
    window.title("PI-simulator")
    window.resizable(False, False)
    confirmed = False

    def approve():
        nonlocal confirmed
        confirmed = True
        window.destroy()

    tk.Label(window, text="Open the local lab portal in this desktop?", padx=24, pady=18).pack()
    tk.Button(window, text="Cancel", command=window.destroy, width=12).pack(side="left", padx=18, pady=16)
    tk.Button(window, text="Open", command=approve, width=12).pack(side="right", padx=18, pady=16)
    window.bind("<Escape>", lambda event: window.destroy())
    window.after(30000, window.destroy)
    window.mainloop()
    return confirmed


if __name__ == "__main__":
    sys.exit(0 if dialog() else 1)
