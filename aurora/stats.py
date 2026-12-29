"""Counts for the stats page: how long each mode ran and at what hours. Kept on this laptop only."""

import json
import time
from pathlib import Path


class Stats:
    """Counts minutes for each mode and hour."""

    def __init__(self, folder):
        self.file = Path(folder) / "stats.json"
        self.d = {"since": time.strftime("%Y-%m-%d"), "modes": {}, "hours": [0.0] * 24, "days": {}}
        self.next_save = 0.0
        try:
            d = json.loads(self.file.read_text("utf-8"))
            if len(d["hours"]) == 24 and isinstance(d["modes"], dict) and isinstance(d["days"], dict):
                self.d = d
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def add(self, mode, seconds):
        """Called while the lights are on."""
        t, m = time.localtime(), seconds / 60
        self.d["modes"][mode] = self.d["modes"].get(mode, 0) + m
        self.d["hours"][t.tm_hour] += m
        day = time.strftime("%Y-%m-%d", t)
        self.d["days"][day] = self.d["days"].get(day, 0) + m
        for old in sorted(self.d["days"])[:-60]:
            del self.d["days"][old]
        if time.monotonic() > self.next_save:
            self.next_save = time.monotonic() + 300
            self.save()

    def save(self):
        try:
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.d), "utf-8")
            tmp.replace(self.file)
        except OSError:
            pass

    def reset(self):
        self.file.unlink(missing_ok=True)
        self.__init__(self.file.parent)

    def info(self, habits):
        return {
            "since": self.d["since"],
            "modes": {k: round(v, 1) for k, v in self.d["modes"].items()},
            "hours": [round(v, 1) for v in self.d["hours"]],
            "days": {k: round(v, 1) for k, v in self.d["days"].items()},
            "guesses": [e["miss"] for e in habits.examples if "miss" in e],
            "check": habits.check,
            "examples": len(habits.examples),
        }
