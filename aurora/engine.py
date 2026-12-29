"""Turns the current mode into colours thirty times a second."""
import json
import math
import threading
import time
from pathlib import Path

import numpy as np

from . import audio, context, effects, habits, hotkeys, keys, screen
from .device import Keyboard

FPS = 30
AI_MODES = ["autopilot", "sound", "screen", "habits", "typing"]
MODES = AI_MODES + list(effects.EFFECTS) + ["cpu"]
OWN_COLORS = {"static", "breathe", "wave", "aurora", "scanner", "rain", "heartbeat"}
# Seconds to glide to a new colour, before the user's smoothing setting.
GLIDE = {"habits": 1.2, "screen": 0.18, "sound": 0.05, "typing": 0.04, "cpu": 0.4}

DEFAULTS = {
    "on": True, "mode": "aurora", "colors": [[0, 150, 255], [0, 220, 170], [90, 90, 255], [200, 40, 255]],
    "brightness": 1.0, "speed": 1.0, "saturation": 1.0, "smoothing": 1.0, "direction": 1,
    "sensitivity": 1.0, "boost": 0.7, "floor": 0.12, "flash": 0.5, "idle_minutes": 5, "gains": [1.0, 1.0, 1.0], "allow_unlisted": False, "hotkeys": True,
    "profiles": {},
}
RANGE = {"brightness": (0, 1), "speed": (.1, 3), "saturation": (0, 1.6), "smoothing": (0, 4),
         "sensitivity": (.2, 3), "boost": (0, 1), "floor": (0, .6), "flash": (0, 1), "idle_minutes": (0, 60)}
PROFILE_KEYS = ["mode", "colors", "brightness", "speed", "saturation", "smoothing", "direction", "sensitivity",
                "boost", "floor", "flash"]


def lift(c, boost, floor):
    """Make dim zones brighter without changing their hue. Black stays black."""
    m = c.max(1, keepdims=True)
    goal = floor + (1 - floor) * m ** (1 / (1 + 2 * boost))
    goal = np.maximum(goal, m) * np.clip(m / 0.01, 0, 1)
    return np.clip(c * goal / np.maximum(m, 1e-6), 0, 1)


def _num(v, lo, hi):
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("not a number")
    return min(hi, max(lo, v))


def clean(changes):
    """Check settings that came from the page or from disk; raises ValueError."""
    out = {}
    for k, v in changes.items():
        if k in RANGE:
            out[k] = _num(v, *RANGE[k])
        elif k in ("on", "allow_unlisted", "hotkeys"):
            out[k] = bool(v)
        elif k == "mode":
            if v not in MODES:
                raise ValueError(f"unknown mode {v!r}")
            out[k] = v
        elif k == "direction":
            out[k] = 1 if float(v) >= 0 else -1
        elif k == "colors":
            if len(v) != 4 or any(len(c) != 3 for c in v):
                raise ValueError("colors must be four RGB values")
            out[k] = [[int(_num(x, 0, 255)) for x in c] for c in v]
        elif k == "gains":
            if len(v) != 3:
                raise ValueError("gains must be three numbers")
            out[k] = [_num(x, .2, 1) for x in v]
        else:
            raise ValueError(f"unknown setting {k!r}")
    return out


