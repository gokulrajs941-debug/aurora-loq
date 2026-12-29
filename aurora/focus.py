"""Focus timer: calm light while you work, which runs down zone by zone, then a break."""

import math
import time

import numpy as np

from .effects import X

CALM = np.array([[0, 0.35, 0.55], [0, 0.42, 0.5], [0, 0.42, 0.5], [0, 0.35, 0.55]])


class Focus:
    """Switches between work and break, and counts the rounds."""

    def __init__(self):
        self.phase, self.began, self.length, self.rounds, self.plan = None, 0.0, 1.0, 0, (25, 5)

    def start(self, work, rest):
        self.plan, self.rounds = (work, rest), 0
        self._go("work", time.monotonic())

    def _go(self, phase, now):
        self.phase, self.began = phase, now
        self.length = self.plan[0 if phase == "work" else 1] * 60

    def stop(self):
        self.phase = None

    def update(self, now=None):
        now = time.monotonic() if now is None else now
        if self.phase and now - self.began >= self.length:
            self.rounds += self.phase == "work"
            self._go("rest" if self.phase == "work" else "work", now)

    def colors(self, now=None):
        """Calm light that runs out zone by zone, or warm light during the break."""
        now = time.monotonic() if now is None else now
        t = now - self.began
        if t < 4 and (self.phase == "rest" or self.rounds):  # a clear sign that the phase changed
            c = np.array([0, 1.0, 0.35] if self.phase == "rest" else [0, 0.5, 1.0])
            return np.tile(c, (4, 1)) * (0.5 - 0.5 * math.cos(t * math.tau))
        if self.phase == "rest":
            return np.array([1, 0.5, 0.12]) * (0.55 + 0.45 * np.sin(t * 0.9 - X * 2.5))[:, None]
        left = 1 - t / self.length
        return CALM * (0.12 + 0.88 * np.clip(left * 4 - np.arange(4), 0, 1))[:, None]

    def info(self, now=None):
        now = time.monotonic() if now is None else now
        return {
            "phase": self.phase,
            "rounds": self.rounds,
            "left": max(0, round(self.length - (now - self.began))) if self.phase else 0,
            "length": round(self.length),
        }
