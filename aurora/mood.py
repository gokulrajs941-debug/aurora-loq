"""Places a song between sad and happy, and between calm and wild, and turns that into colours.

It combines YAMNet's own mood classes ("Happy music", "Angry music" and so on) with
the key (major or minor), the tempo and how bright the sound is.
"""

import numpy as np

MAJOR = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
)  # Krumhansl's key profiles
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOTES = "C C# D D# E F F# G G# A A# B".split()
# How each YAMNet class moves the point: (happier, wilder).
PULL = {
    "Happy music": (1, 0.3),
    "Funny music": (0.8, 0.2),
    "Sad music": (-1, -0.5),
    "Tender music": (0.2, -0.8),
    "Exciting music": (0.4, 1),
    "Angry music": (-0.8, 1),
    "Scary music": (-1, 0.3),
    "Lullaby": (0.2, -1),
    "Ambient music": (-0.1, -0.9),
    "Heavy metal": (-0.5, 1),
    "Techno": (0.1, 0.8),
    "Dance music": (0.6, 0.7),
    "Disco": (0.7, 0.6),
    "Reggae": (0.6, -0.1),
    "Classical music": (0, -0.4),
}
CORNERS = {  # (happy, wild): a look
    (1, 1): [[1, 0.15, 0.45], [1, 0.45, 0], [1, 0.8, 0], [1, 0.1, 0.7]],
    (-1, 1): [[1, 0, 0.05], [0.7, 0, 1], [0.35, 0, 1], [1, 0, 0.3]],
    (1, -1): [[0, 0.8, 0.55], [0.45, 0.85, 0.1], [1, 0.65, 0.1], [0, 0.7, 0.8]],
    (-1, -1): [[0.08, 0.15, 1], [0.25, 0.1, 0.9], [0, 0.35, 0.9], [0.15, 0.1, 0.8]],
}


def notes(x, rate):
    """How much of each of the twelve notes there is."""
    n = 16384
    if len(x) < n:
        return np.zeros(12)
    mag = np.zeros(n // 2 + 1)
    for i in range(0, len(x) - n + 1, n // 2):
        mag += np.abs(np.fft.rfft(x[i : i + n] * np.hanning(n)))
    f = np.fft.rfftfreq(n, 1 / rate)
    ok = (f > 65) & (f < 2100)
    c = np.bincount(np.round(12 * np.log2(f[ok] / 261.63)).astype(int) % 12, np.sqrt(mag[ok]), 12)
    return c / max(c.sum(), 1e-9)


def key(chroma):
    """(note, True for major, how clear it is)."""
    if chroma.std() < 1e-6:
        return 0, True, 0.0
    fit = np.array([[np.corrcoef(np.roll(p, k), chroma)[0, 1] for k in range(12)] for p in (MAJOR, MINOR)])
    m, k = np.unravel_index(fit.argmax(), fit.shape)
    return int(k), m == 0, float(np.clip((fit[m].max() - fit[1 - m].max()) * 5, 0, 1))


class Mood:
    """Estimates a song's key and how happy and energetic it feels."""

    def __init__(self):
        self.chroma, self.happy, self.wild, self.name = np.zeros(12), 0.0, 0.0, ""

    def update(self, x, rate, scores, index, bpm, bright):
        """Called about twice a second with the newest seconds of sound."""
        self.chroma = self.chroma * 0.94 + notes(x, rate) * 0.06
        k, major, clear = key(self.chroma)
        self.name = f"{NOTES[k]} {'major' if major else 'minor'}"
        w = np.array([float(scores[index[n]]) for n in PULL if n in index])
        pull = np.array([PULL[n] for n in PULL if n in index])
        by_ear = (w[:, None] * pull).sum(0) / (w.sum() + 0.02)
        pace = np.clip((bpm - 105) / 50, -1, 1) if bpm else 0.0
        happy = by_ear[0] * 1.2 + (clear if major else -clear) * 0.4 + pace * 0.2
        wild = by_ear[1] * 0.9 + pace * 0.4 + np.clip((bright - 0.35) / 0.25, -1, 1) * 0.4
        self.happy += (float(np.clip(happy, -1, 1)) - self.happy) * 0.08
        self.wild += (float(np.clip(wild, -1, 1)) - self.wild) * 0.08

    def palette(self):
        """Four colours that suit the mood."""
        out = np.zeros((4, 3))
        for (h, w), look in CORNERS.items():
            q = (
                (1 + h * self.happy) * (1 + w * self.wild)
            ) ** 3  # the nearest corner wins clearly, so colours stay clean
            out += q * np.array(look)
        out -= out.min(1, keepdims=True) * 0.8  # mixing makes colours grey, so take the grey out again
        return out / out.max(1, keepdims=True)

    def word(self):
        if abs(self.happy) < 0.15 and abs(self.wild) < 0.15:
            return "balanced"
        return {
            (True, True): "happy and wild",
            (False, True): "dark and wild",
            (True, False): "happy and calm",
            (False, False): "sad and calm",
        }[self.happy >= 0, self.wild >= 0]
