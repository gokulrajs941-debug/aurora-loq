"""Start Aurora LOQ.  python run.py [--check | --simulate | --no-window | --quit]"""

import argparse
import json
import os
import shutil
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


def data_folder():
    """Where settings and learned habits are kept."""
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "AuroraLOQ"


def store_folders():
    """Python from the Microsoft Store keeps its apps' files in a private place. Copies started that way are there."""
    base = os.environ.get("LOCALAPPDATA")
    return (
        sorted(Path(base).glob("Packages/PythonSoftwareFoundation*/LocalCache/Local/AuroraLOQ"))
        if base
        else []
    )


def call(note, path, body=b"{}"):
    """Ask the copy that wrote this note. None if it doesn't answer."""
    try:
        base, key = json.loads(note.read_text("utf-8"))["url"].split("/#")
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with local.open(urllib.request.Request(base + path, body, {"X-Key": key}), timeout=3) as r:
            return json.load(r)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def stop(note, wait=10):
    """Ask a running copy to stop, and wait until it has. True if none is left."""
    if call(note, "/api/set") is None:
        return True
    call(note, "/api/quit")
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if not note.exists() or call(note, "/api/set") is None:
            time.sleep(0.7)  # it removes its note last
            return True
        time.sleep(0.2)
    return False


def already_running(notes, show):
    """True if this version or a newer one is running. An older copy is asked to stop, so this one replaces it."""
    from aurora import VERSION
    from aurora.update import number

    for note in notes:
        info = call(note, "/api/set")
        if info is None:
            continue
        if number((info.get("update") or {}).get("version")) >= number(VERSION):
            if show:
                call(note, "/api/window")
            return True
        if not stop(note):
            raise RuntimeError(
                "An older Aurora LOQ is still running and didn't stop. Restart Windows, then try again."
            )
    return False


def bring_settings(folder, others):
    """The first start of the installed app takes over your settings, habits and voice model."""
    if (folder / "settings.json").exists():
        return
    for old in others:
        if old.resolve() != folder.resolve() and (old / "settings.json").exists():
            shutil.copytree(
                old,
                folder,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("running.json", "*.tmp", "update"),
            )
            return


def quit_all(notes):
    """Used by the installer: returns when no copy of this program is left, so its files can be replaced."""
    for note in notes:
        stop(note)
    import psutil

    me, end = Path(sys.executable), time.monotonic() + 10
    while getattr(sys, "frozen", False) and time.monotonic() < end:
        same = [
            p
            for p in psutil.process_iter(["exe", "pid"])
            if p.info["exe"] and Path(p.info["exe"]) == me and p.info["pid"] != os.getpid()
        ]
        if not same:
            break
        time.sleep(0.3)


def check():
    """Look for the keyboard and report what was found, without changing any light."""
    from aurora import device

    found, err = device.scan()
    if err:
        print("Problem:", err)
    for d in found:
        print(
            f"{d['vendor_id']:04x}:{d['product_id']:04x} usage {d['usage_page']:04x}/{d['usage']:04x} "
            f"{d.get('product_string') or ''}"
        )
    best = device.pick(found)
    if best:
        name = device.KNOWN.get(best["product_id"], "not on the known list")
        print(f"RESULT: 4-zone RGB keyboard found ({name}).")
    else:
        print("RESULT: no 4-zone RGB keyboard found. The app will run as a simulator.")


def main():
    """Read the command line, make sure only one copy runs, then start the engine and the window."""
    a = argparse.ArgumentParser()
    a.add_argument("--check", action="store_true", help="look for the keyboard, change nothing")
    a.add_argument("--simulate", action="store_true", help="never touch the real keyboard")
    a.add_argument(
        "--no-window", action="store_true", help="run in the background without opening the controls"
    )
    a.add_argument("--quit", action="store_true", help="stop the copy that is running")
    a = a.parse_args()
    if a.check:
        return check()
    folder = data_folder()
    note, others = folder / "running.json", store_folders()
    notes = [note] + [f / "running.json" for f in others]
    if a.quit:
        return quit_all(notes)

    from aurora.engine import Engine
    from aurora.server import make

    if already_running(notes, not a.no_window):
        if sys.stdout:
            print("Aurora LOQ is already running.")
        return
    bring_settings(folder, others)
    engine = Engine(folder, simulate=a.simulate)
    server, url = make(engine)
    note.write_text(json.dumps({"url": url}), "utf-8")
    engine.open_window = lambda: open_window(url)
    engine.start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if sys.stdout:
        print("Aurora LOQ is running. Close this window or press Ctrl+C to stop.\n" + url, flush=True)
    icon = None
    if sys.platform == "win32":
        from aurora import tray

        icon = tray.start(engine)
    if not a.no_window:
        open_window(url)
    try:
        while engine.running:
            time.sleep(0.3)
    except KeyboardInterrupt:
        pass
    if icon:
        icon.stop()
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

        ctypes.windll.user32.MessageBoxW(
            None, traceback.format_exc()[-1500:], "Aurora LOQ could not start", 0x10
        )
