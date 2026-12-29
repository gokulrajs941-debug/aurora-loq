"""Listens to what the laptop is playing and recognises it.

Two layers: an FFT gives four frequency bands for instant movement, and YAMNet
(a pretrained deep network from Google, 521 sound classes) picks the palette.
Audio stays in memory and is overwritten after two seconds.
"""

import csv
import threading
import time
from pathlib import Path

import numpy as np

from .beat import Beat
from .mood import Mood

MODELS = Path(__file__).resolve().parent.parent / "models"
WINDOW = 15600  # 0.975 s at 16 kHz, YAMNet's input
BANDS = [(35, 140), (140, 600), (600, 2600), (2600, 9000)]

PALETTES = {
    "quiet": [[0.05, 0.10, 0.35], [0.04, 0.14, 0.40], [0.04, 0.18, 0.42], [0.05, 0.12, 0.38]],
    "speech": [[1, 0.55, 0.20], [1, 0.62, 0.30], [1, 0.62, 0.30], [1, 0.55, 0.20]],
    "calm": [[0.05, 0.30, 1], [0.05, 0.55, 0.85], [0.10, 0.75, 0.65], [0.25, 0.35, 1]],
    "warm": [[1, 0.25, 0.10], [1, 0.50, 0], [1, 0.70, 0.05], [1, 0.30, 0.25]],
    "energetic": [[1, 0, 0.30], [0.75, 0, 1], [0.10, 0.20, 1], [0, 0.85, 1]],
    "action": [[1, 0.04, 0], [1, 0.28, 0], [1, 0.28, 0], [1, 0.04, 0]],
    "nature": [[0, 0.70, 0.15], [0.10, 0.80, 0.35], [0, 0.60, 0.60], [0.20, 0.75, 0.10]],
}

SPEECH = ["Speech", "Conversation", "Narration, monologue"]
ACTION = [
    "Gunshot, gunfire",
    "Machine gun",
    "Explosion",
    "Boom",
    "Artillery fire",
    "Fireworks",
    "Engine",
    "Race car, auto racing",
    "Car",
    "Vehicle",
    "Siren",
    "Alarm",
]
BLASTS = ["Explosion", "Gunshot, gunfire", "Machine gun", "Boom", "Artillery fire", "Burst, pop", "Thunder"]
NATURE = ["Rain", "Water", "Stream", "Ocean", "Wind", "Bird", "Thunderstorm", "Animal", "Insect"]
MUSIC = {
    "calm": [
        "Classical music",
        "Orchestra",
        "Bowed string instrument",
        "Ambient music",
        "New-age music",
        "Lullaby",
        "Sad music",
        "Tender music",
        "Opera",
        "Harp",
        "Flute",
        "Mallet percussion",
        "Glockenspiel",
    ],
    "warm": [
        "Pop music",
        "Happy music",
        "Reggae",
        "Funk",
        "Disco",
        "Jazz",
        "Soul music",
        "Country",
        "Folk music",
        "Music of Bollywood",
        "Carnatic music",
        "Music of Asia",
        "Song",
        "Acoustic guitar",
        "Vibraphone",
        "Music for children",
        "Swing music",
        "Singing",
    ],
    "energetic": [
        "Electronic music",
        "Techno",
        "House music",
        "Electronic dance music",
        "Dubstep",
        "Drum and bass",
        "Trance music",
        "Rock music",
        "Heavy metal",
        "Punk rock",
        "Hip hop music",
        "Dance music",
        "Exciting music",
        "Angry music",
        "Drum kit",
        "Drum machine",
        "Electric guitar",
        "Synthesizer",
    ],
}


def class_names():
    """The 521 sound names YAMNet can answer with."""
    with open(MODELS / "yamnet_classes.csv", encoding="utf-8") as f:
        return [r["display_name"] for r in csv.DictReader(f)]


