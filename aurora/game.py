"""Game mode: a look for each game, plus reactions to explosions and low health."""

import math
import time

import numpy as np


class Danger:
    """Many games turn the screen's edges red when health is low.

    This measures how much redder the edges are than the middle, compared with
    what is usual for this game, so a red level or menu doesn't set it off.
    """

    def __init__(self):
        self.usual, self.level, self.last = None, 0.0, 0.0

    def update(self, img, now=None):
        """Raise or lower the danger level from the red at the screen's edges."""
        now = time.monotonic() if now is None else now
        dt, self.last = min(1.0, now - self.last), now
        red = np.clip(img[..., 0] - np.maximum(img[..., 1], img[..., 2]), 0, 1)
        h, w = red.shape
        y, x = max(1, h // 8), max(1, w // 8)
        inner = red[y * 2 : -y * 2, x * 2 : -x * 2].mean()
        edge = np.mean([red[:y].mean(), red[-y:].mean(), red[:, :x].mean(), red[:, -x:].mean()])
        extra = max(0.0, edge - inner)
        if self.usual is None:
            self.usual = extra
        # Learn what is usual slowly, over about a minute.
        self.usual += (extra - self.usual) * min(1, dt / 60)
        target = min(1.0, max(0.0, extra - self.usual - 0.06) / 0.2)
        self.level += (target - self.level) * min(1, dt * 5)
        return self.level


class Reactions:
    """Adds explosions and low-health warnings on top of a game's colours."""

    def __init__(self):
        self.flash, self.seen, self.hit = 0.0, 0.0, 0.0

    def blast(self, impact, beat, dt):
        """impact: how sure the sound model is of a blast. beat: a sudden loud hit right now."""
        self.seen = max(impact, self.seen - dt)
        self.hit = 0.6 if beat >= 0.8 else self.hit - dt  # the model answers a moment after the hit
        if self.seen > 0.25 and self.hit > 0:
            self.flash, self.hit = 1.0, 0.0
        else:
            self.flash *= math.exp(-dt * 5)
        return self.flash

    def apply(self, c, danger, t, warn=(1.0, 0, 0)):
        """Mix the flash and the warning into the colours."""
        out = c + (np.array([1.0, 0.55, 0.15]) - c) * self.flash
        if danger > 0.15:
            beat = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 7))
            out = out * (1 - danger) + np.array(warn) * beat * danger
        return np.clip(out, 0, 1)
