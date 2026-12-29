"""Measures the numbers quoted in the README. Run from the project folder:  python tools/measure.py"""

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from aurora import audio, engine, vision, words
from aurora.beat import Beat


def speed(name, run, n=60):
    for _ in range(5):
        run()
    t = []
    for _ in range(n):
        a = time.perf_counter()
        run()
        t.append((time.perf_counter() - a) * 1000)
    print(f"{name:46} median {np.median(t):6.1f} ms   95% under {np.percentile(t, 95):6.1f} ms")


def click_track(bpm, seconds=30, rate=48000):
    """Kick drums on the beat, quiet hi-hats between them, and a little noise. Returns (sound, true beat times)."""
    x = np.random.default_rng(0).normal(0, 0.003, rate * seconds).astype("float32")
    beats = np.arange(0.3, seconds - 0.5, 60 / bpm)
    for t in beats:
        for late, loud, pitch in ((0, 0.6, 60), (30 / bpm, 0.15, 6000)):
            j = int((t + late) * rate)
            q = np.arange(min(len(x) - j, rate // 10)) / rate
            x[j : j + len(q)] += loud * np.exp(-q * 40) * np.sin(2 * np.pi * pitch * q)
    return x, beats


def beat_error(bpm, rate=48000, block=1200):
    """How far the predicted beats are from the true ones after 6 seconds of listening."""
    x, truth = click_track(bpm)
    b, found, before = Beat(rate), [], None
    for i in range(0, len(x), block):
        now = (i + block) / rate
        b.feed(x[i : i + block], now)
        if b.period:
            since, _ = b.phase(now)
            if before is not None and since < before and now - since > 6:
                found.append(now - since)
            before = since
    e = [abs(truth - f).min() * 1000 for f in found]
    print(
        f"beat tracking, {bpm:5} BPM: found {b.bpm:5.1f} BPM, beats off by {np.median(e):3.0f} ms (median), {np.percentile(e, 95):3.0f} ms (95%)"
    )


if __name__ == "__main__":
    print(f"{os.cpu_count()} processor cores, no graphics chip\n")
    sound, lang, eyes = audio.SoundModel(), words.Language(), vision.Vision()
    noise = np.random.default_rng(0).normal(0, 0.1, 15600).astype("float32")
    picture = np.random.default_rng(0).integers(0, 255, (480, 640, 3), dtype=np.uint8)
    speed("YAMNet, 1 second of sound", lambda: sound(noise))
    speed("MiniLM, one sentence", lambda: lang.embed(["rainy night in tokyo with neon signs"]))
    speed("Finding a hand in a 640 x 480 picture", lambda: eyes.hand(picture))
    speed("Finding a face in a 640 x 480 picture", lambda: eyes.face(picture))
    with tempfile.TemporaryDirectory() as d:
        e = engine.Engine(d, simulate=True)
        e.set({"mode": "aurora", "idle_minutes": 0})
        speed("One frame of an effect (33 ms available)", lambda: e.step(1 / 30), 300)
        print()
        for bpm in (72, 95, 124, 128.5, 174):
            beat_error(bpm)