class Engine(threading.Thread):
    def __init__(self, folder, simulate=False):
        super().__init__(daemon=True)
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.s = json.loads(json.dumps(DEFAULTS))
        self.save_lock, self.dirty = threading.Lock(), 0.0
        self._load()
        self.kb = Keyboard(simulate, self.s["allow_unlisted"])
        self.ears, self.eyes, self.keys = audio.Listener(), screen.Watcher(), keys.KeyWatcher()
        self.sensor, self.habits = context.Sensor(), habits.Habits(self.folder)
        self.raw = np.zeros((4, 3))      # after gliding, before brightness
        self.shown = [[0, 0, 0]] * 4     # what the page draws
        self.active, self.why = self.s["mode"], ""
        self.phase, self.dim, self.running, self.error = 0.0, 1.0, True, ""
        self._auto, self._auto_since = "habits", 0.0
        self._blink, self.open_window = 0.0, lambda: None
        self.hotkeys = hotkeys.Hotkeys(self)
        self._guess, self._guess_at = np.zeros((4, 3)), 0.0

    # settings -----------------------------------------------------------
    @property
    def _file(self):
        return self.folder / "settings.json"

    def _load(self):
        try:
            d = json.loads(self._file.read_text("utf-8"))
            prof = d.pop("profiles", {})
            self.s.update(clean({k: v for k, v in d.items() if k in DEFAULTS}))
            self.s["profiles"] = {str(n)[:40]: clean(p) for n, p in prof.items()}
        except FileNotFoundError:
            pass
        except Exception as e:
            print("Settings were unreadable, using defaults:", e)

    def save(self):
        with self.save_lock:
            tmp = self._file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.s, indent=1), "utf-8")
            tmp.replace(self._file)
            self.dirty = 0.0

    def set(self, changes):
        c = clean(changes)
        self.s.update(c)
        if "allow_unlisted" in c:
            self.kb.allow_unlisted, self.kb.next_try = c["allow_unlisted"], 0.0
        self.dirty = time.monotonic()

    def profile(self, action, name):
        name = str(name).strip()[:40]
        if not name:
            raise ValueError("give the profile a name")
        if action == "save":
            self.s["profiles"][name] = {k: self.s[k] for k in PROFILE_KEYS}
        elif action == "apply":
            self.set(self.s["profiles"][name])
        elif action == "delete":
            self.s["profiles"].pop(name, None)
        else:
            raise ValueError("unknown action")
        self.save()

    def teach(self):
        """Teach the colours the user chose, or the ones on show if the mode makes its own."""
        z = np.array(self.s["colors"]) / 255 if self.s["mode"] in OWN_COLORS else self.raw
        self.habits.teach(self.sensor.snapshot(), z)

    def blink(self):
        self._blink = time.monotonic() + 0.3

    # colours ------------------------------------------------------------
    def choose(self):
        """Autopilot: rules on top of the models' readings, held for at least 4 s."""
        self.ears.want()
        app, mood = self.sensor.app, self.ears.mood
        if app == "game":
            pick, why = "screen", "a game is in front"
        elif mood in ("calm", "warm", "energetic"):
            pick, why = "sound", f"{mood} music is playing"
        elif app == "media":
            pick, why = "screen", "a player is in front"
        elif app in ("code", "office", "chat") and self.sensor.active > 0.25:
            pick, why = "typing", "you are typing"
        else:
            pick, why = "habits", "nothing special is going on"
        now = time.monotonic()
        if pick != self._auto and now - self._auto_since > 4:
            self._auto, self._auto_since, self.why = pick, now, why
        elif pick == self._auto:
            self.why = why
        return self._auto

    def target(self, mode, dt):
        if mode == "sound":
            self.ears.want()
            return audio.colors(self.ears, self.s["sensitivity"], self.s["flash"])
        if mode == "screen":
            self.eyes.want()
            return self.eyes.out
        if mode == "typing":
            self.keys.want()
            return self.keys.colors(dt)
        if mode == "habits":
            if time.monotonic() - self._guess_at > 1:
                self._guess, self._guess_at = self.habits.predict(self.sensor.snapshot()), time.monotonic()
            return self._guess
        if mode == "cpu":
            return effects.load_colors(self.sensor.cpu)
        return effects.EFFECTS[mode](self.phase, np.array(self.s["colors"]) / 255, self.s["direction"])

    def step(self, dt):
        s = self.s
        self.sensor.update()
        self.phase += dt * s["speed"]
        self.active = self.choose() if s["mode"] == "autopilot" else s["mode"]
        c = np.clip(self.target(self.active, dt), 0, 1)
        tau = GLIDE.get(self.active, 0.06) * s["smoothing"]
        self.raw = self.raw + (c - self.raw) * (1 - math.exp(-dt / tau) if tau > 0 else 1)

        grey = self.raw.mean(1, keepdims=True)
        out = np.clip(grey + (self.raw - grey) * s["saturation"], 0, 1)
        if self.active != "static":      # a fixed colour is shown exactly as chosen
            out = lift(out, s["boost"], s["floor"])
        away = s["idle_minutes"] > 0 and context.idle_seconds() > s["idle_minutes"] * 60
        goal = 0.0 if away or not s["on"] else 1.0
        self.dim += (goal - self.dim) * min(1, dt * 4)
        if abs(goal - self.dim) < 0.004:
            self.dim = goal
        out = out * s["brightness"] * self.dim * 255
        if time.monotonic() < self._blink:
            out = np.full((4, 3), 255.0)
        self.shown = out.round().astype(int).tolist()
        # White balance is for the real LEDs only, so the page keeps true colours.
        self.kb.write((out * s["gains"]).round().astype(int).tolist())

    def run(self):
        for t in (self.ears, self.eyes, self.keys, self.hotkeys):
            t.start()
        last = time.perf_counter()
        while self.running:
            now = time.perf_counter()
            dt, last = min(now - last, 0.2), now
            try:
                self.step(dt)
                self.error = ""
            except Exception as e:
                self.error = f"{type(e).__name__}: {e}"
            if self.dirty and time.monotonic() - self.dirty > 1:
                try:
                    self.save()
                except OSError as e:
                    self.error, self.dirty = f"Can't save settings: {e}", time.monotonic()
            time.sleep(max(0.001, 1 / FPS - (time.perf_counter() - now)))

    def stop(self):
        self.running = False
        if self.is_alive():
            self.join(2)
        self.save()
        self.kb.close()

    def info(self):
        h, r = self.habits, self.keys.rhythm
        return {"settings": self.s, "device": self.kb.status, "active": self.active, "why": self.why,
                "error": self.error, "hotkeys": self.hotkeys.info(), "context": self.sensor.snapshot(),
                "sound": {"mood": self.ears.mood, "top": self.ears.top, "ms": round(self.ears.ms, 1),
                          "error": self.ears.error},
                "screen": {"detail": self.eyes.detail, "ms": round(self.eyes.ms, 1), "error": self.eyes.error},
                "habits": {"count": len(h.examples), "loss": h.hist, "fit": h.fit, "busy": h.busy},
                "typing": {"rate": round(r.rate, 1), "normal": round(r.mean, 1),
                           "energy": round(r.energy, 2), "steady": round(r.steady, 2)}}