class SoundModel:
    """YAMNet, a pretrained neural network that recognises sounds."""

    def __init__(self):
        import onnxruntime as ort

        o = ort.SessionOptions()
        o.intra_op_num_threads = 2
        self.net = ort.InferenceSession(str(MODELS / "yamnet.onnx"), o, providers=["CPUExecutionProvider"])
        self.input = self.net.get_inputs()[0].name
        self.names = class_names()
        self.idx = {n: i for i, n in enumerate(self.names)}

    def __call__(self, wave16k):
        return self.net.run(None, {self.input: wave16k.astype(np.float32)})[0][0]

    def mood(self, p, loudness=1.0):
        """Group the 521 scores into one of the palettes."""
        if loudness < 0.0008:
            return "quiet"
        g = lambda names: [float(p[self.idx[n]]) for n in names]
        music = float(p[self.idx["Music"]])
        best = {"speech": max(g(SPEECH)), "action": max(g(ACTION)), "nature": max(g(NATURE)), "music": music}
        top = max(best, key=best.get)
        if best[top] < 0.12:
            return "quiet"
        if top != "music":
            return top
        style = {k: sum(g(v)) for k, v in MUSIC.items()}
        s = max(style, key=style.get)
        return s if style[s] > 0.03 else "warm"


def to_rate(x, rate):
    """Resample to 16 kHz, which every sound model here expects."""
    if rate != 16000:
        n = 63
        k = np.arange(n) - n // 2
        h = np.sinc(2 * 7200 / rate * k) * np.hamming(n)
        x = np.convolve(x, h / h.sum(), "same")
        x = np.interp(np.arange(int(len(x) * 16000 / rate)) * rate / 16000, np.arange(len(x)), x)
    return x


def to_16k(x, rate):
    """Resample to the 16,000 samples a second that YAMNet expects."""
    x = to_rate(x, rate)[-WINDOW:]
    out = np.zeros(WINDOW, np.float32)
    out[WINDOW - len(x) :] = x
    return out


