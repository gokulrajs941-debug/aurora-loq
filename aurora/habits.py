"""A small neural network that learns which colours you like, and when.

16 inputs -> 32 -> 16 -> 12 outputs (four RGB zones), trained on this laptop
with Adam each time you teach it. It begins with a few built-in examples (warm
at night, cool by day) which count for less and less as yours arrive.
"""

import json
import threading
import time
from pathlib import Path

import numpy as np

from .context import APPS, SIZE, vector

LAYERS = [SIZE, 32, 16, 12]


class Net:
    """A small neural network written in NumPy: two hidden layers, trained by backpropagation."""

    def __init__(self, seed=0):
        r = np.random.default_rng(seed)
        self.p = []
        for a, b in zip(LAYERS, LAYERS[1:]):
            self.p += [r.normal(0, np.sqrt(1 / a), (a, b)), np.zeros(b)]

    def forward(self, x):
        """Predict colours for a batch of moments."""
        a = [x]
        for i in range(0, 4, 2):
            a.append(np.tanh(a[-1] @ self.p[i] + self.p[i + 1]))
        a.append(1 / (1 + np.exp(-(a[-1] @ self.p[4] + self.p[5]))))
        return a

    def loss_grad(self, x, y, w, decay=1e-4):
        """The error and its gradient for every weight."""
        a = self.forward(x)
        w = (w / w.sum())[:, None]
        err = a[3] - y
        loss = float((w * err**2).sum() / y.shape[1])
        d = 2 * w * err / y.shape[1] * a[3] * (1 - a[3])
        g = [None] * 6
        for i in (4, 2, 0):
            g[i], g[i + 1] = a[i // 2].T @ d + 2 * decay * self.p[i], d.sum(0)
            if i:
                d = d @ self.p[i].T * (1 - a[i // 2] ** 2)
        return loss, g


def train(x, y, w, steps=700, seed=0, lr=0.012):
    """Train a new network with the Adam optimiser. Returns it with its error over time."""
    r = np.random.default_rng(seed)
    net, hist = Net(seed), []
    m, v = [np.zeros_like(p) for p in net.p], [np.zeros_like(p) for p in net.p]
    jitter = np.array([0.12] * 4 + [0.08] * 2 + [0.12] * 2 + [0.0] * (SIZE - 8))
    for s in range(1, steps + 1):
        loss, g = net.loss_grad(x + r.normal(0, 1, x.shape) * jitter, y, w)
        for i in range(6):
            m[i] = 0.9 * m[i] + 0.1 * g[i]
            v[i] = 0.999 * v[i] + 0.001 * g[i] ** 2
            net.p[i] -= (
                lr * (1 - s / steps * 0.9) * (m[i] / (1 - 0.9**s)) / (np.sqrt(v[i] / (1 - 0.999**s)) + 1e-8)
            )
        if s % 14 == 0:
            hist.append(round(loss, 5))
    return net, hist


def starters():
    """Built-in examples, so the first guesses make sense."""
    looks = [
        (8, "", [[0.1, 0.6, 1], [0.1, 0.75, 1], [0.3, 0.85, 1], [0.5, 0.9, 1]]),
        (14, "", [[0, 0.7, 0.9], [0, 0.8, 0.7], [0, 0.8, 0.7], [0, 0.7, 0.9]]),
        (19, "", [[1, 0.4, 0.1], [1, 0.3, 0.3], [0.9, 0.2, 0.5], [0.6, 0.2, 0.8]]),
        (0, "", [[0.7, 0.18, 0], [0.6, 0.12, 0], [0.6, 0.12, 0], [0.7, 0.18, 0]]),
        (20, "game", [[1, 0, 0.1], [1, 0, 0.4], [0.6, 0, 1], [0.2, 0.1, 1]]),
        (21, "media", [[0.25, 0.1, 0.7], [0.35, 0.1, 0.7], [0.35, 0.1, 0.7], [0.25, 0.1, 0.7]]),
    ]
    return [
        ({"hour": h, "day": d, "cpu": 0.2, "active": 0.5, "battery": False, "app": a}, z)
        for h, only, z in looks
        for a in ([only] if only else APPS)
        for d in (1, 5)
    ]


class Habits:
    """Stores the looks you teach and keeps the network trained on them."""

    def __init__(self, folder):
        self.file = Path(folder) / "habits.jsonl"
        self.lock = threading.Lock()
        self.examples, self.net, self.hist, self.fit, self.busy, self.version = [], None, [], None, False, 0
        self.check = None
        if self.file.exists():
            for line in self.file.read_text("utf-8").splitlines():
                try:
                    e = json.loads(line)
                    vector(e["context"])
                    if np.shape(e["zones"]) == (4, 3):
                        self.examples.append(e)
                except (ValueError, KeyError, TypeError):
                    continue
        self.retrain()

    def data(self):
        """Your examples and the built-in ones as training arrays."""
        base = starters()
        # The starters' total weight shrinks to nothing as real examples arrive.
        w0 = 4.0 / (1 + len(self.examples)) ** 1.5 / len(base)
        rows = [(c, z, w0) for c, z in base] + [(e["context"], e["zones"], 1.0) for e in self.examples]
        return (
            np.array([vector(c) for c, _, _ in rows]),
            np.array([np.ravel(z) for _, z, _ in rows], float),
            np.array([q for *_, q in rows]),
        )

    def retrain(self):
        with self.lock:
            self.busy = True
            try:
                x, y, w = self.data()
                self.net, self.hist = train(x, y, w)
                n = len(self.examples)
                # How far off it is on your own examples, as a share of full brightness.
                self.fit = (
                    round(float(np.abs(self.net.forward(x[-n:])[-1] - y[-n:]).mean()), 3) if n else None
                )
                self.version += 1
                self.check = self.examine(x[-n:], y[-n:], x[:-n], y[:-n], w[:-n]) if n >= 4 else None
            finally:
                self.busy = False

    @staticmethod
    def examine(x, y, x0, y0, w0):
        """Hide some examples, train on the rest, and see how far off the guess is. "simple" always guesses the average look."""
        n, k = len(x), min(5, len(x))
        order, off, simple = np.random.default_rng(1).permutation(n), [], []
        for hidden in np.array_split(order, k):
            seen = np.setdiff1d(order, hidden)
            net, _ = train(
                np.concatenate([x0, x[seen]]),
                np.concatenate([y0, y[seen]]),
                np.concatenate([w0, np.ones(len(seen))]),
                steps=350,
            )
            off.append(np.abs(net.forward(x[hidden])[-1] - y[hidden]).mean(1))
            simple.append(np.abs(y[seen].mean(0) - y[hidden]).mean(1))
        return {
            "off": round(float(np.concatenate(off).mean()), 3),
            "simple": round(float(np.concatenate(simple).mean()), 3),
            "tests": n,
        }

    def teach(self, context, zones):
        """Save this moment with these colours, then train again in the background."""
        z = np.asarray(zones, float)
        e = {
            "time": int(time.time()),
            "context": context,
            "zones": np.round(z, 3).tolist(),
            "miss": round(float(np.abs(self.predict(context) - z).mean()), 3),
        }  # its guess before it was told
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.file, "a", encoding="utf-8") as f:
            f.write(json.dumps(e) + "\n")
        self.examples.append(e)
        threading.Thread(target=self.retrain, daemon=True).start()

    def undo(self):
        if self.examples:
            self.examples.pop()
            self.file.write_text("".join(json.dumps(e) + "\n" for e in self.examples), "utf-8")
            threading.Thread(target=self.retrain, daemon=True).start()

    def predict(self, context):
        return self.net.forward(np.array([vector(context)]))[-1][0].reshape(4, 3)
