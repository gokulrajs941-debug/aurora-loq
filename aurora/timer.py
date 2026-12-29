"""Countdown lights, download watcher and calendar reminders."""

import json
import math
import os
import sys
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .effects import X, hsv


class Countdown:
    """The keys fill from left to right, then celebrate."""

    def __init__(self):
        self.began = self.length = self.done = 0.0
        self.label = ""

    @property
    def on(self):
        return bool(self.length)

    def start(self, seconds, label="", now=None):
        self.began, self.length, self.label, self.done = (
            time.monotonic() if now is None else now,
            min(86400, max(5, float(seconds))),
            str(label)[:60],
            0.0,
        )

    def stop(self):
        self.length = 0.0

    def colors(self, zones, now):
        """Full zones for the time that has passed, then eight seconds of celebration."""
        t = now - self.began
        if t >= self.length:
            if t > self.length + 8:
                self.stop()
            return np.array([hsv(t * 0.5 + x * 0.3) for x in X]) * (0.35 + 0.65 * (t * 3 % 1 < 0.6))
        fill = np.clip(t / self.length * 4 - np.arange(4), 0, 1)
        edge = (fill > 0) & (fill < 1)  # the zone that is filling breathes
        return zones * (0.05 + 0.95 * fill * np.where(edge, 0.8 + 0.2 * math.sin(now * 3), 1))[:, None]

    def info(self, now=None):
        now = time.monotonic() if now is None else now
        return {
            "on": self.on,
            "left": max(0, round(self.length - (now - self.began))) if self.on else 0,
            "length": round(self.length),
            "label": self.label,
        }


def downloads_folder():
    """Windows lets you move the Downloads folder, so ask where it is."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as k:
                return Path(
                    os.path.expandvars(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0])
                )
        except OSError:
            pass
    return Path.home() / "Downloads"


class Downloads:
    """Notices unfinished downloads in your Downloads folder by their file ending. Names are not kept."""

    ENDINGS = (".crdownload", ".part", ".opdownload", ".download")

    def __init__(self, folder=None):
        self.folder, self.sizes, self.speed, self.last = Path(folder or downloads_folder()), {}, 0.0, 0.0

    def look(self, now):
        """'finished' once when a big download ends."""
        sizes = {}
        try:
            for f in os.scandir(self.folder):
                if f.name.endswith(self.ENDINGS):
                    try:
                        sizes[f.name] = os.stat(f.path).st_size  # scandir's own size can be out of date
                    except OSError:
                        pass
        except OSError:
            return None
        grown = sum(max(0, s - self.sizes.get(n, s)) for n, s in sizes.items())
        self.speed = self.speed * 0.5 + grown / max(now - self.last, 0.1) / 1e6 * 0.5 if self.last else 0.0
        gone = [s for n, s in self.sizes.items() if n not in sizes]
        self.sizes, self.last = sizes, now
        return "finished" if any(s > 20e6 for s in gone) else None

    def info(self):
        return {"count": len(self.sizes), "speed": round(self.speed, 1)}


def upcoming(text, now, hours=26):
    """[(start in seconds since 1970, title)] from an iCalendar file. Repeats and time zones included, all-day events not."""
    import icalendar
    import recurring_ical_events

    a = datetime.fromtimestamp(now, timezone.utc)
    out = []
    for e in recurring_ical_events.of(icalendar.Calendar.from_ical(text)).between(
        a, a + timedelta(hours=hours)
    ):
        start = e["DTSTART"].dt
        if not isinstance(start, datetime) or str(e.get("STATUS", "")).upper() == "CANCELLED":
            continue
        at = start.timestamp()  # a time without a zone counts as the laptop's own
        if at > now:
            out.append((at, str(e.get("SUMMARY", "Event"))[:80]))
    return sorted(out)[:50]


class Calendar:
    """Reads a private iCal address that you paste. The address stays in its own file and is never shown again."""

    def __init__(self, folder):
        self.file, self.url, self.events, self.error = Path(folder) / "calendar.json", "", [], ""
        self.next, self.busy, self.told = 0.0, False, set()
        try:
            self.url = str(json.loads(self.file.read_text("utf-8"))["url"])
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def set(self, url):
        """Save a new address, or remove the calendar with an empty one."""
        url = str(url).strip().replace("webcal://", "https://", 1)
        if url and not url.startswith("https://"):
            raise ValueError("Paste the calendar's secret iCal address. It starts with https://")
        self.url, self.events, self.error, self.next, self.told = url, [], "", 0.0, set()
        if url:
            self.file.write_text(json.dumps({"url": url}), "utf-8")
        else:
            self.file.unlink(missing_ok=True)

    def fetch(self):
        try:
            with urllib.request.urlopen(self.url, timeout=20) as r:
                self.events, self.error = upcoming(r.read(8_000_000), time.time()), ""
        except Exception as e:
            self.error, self.next = (
                f"Can't read the calendar ({type(e).__name__}). Check the address.",
                time.monotonic() + 300,
            )
        self.busy = False

    def check(self, minutes, now=None):
        """The title of an event that starts within `minutes`, once per event."""
        now = time.time() if now is None else now
        if self.url and not self.busy and time.monotonic() > self.next:
            self.busy, self.next = True, time.monotonic() + 900
            threading.Thread(target=self.fetch, daemon=True).start()
        for at, title in self.events:
            if 0 < at - now <= minutes * 60 and (at, title) not in self.told:
                self.told.add((at, title))
                return title
        return None

    def info(self):
        """What the control window may show. The address is never part of it."""
        now = time.time()
        coming = next(((a, t) for a, t in self.events if a > now), None)
        return {
            "set": bool(self.url),
            "error": self.error,
            "next": {"at": time.strftime("%H:%M", time.localtime(coming[0])), "title": coming[1]}
            if coming
            else None,
        }
