"""Start Aurora LOQ.  python run.py [--check | --simulate | --no-window]"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path


def open_window(url):
    """An app-style Edge or Chrome window, else the default browser."""
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData"):
        for exe in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            p = Path(os.environ.get(base, "")) / exe
            if os.environ.get(base) and p.exists():
                subprocess.Popen([str(p), f"--app={url}", "--window-size=1280,860"])
                return
    webbrowser.open(url)


def already_running(note, show):
    """True if another copy answers. With show, it also opens its window."""
    try:
        base, key = json.loads(note.read_text("utf-8"))["url"].split("/#")
        r = urllib.request.Request(base + ("/api/window" if show else "/api/set"), b"{}", {"X-Key": key})
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with local.open(r, timeout=2) as answer:
            return answer.status == 200
    except (OSError, ValueError, KeyError, TypeError):
        return False


def check():
    from aurora import device
    found, err = device.scan()
    if err:
        print("Problem:", err)
    for d in found:
        print(f"{d['vendor_id']:04x}:{d['product_id']:04x} usage {d['usage_page']:04x}/{d['usage']:04x} "
              f"{d.get('product_string') or ''}")
    best = device.pick(found)
    if best:
        name = device.KNOWN.get(best["product_id"], "not on the known list")
        print(f"RESULT: 4-zone RGB keyboard found ({name}).")
    else:
        print("RESULT: no 4-zone RGB keyboard found. The app will run as a simulator.")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--check", action="store_true", help="look for the keyboard, change nothing")
    a.add_argument("--simulate", action="store_true", help="never touch the real keyboard")
    a.add_argument("--no-window", action="store_true", help="run in the background without opening the controls")
    a = a.parse_args()
    if a.check:
        return check()

    from aurora.engine import Engine
    from aurora.server import make
    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "AuroraLOQ"
    note = folder / "running.json"
    if already_running(note, not a.no_window):
        print("Aurora LOQ is already running.")
        return
    engine = Engine(folder, simulate=a.simulate)
    server, url = make(engine)
    note.write_text(json.dumps({"url": url}), "utf-8")
    engine.open_window = lambda: open_window(url)
    engine.start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if sys.stdout:
        print("Aurora LOQ is running. Close this window or press Ctrl+C to stop.\n" + url, flush=True)
    if not a.no_window:
        open_window(url)
    try:
        while engine.running:
            time.sleep(0.3)
    except KeyboardInterrupt:
        pass
    engine.stop()
    note.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if sys.stderr:
            raise
        # Started without a console, so say what went wrong in a message box.
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, traceback.format_exc()[-1500:], "Aurora LOQ could not start", 0x10)
