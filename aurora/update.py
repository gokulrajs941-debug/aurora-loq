"""Finds new versions on GitHub and installs them over the old one.

Only the installed Windows app replaces itself. The download must match the
checksum that GitHub publishes for it, or it is thrown away.
"""

import hashlib
import json
import re
import subprocess
import sys
import threading
import time
import urllib.request

from . import VERSION

REPO = "gokulrajs941-debug/aurora-loq"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
SETUP = "AuroraLOQ-Setup.exe"
INSTALLED = bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def number(text):
    """'v2.10.1' -> (2, 10, 1), so that 2.10 counts as newer than 2.9."""
    return tuple(int(n) for n in re.findall(r"\d+", str(text or "0"))[:3])


def parse(release):
    """What matters in GitHub's answer, or None when there is nothing usable."""
    if release.get("draft") or release.get("prerelease"):
        return None
    for a in release.get("assets", []):
        kind, _, digest = (a.get("digest") or "").partition(":")
        url = a.get("browser_download_url", "")
        if (
            a.get("name") == SETUP
            and kind == "sha256"
            and len(digest) == 64
            and url.startswith(f"https://github.com/{REPO}/releases/download/")
        ):
            return {
                "version": release["tag_name"].lstrip("v"),
                "url": url,
                "sha256": digest.lower(),
                "size": a.get("size") or 0,
                "page": f"https://github.com/{REPO}/releases/latest",
            }
    return None


class Updater(threading.Thread):
    """Looks for new releases on GitHub and installs them."""

    def __init__(self, engine):
        super().__init__(daemon=True)
        self.engine, self.state, self.error, self.found, self.progress = engine, "idle", "", None, 0.0
        self.lock = threading.Lock()

    def check(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            self.state, self.error = "checking", ""
            r = urllib.request.Request(
                LATEST, headers={"Accept": "application/vnd.github+json", "User-Agent": "aurora-loq"}
            )
            with urllib.request.urlopen(r, timeout=20) as f:
                found = parse(json.load(f))
            self.found = found if found and number(found["version"]) > number(VERSION) else None
            self.state = "available" if self.found else "latest"
        except Exception as e:
            self.state, self.error = "idle", f"Couldn't look for updates: {e}"
        finally:
            self.lock.release()

    def download(self):
        """The checked installer's path. Raises OSError if anything is wrong with it."""
        folder = self.engine.folder / "update"
        folder.mkdir(exist_ok=True)
        file, digest, done = folder / SETUP, hashlib.sha256(), 0
        with urllib.request.urlopen(self.found["url"], timeout=30) as r, open(file, "wb") as f:
            while chunk := r.read(1 << 18):
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                self.progress = min(1.0, done / max(self.found["size"], 1))
        if digest.hexdigest() != self.found["sha256"]:
            file.unlink()
            raise OSError("the download was damaged")
        return file

    def install(self, show=False):
        """Download the installer, check its SHA-256 checksum and start it."""
        if not INSTALLED:
            raise ValueError("This copy runs from its source files. Get the installer from the GitHub page.")
        if not self.found or not self.lock.acquire(blocking=False):
            return
        try:
            self.state, self.error, self.progress = "downloading", "", 0.0
            file = self.download()
            self.state = "installing"
            # The installer asks this copy to stop, replaces it and starts the new one.
            subprocess.Popen(
                [str(file), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/show={int(show)}"],
                creationflags=0x00000008,
                close_fds=True,
            )
            self.engine.save()
        except Exception as e:
            self.state, self.error = "available", f"Update failed: {e}"
        finally:
            self.lock.release()

    def quiet_moment(self):
        e = self.engine
        return (
            e.sensor.app != "game"
            and not e.focus.phase
            and not e.viewers
            and e.voice.state in ("ready", "missing")
        )

    def run(self):
        next_look = time.monotonic() + 60
        while self.engine.running:
            time.sleep(5)
            if not self.engine.settings["auto_update"]:
                continue
            if time.monotonic() > next_look:
                next_look = time.monotonic() + 24 * 3600
                self.check()
            if INSTALLED and self.state == "available" and not self.error and self.quiet_moment():
                self.install()

    def info(self):
        return {
            "version": VERSION,
            "state": self.state,
            "error": self.error,
            "progress": round(self.progress, 2),
            "found": self.found and self.found["version"],
            "page": f"https://github.com/{REPO}/releases/latest",
            "installed": INSTALLED,
        }
