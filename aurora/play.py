"""Two games on the four zones: Reaction and Memory."""

import random
import time

import numpy as np

COLORS = np.array([[0, 0.55, 1], [0, 1, 0.3], [1, 0.75, 0], [1, 0.05, 0.35]])


class Arcade:
    """Runs the Reaction and Memory games."""

    def __init__(self):
        self.game, self.state, self.score, self.last, self.note = None, "", 0, None, ""
        self.zone, self.at, self.until, self.order, self.step, self.times = 0, 0.0, 0.0, [], 0, []
        self.pressed, self.pressed_at, self.touched = -1, 0.0, 0.0

    def start(self, game, now=None):
        """Begin a new game."""
        now = time.monotonic() if now is None else now
        if game not in ("reaction", "memory"):
            raise ValueError("unknown game")
        self.__init__()
        self.game, self.touched = game, now
        if game == "reaction":
            self.wait(now)
        else:
            self.order = [random.randrange(4)]
            self.show(now)

    def stop(self):
        self.game = None

    def wait(self, now):
        self.state, self.zone, self.at = "wait", random.randrange(4), now + random.uniform(1.2, 3.2)

    def show(self, now):
        self.state, self.at, self.step = "show", now + 0.7, 0

    @property
    def pace(self):
        return max(0.28, 0.62 - 0.025 * len(self.order))

    def update(self, now):
        if self.game and now - self.touched > 60:  # you walked off
            self.stop()
        if self.state == "wait" and now >= self.at:
            self.state, self.at = "go", now
        elif self.state == "go" and now - self.at > 2:
            self.end("Too slow!", now)
        elif self.state == "show" and now >= self.at + self.pace * len(self.order):
            self.state = "repeat"

    def press(self, zone, now=None):
        """Judge a press on one zone."""
        now = time.monotonic() if now is None else now
        zone = int(zone)
        if not self.game or not 0 <= zone <= 3:
            return
        self.update(now)
        self.pressed, self.pressed_at, self.touched = zone, now, now
        if self.state == "wait":
            self.end("Too early!", now)
        elif self.state == "go":
            if zone != self.zone:
                return self.end("Wrong zone!", now)
            self.last = round((now - self.at) * 1000)
            self.times.append(self.last)
            if len(self.times) == 5:
                self.score = round(sum(self.times) / 5)
                self.end(f"Average {self.score} ms", now, True)
            else:
                self.wait(now)
        elif self.state == "repeat":
            if zone != self.order[self.step]:
                self.score = len(self.order) - 1
                return self.end(f"You remembered {self.score}", now, self.score > 0)
            self.step += 1
            if self.step == len(self.order):
                self.order.append(random.randrange(4))
                self.show(now)

    def end(self, note, now, counts=False):
        self.state, self.note, self.at, self.counts = "over", note, now, counts

    def colors(self, now):
        """The game's lights, and its steps that depend on time."""
        self.update(now)
        out = COLORS * 0.05
        if self.state == "go":
            out = COLORS * 0
            out[self.zone] = [1, 1, 1]
        elif self.state == "wait":
            out = COLORS * 0
        elif self.state == "show" and now >= self.at:
            i, part = divmod((now - self.at) / self.pace, 1)
            if int(i) < len(self.order) and part < 0.72:
                out[self.order[int(i)]] = COLORS[self.order[int(i)]]
        elif self.state == "over":
            good, t = getattr(self, "counts", False), now - self.at
            out = np.tile([0, 1, 0.4] if good else [1, 0.05, 0], (4, 1)) * (
                max(0, 1 - t / 1.5) * (0.4 + 0.6 * (t * 4 % 1 < 0.5))
            )
        if self.state == "repeat" and now - self.pressed_at < 0.25:
            out[self.pressed] = COLORS[self.pressed]
        return out

    def info(self):
        return {
            "game": self.game,
            "state": self.state,
            "note": self.note,
            "last": self.last,
            "done": len(self.times),
            "length": len(self.order),
            "score": self.score,
            "counts": getattr(self, "counts", False),
        }
