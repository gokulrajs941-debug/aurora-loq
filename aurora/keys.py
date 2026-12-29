"""Typing mode: speed, rhythm and a ripple from the side of the keyboard you hit.

Windows is asked which keys are down, and each press becomes a zone number
(0..3) at once. Which key it was is never kept, logged or sent. The typing coach
also counts presses, and corrections with Backspace or Delete. This runs only while
a typing mode or the coach is on.
"""

import math
import sys
import threading
import time

import numpy as np

from .effects import X, ramp

WIN = sys.platform == "win32"
_Z = [
    "\x1b\t\x14\x10\x11\x5b\xa0\xa2QAZWSX1234\x70\x71\x72\xc0",
    "ERTYDFGHCVBN5678\x20\x73\x74\x75\x76\x77",
    "UIOPJKLM90\xba\xbb\xbc\xbd\xbe\xbf\xdb\xdc\xdd\xde\x08\x0d\xa1\xa3\x78\x79\x7a",
    "\x60\x61\x62\x63\x64\x65\x66\x67\x68\x69\x6a\x6b\x6d\x6e\x6f\x90\x2e\x24\x23\x21\x22\x25\x26\x27\x28\x7b",
]
ZONE = {ord(c): i for i, s in enumerate(_Z) for c in s}
CODES = [c for c in ZONE if c not in (0x10, 0x11)]  # the left/right versions cover these


class Rhythm:
    """Learns your normal speed online, then rates each moment against it."""

    def __init__(self):
        self.hits = []  # (time, zone), last 5 s only
        self.mean, self.var, self.n = 3.5, 2.0, 0
        self.energy = self.steady = self.rate = 0.0

    def hit(self, zone, now):
        self.hits.append((now, zone))

    def update(self, now, dt):
        """Learn your normal speed and compare the present moment with it."""
        self.hits = [h for h in self.hits if now - h[0] < 5]
        ts = [h[0] for h in self.hits]
        self.rate = sum(now - t < 2.5 for t in ts) / 2.5
        if self.rate > 0.8:  # learn only while typing, not from pauses
            self.n += dt
            a = dt / min(20 + self.n, 600)
            d = self.rate - self.mean
            self.mean += a * d
            self.var += a * (d * d - self.var)
        z = (self.rate - self.mean) / math.sqrt(max(self.var, 0.3))
        target = 0.0 if self.rate < 0.3 else 1 / (1 + math.exp(-1.4 * z))
        self.energy += (target - self.energy) * min(1, dt * 2)
        gaps = np.diff(ts)
        s = 1 / (1 + 2 * gaps.std() / gaps.mean()) if len(gaps) > 5 and gaps.mean() > 0 else 0.0
        self.steady += (s - self.steady) * min(1, dt * 2)

    def colors(self, now):
        # Slow is blue, your normal pace is green to gold, faster is red.
        """Colour from typing energy, with a ripple from the last zone you pressed."""
        heat = ramp(
            [[0.05, 0.25, 1], [0, 0.85, 0.6], [1, 0.6, 0], [1, 0.05, 0.1], [1, 0.05, 0.1]], self.energy * 0.6
        )[0]
        glow = np.full(4, 0.10 + 0.25 * self.energy + 0.2 * self.steady * self.energy)
        for t, zone in self.hits[-24:]:
            age = now - t
            if age < 1:
                ring = np.exp(-(((np.abs(X * 3 - zone) - age * 5) / 0.7) ** 2))
                glow += ring * np.exp(-age * 4)
        return heat[None] * np.clip(glow, 0, 1)[:, None]


class KeyWatcher(threading.Thread):
    """Turns key presses into zone numbers. It never keeps which key it was."""

    def __init__(self):
        super().__init__(daemon=True)
        self.rhythm, self.wanted, self.lock, self.coach = Rhythm(), 0.0, threading.Lock(), None

    def want(self):
        self.wanted = time.monotonic()

    def colors(self, dt):
        with self.lock:
            now = time.monotonic()
            self.rhythm.update(now, dt)
            return self.rhythm.colors(now)

    def run(self):
        """Watch the keyboard only while a mode needs it."""
        if not WIN:
            return
        import ctypes

        state = ctypes.windll.user32.GetAsyncKeyState
        state.argtypes, state.restype = [ctypes.c_int], ctypes.c_short
        down = set()
        while True:
            if time.monotonic() - self.wanted > 2:
                down.clear()
                time.sleep(0.2)
                continue
            held = {c for c in CODES if state(c) & 0x8000}
            new = held - down
            down = held
            if new:
                with self.lock:
                    for c in new:
                        self.rhythm.hit(ZONE[c], time.monotonic())
                        if self.coach:
                            self.coach.hit(c in (0x08, 0x2E), time.time())
            time.sleep(1 / 100)
