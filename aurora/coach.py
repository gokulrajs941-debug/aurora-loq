"""Typing coach: speed, corrections and signs of tiredness. It counts keys, it never knows which ones."""

import json
import time
from collections import deque
from pathlib import Path


class Coach:
    """Counts per minute. A minute counts as typing when it has at least 40 keys."""

    ENOUGH = 40

    def __init__(self, folder):
        self.file, self.days = Path(folder) / "typing.json", {}
        self.minutes, self.now, self.keys, self.fixes = deque(maxlen=180), 0, 0, 0
        self.told, self.tired = -1e9, False
        try:
            d = json.loads(self.file.read_text("utf-8"))
            self.days = {str(k): [float(x) for x in v][:4] for k, v in d.items() if len(v) == 4}
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def hit(self, fix, now):
        """One key press. fix: it was Backspace or Delete."""
        self.turn(now)
        self.keys += 1
        self.fixes += fix

    def turn(self, now):
        """Close the minute that has passed. Returns True once when you seem to be getting tired."""
        minute = int(now // 60)
        if minute == self.now:
            return False
        old, self.now, keys, fixes = self.now, minute, self.keys, self.fixes
        self.keys = self.fixes = 0
        if keys < self.ENOUGH:
            return False
        self.minutes.append((old, keys, fixes))
        # A day: typing minutes, keys, corrections, best minute in words.
        d = self.days.setdefault(time.strftime("%Y-%m-%d"), [0, 0, 0, 0])
        d[0], d[1], d[2], d[3] = d[0] + 1, d[1] + keys, d[2] + fixes, max(d[3], round((keys - fixes) / 5))
        for k in sorted(self.days)[:-90]:
            del self.days[k]
        if d[0] % 3 == 0:
            self.save()
        self.tired = self.fading(old)
        if self.tired and old - self.told > 20:
            self.told = old
            return True
        return False

    def fading(self, minute):
        """Slower and with more corrections than earlier in this sitting."""
        sit = []
        for m in reversed(self.minutes):  # back to the last break of 10 minutes
            if (sit[-1][0] if sit else minute) - m[0] > 10:
                break
            sit.append(m)
        if len(sit) < 25:
            return False
        late, early = sit[:8], sit[-15:]
        speed = lambda part: sum(k - f for _, k, f in part) / len(part)
        wrong = lambda part: sum(f for *_, f in part) / sum(k for _, k, _ in part)
        return speed(late) < speed(early) * 0.85 and wrong(late) > wrong(early) * 1.25 + 0.005

    def save(self):
        try:
            self.file.write_text(json.dumps(self.days), "utf-8")
        except OSError:
            pass

    def forget(self):
        """Delete the whole typing history."""
        self.days = {}
        self.minutes.clear()
        self.file.unlink(missing_ok=True)

    def info(self):
        """Speed, accuracy and daily totals for the control window."""
        last = list(self.minutes)[-10:]
        keys, fixes = sum(m[1] for m in last), sum(m[2] for m in last)
        return {
            "speed": round((keys - fixes) / 5 / len(last)) if last else 0,
            "right": round(1 - fixes / keys, 3) if keys else None,
            "tired": self.tired,
            "days": {
                d: {"speed": round((k - f) / 5 / m), "right": round(1 - f / k, 3), "best": b, "minutes": m}
                for d, (m, k, f, b) in list(self.days.items())[-14:]
                if m and k
            },
        }
