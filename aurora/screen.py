"""Matches the four zones to the screen with k-means clustering.

Averaging a picture gives grey mud. Clustering finds the real colours in each
quarter of the screen, then the largest vivid one wins. Pictures stay in memory.
"""

import threading
import time

import numpy as np

from .game import Danger

K = 4


def kmeans(px, centers, iters=6):
    """Group pixels by colour. Returns the group centres and their share of the picture."""
    for _ in range(iters):
        lab = ((px[:, None] - centers[None]) ** 2).sum(2).argmin(1)
        n = np.bincount(lab, minlength=len(centers))
        for j in np.flatnonzero(n):
            centers[j] = px[lab == j].mean(0)
    return centers, n / len(px)


def seed(px):
    """Spread the starting centres out: each is the pixel farthest from the rest."""
    c = [px.mean(0)]
    for _ in range(K - 1):
        c.append(px[((px[:, None] - np.array(c)[None]) ** 2).sum(2).min(1).argmax()])
    return np.array(c)


def dominant(px):
    """The colour that stands out most, preferring vivid ones over grey."""
    c, w = kmeans(px, seed(px))
    hi, lo = c.max(1), c.min(1)
    sat = (hi - lo) / np.maximum(hi, 1e-3)
    order = (w * (0.12 + sat * hi)).argsort()[::-1]
    return c[order[0]], c[order], w[order]


def zones(img):
    """img: HxWx3 in 0..1. Returns 4x3 colours and each zone's clusters."""
    out, detail = [], []
    for part in np.array_split(img, 4, axis=1):
        px = part.reshape(-1, 3)
        px = px[:: max(1, len(px) // 500)]
        best, c, w = dominant(px)
        out.append(best)
        detail.append([[*(c[i] * 255).astype(int).tolist(), round(float(w[i]), 2)] for i in range(K)])
    return np.array(out), detail


class Watcher(threading.Thread):
    """Takes small screenshots and follows their main colours."""

    def __init__(self):
        super().__init__(daemon=True)
        self.wanted, self.out, self.detail, self.error, self.ms = 0.0, np.zeros((4, 3)), [], "", 0.0
        self.danger = Danger()

    def want(self):
        self.wanted = time.monotonic()

    def run(self):
        while True:
            if time.monotonic() - self.wanted > 2:
                time.sleep(0.2)
                continue
            try:
                import mss

                with mss.mss() as s:
                    while time.monotonic() - self.wanted <= 2:
                        t = time.perf_counter()
                        shot = s.grab(s.monitors[1])
                        a = np.frombuffer(shot.raw, np.uint8).reshape(shot.height, shot.width, 4)
                        step = max(1, shot.height // 60)
                        small = a[step // 2 :: step, ::step, 2::-1] / 255.0
                        self.out, self.detail = zones(small)
                        self.danger.update(small)
                        self.error, self.ms = "", (time.perf_counter() - t) * 1000
                        time.sleep(max(0.01, 1 / 15 - self.ms / 1000))
            except Exception as e:
                self.error = f"Can't read the screen: {e}"
                time.sleep(2)