class Listener(threading.Thread):
    """Runs only while `wanted` is recent, so nothing is captured in other modes."""

    def __init__(self):
        super().__init__(daemon=True)
        self.rate, self.buf = 48000, np.zeros(96000, np.float32)
        self.last_audio = self.wanted = 0.0
        self.bands, self.peak = np.zeros(4), np.full(4, 1e-3)
        self.beat, self.flux_avg, self.low_prev = 0.0, 1e-4, 0.0
        self.mood, self._cand, self._votes, self.top, self.ms = "quiet", "quiet", 0, [], 0.0
        self.impact, self.quick = 0.0, False  # quick: answer twice as often, for games
        self.error, self.model, self.next_open = "", None, 0.0
        self.tempo, self.song, self.fresh, self.bright = Beat(), Mood(), [], 0.4
        self.pa = self.stream = None
        self.lock = threading.Lock()

    def want(self):
        self.wanted = time.monotonic()

    def feed(self, mono):
        with self.lock:
            n = min(len(mono), len(self.buf))
            self.buf = np.roll(self.buf, -n)
            self.buf[-n:] = mono[-n:]
            self.last_audio = time.monotonic()
            self.fresh = (self.fresh + [mono.copy()])[-60:]

    def _open(self):
        self.next_open = time.monotonic() + 5
        try:
            import pyaudiowpatch as pa

            self.pa = pa.PyAudio()
            d = self.pa.get_default_wasapi_loopback()
            ch, self.rate = int(d["maxInputChannels"]), int(d["defaultSampleRate"])
            self.buf, self.fresh = np.zeros(self.rate * 2, np.float32), []
            self.tempo.set_rate(self.rate)

            def cb(data, n, info, status):
                self.feed(np.frombuffer(data, np.float32).reshape(-1, ch).mean(1))
                return None, pa.paContinue

            self.stream = self.pa.open(
                format=pa.paFloat32,
                channels=ch,
                rate=self.rate,
                input=True,
                input_device_index=d["index"],
                frames_per_buffer=1024,
                stream_callback=cb,
            )
            self.opened, self.error = time.monotonic(), ""
        except Exception as e:
            self.error = f"Can't listen to the speakers: {e}"
            self._close()

    def _close(self):
        for f in (lambda: self.stream.close(), lambda: self.pa.terminate()):
            try:
                f()
            except Exception:
                pass
        self.stream = self.pa = None

    def analyse(self):
        """Update the four bands and the beat from the newest 2048 samples."""
        with self.lock:
            x, new, heard = self.buf[-2048:].copy(), self.fresh, self.last_audio
            self.fresh = []
        if new:
            if heard - self.tempo.end > 1.5 + sum(map(len, new)) / self.rate:
                self.tempo.reset()  # a pause: start counting afresh
            self.tempo.feed(np.concatenate(new), heard)
        if time.monotonic() - self.last_audio > 0.3:  # loopback sends nothing in silence
            x[:] = 0
        mag = np.abs(np.fft.rfft(x * np.hanning(2048))) / 512
        f = np.fft.rfftfreq(2048, 1 / self.rate)
        e = np.array([np.sqrt((mag[(f >= a) & (f < b)] ** 2).sum()) for a, b in BANDS])
        if e.sum() > 1e-4:
            self.bright += (float((e * [0, 0.33, 0.67, 1]).sum() / e.sum()) - self.bright) * 0.02
        self.peak = np.maximum(np.maximum(self.peak * 0.997, e), 2e-3)
        level = np.clip(e / self.peak, 0, 1)
        self.bands = np.where(level > self.bands, level, self.bands * 0.82 + level * 0.18)
        flux = max(0.0, e[0] - self.low_prev)
        self.beat = 1.0 if flux > self.flux_avg * 2.5 and flux > 0.004 else self.beat * 0.85
        self.flux_avg, self.low_prev = self.flux_avg * 0.96 + flux * 0.04, e[0]

    def recognise(self):
        """Ask the network what is playing and smooth its answer over time."""
        if self.model is None:
            self.model = SoundModel()
        with self.lock:
            x = self.buf[-int(self.rate * 1.0) :].copy()
        if time.monotonic() - self.last_audio > 0.5:
            x[:] = 0
        t = time.perf_counter()
        p = self.model(to_16k(x, self.rate))
        self.ms = (time.perf_counter() - t) * 1000
        self.impact = max(float(p[self.model.idx[n]]) for n in BLASTS)
        rms = float(np.sqrt((x**2).mean()))
        self.top = (
            []
            if rms < 0.0008
            else [[self.model.names[i], round(float(p[i]), 3)] for i in p.argsort()[::-1][:5]]
        )
        if rms > 0.0008 and p[self.model.idx["Music"]] > 0.2:
            with self.lock:
                long = self.buf.copy()
            self.song.update(
                long,
                self.rate,
                p,
                self.model.idx,
                self.tempo.bpm if self.tempo.sure > 0.25 else 0,
                self.bright,
            )
        m = self.model.mood(p, rms)
        self._votes = self._votes + 1 if m == self._cand else 1
        self._cand = m
        if self._votes >= (6 if self.quick else 3):  # hold 1.5 s before changing palette
            self.mood = m

    def run(self):
        next_ai = 0.0
        while True:
            now = time.monotonic()
            if now - self.wanted > 2:
                if self.stream:
                    self._close()
                time.sleep(0.2)
                continue
            if not self.stream and now >= self.next_open:
                self._open()
            # Reopen after a long gap, in case headphones were plugged in.
            if self.stream and now - max(self.last_audio, self.opened) > 8:
                self._close()
                self._open()
            self.analyse()
            if now >= next_ai:
                next_ai = now + (0.25 if self.quick else 0.5)
                try:
                    self.recognise()
                except Exception as e:
                    self.error = f"Sound model: {e}"
            time.sleep(1 / 40)


def colors(listener, sensitivity=1.0, flash=0.5, lead=0.04, now=None):
    """Colours from the song's mood, movement from its bands, flashes on the predicted beat."""
    now = time.monotonic() if now is None else now
    music = listener.mood in MUSIC
    pal = listener.song.palette() if music else np.array(PALETTES[listener.mood])
    lv = np.clip(listener.bands * sensitivity, 0, 1) ** 1.3
    sure = listener.tempo.sure if music and now - listener.tempo.end < 1.5 else 0
    if sure > 0.25:
        hit = listener.tempo.pulse(now, lead)
        # The look moves one zone along every four beats.
        pal = np.roll(pal, listener.tempo.phase(now + lead)[1] // 4 % 4, 0)
        c = pal * (0.08 + 0.55 * lv + 0.45 * hit * max(0.35, lv.max()))[:, None]
        return np.clip(c + hit * 0.35 * flash * lv.max(), 0, 1)
    c = pal * (0.10 + 0.90 * lv)[:, None]
    return np.clip(c + listener.beat * 0.6 * flash * lv[:, None], 0, 1)
