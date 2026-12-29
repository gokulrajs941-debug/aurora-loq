"""The daily schedule, and smart sleep that learns how long your pauses are."""
import json
import time
from pathlib import Path


def due(entries, before, now):
    """Entries whose time lies after `before` and up to `now` (seconds since 1970), in order. A long gap counts as none."""
    if now - before > 600 or now <= before:
        return []
    out, minute = [], int(before // 60) + 1
    while minute * 60 <= now:
        t = time.localtime(minute * 60)
        clock = f"{t.tm_hour:02d}:{t.tm_min:02d}"
        out += [e for e in entries if e["at"] == clock and t.tm_wday in e["days"]]
        minute += 1
    return out


class Sleeper:
    """Dims after a pause that is long for you, and goes dark when you are really gone."""

    def __init__(self, folder):
        self.file, self.gaps, self.last, self.state = Path(folder) / "pauses.json", [], 0.0, "awake"
        try:
            self.gaps = [float(g) for g in json.loads(self.file.read_text("utf-8"))][-200:]
        except (OSError, ValueError, TypeError):
            pass

    @property
    def patience(self):
        """Seconds without input before dimming: a bit more than nine in ten of your short pauses."""
        g = sorted(self.gaps)
        return min(240.0, max(45.0, g[int(len(g) * 0.9)] * 1.3)) if len(g) >= 10 else 90.0

    def update(self, idle, off_after, smart=True, watching=False, face=None, locked=False):
        """How bright the keys may be, 0 to 1. face: seconds since the webcam saw one, or None without a webcam."""
        if idle < self.last and 8 < self.last < 900:       # you came back: that was a pause, so learn from it
            self.gaps = (self.gaps + [round(self.last, 1)])[-200:]
            if len(self.gaps) % 5 == 0:
                try:
                    self.file.write_text(json.dumps(self.gaps), "utf-8")
                except OSError:
                    pass
        self.last = idle
        if locked and smart:
            self.state = "asleep"
        elif smart and face is not None and idle > 5:
            self.state = "asleep" if face > 20 and idle > 20 else "awake"
        elif off_after and idle > off_after and not (smart and watching):
            self.state = "asleep"
        elif smart and off_after and idle > min(self.patience, off_after) and not watching:
            self.state = "dim"
        else:
            self.state = "awake"
        return {"awake": 1.0, "dim": 0.25, "asleep": 0.0}[self.state]

    def info(self):
        return {"state": self.state, "patience": round(self.patience), "learned": len(self.gaps)}
