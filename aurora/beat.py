"""Finds the beat of a song and predicts the next one, so the lights hit on time instead of a moment late.

100 times a second it measures how much new sound has started. Twice a second it
looks for the spacing that repeats best in the last eight seconds (the tempo) and
lines a row of pulses up with it (the beat).
"""

import math
from collections import deque

import numpy as np

FPS = 100
N = 1024
KEEP = 8 * FPS
SLOW, FAST = 50, 190  # beats per minute it looks for


class Beat:
    """Follows the tempo and position of the beat in live sound."""

    def __init__(self, rate=48000):
        self.set_rate(rate)

    def set_rate(self, rate):
        """Prepare the frequency bands for this sample rate."""
        self.rate, self.hop = rate, rate / FPS
        f = np.fft.rfftfreq(N, 1 / rate)
        edges = np.geomspace(40, 11000, 21)
        self.bands = np.array(
            [(f >= a) & (f < max(b, a + rate / N)) for a, b in zip(edges, edges[1:])], float
        )
        self.bands /= self.bands.sum(1, keepdims=True).clip(1)
        self.window = np.hanning(N)
        self.reset()

    def reset(self):
        """Forget the current song."""
        self.tail, self.next = np.zeros(N, np.float32), 0.0
        self.before = np.zeros(20)
        self.new = deque(maxlen=KEEP)
        self.end = 0.0  # the clock time of the newest frame
        self.period, self.last, self.sure, self.bpm = 0.0, 0.0, 0.0, 0.0
        self.votes, self.todo, self.count = 0, 0, 0

    def feed(self, x, now):
        """New sound that ended at clock time `now`."""
        x = np.concatenate([self.tail, x])
        starts = np.arange(self.next, len(x) - N + 1, self.hop)
        if len(starts):
            i = starts.astype(int)
            s = np.abs(np.fft.rfft(np.stack([x[j : j + N] for j in i]) * self.window, axis=1)) / N
            e = np.log1p(s @ self.bands.T * 2000)
            up = np.maximum(np.diff(np.concatenate([self.before[None], e]), axis=0), 0)
            self.before = e[-1]
            self.new.extend((up[:, :5].mean(1) * 1.5 + up[:, 5:].mean(1)).tolist())
            self.end = now - (len(x) - i[-1] - N / 2) / self.rate
            self.next = starts[-1] + self.hop
            self.todo += len(i)
        cut = len(x) - N
        self.tail, self.next = x[cut:], self.next - cut
        if self.todo >= FPS // 2 and len(self.new) >= 3 * FPS:
            self.todo = 0
            self.find()

    def find(self):
        """Find the tempo with autocorrelation, then line pulses up with the newest beats."""
        o = np.array(self.new)
        k = np.ones(FPS) / FPS
        o = np.maximum(o - np.convolve(o, k, "same"), 0)
        if o.std() < 1e-4:
            self.sure *= 0.5
            return
        n = len(o)
        o = o / o.std()
        spec = np.abs(np.fft.rfft(o - o.mean(), 2 * n)) ** 2
        ac = np.fft.irfft(spec)[:n]
        ac = ac / (n - np.arange(n)).clip(n // 4) * n / ac[0]
        lags = np.arange(60 * FPS / FAST, 60 * FPS / SLOW, 0.25)
        at = lambda l: np.interp(l, np.arange(n), ac, right=0)
        score = at(lags) + 0.6 * at(2 * lags) + 0.4 * at(4 * lags) + 0.2 * at(3 * lags)
        score = score * np.exp(-0.5 * (np.log2(60 * FPS / lags / 115) / 0.8) ** 2)
        if self.period and self.sure > 0.2:  # don't jump between a tempo and its double
            score *= 1 + 0.35 * np.exp(-0.5 * ((lags / (self.period * FPS) - 1) / 0.04) ** 2)
        p = float(lags[score.argmax()])
        # Slide a row of pulses along the newest seconds.
        shifts = np.arange(0, p, 0.5)
        beats = np.arange(int((n - 2) / p))
        where = n - 1 - shifts[:, None] - beats[None] * p
        smooth = np.convolve(o, [0.25, 0.5, 1, 0.5, 0.25], "same")
        hits = (np.interp(where, np.arange(n), smooth) * 0.93**beats).sum(1)
        shift = float(shifts[hits.argmax()])
        contrast = hits.max() / max(hits.mean(), 1e-6)
        self.sure += (min(1.0, max(0.0, (contrast - 1.5) / 1.5)) - self.sure) * 0.5
        seen, period = self.end - shift / FPS, p / FPS
        if not self.period or abs(period / self.period - 1) > 0.08:
            self.votes += 1
            if self.period and self.sure > 0.2 and self.votes < 3:
                return
            self.period, self.last, self.votes = period, seen, 0
        else:
            self.period += (period - self.period) * 0.3
            off = (seen - self.last + self.period / 2) % self.period - self.period / 2
            if abs(off) < self.period * 0.2:
                self.last += off * 0.4
                self.votes = 0
            else:
                self.votes += 1
                if self.votes >= 3:
                    self.last, self.votes = seen, 0
        while self.last + self.period < self.end:
            self.last += self.period
        self.bpm = 60 / self.period

    def phase(self, now):
        """(seconds since the last beat, number of beats so far)."""
        n = math.floor((now - self.last) / self.period) if self.period else 0
        return now - self.last - n * self.period, n

    def pulse(self, now, lead=0.0):
        """1 on the beat, fading until the next. `lead` seconds make up for the keyboard's own delay."""
        if self.sure < 0.25 or now - self.end > 1.5 or not self.period:
            return 0.0
        return math.exp(-self.phase(now + lead)[0] * 7) * min(1, self.sure * 1.5)
