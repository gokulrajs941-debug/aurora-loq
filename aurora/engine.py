"""Turns the current mode into colours thirty times a second."""

import colorsys
import json
import math
import threading
import time
from pathlib import Path

import numpy as np

from . import (
    apps,
    audio,
    chat,
    coach,
    context,
    day,
    effects,
    focus,
    game,
    habits,
    hotkeys,
    keys,
    looks,
    play,
    plugins,
    remote,
    screen,
    sight,
    sky,
    speech,
    stats,
    system,
    timer,
    update,
    vision,
    words,
)
from .device import Keyboard

FPS = 30
AI_MODES = ["autopilot", "sound", "screen", "habits", "typing", "game", "system", "webcam", "sky", "apps"]
MODES = AI_MODES + list(effects.EFFECTS) + ["cpu", "custom", "plugin"]
OWN_COLORS = {"static", "breathe", "wave", "aurora", "scanner", "rain", "heartbeat"}
# Seconds to glide to a new colour, before the user's smoothing setting.
GLIDE = {
    "habits": 1.2,
    "screen": 0.18,
    "sound": 0.05,
    "typing": 0.04,
    "cpu": 0.4,
    "game": 0.12,
    "system": 0.8,
    "focus": 0.3,
    "webcam": 0.6,
    "sky": 0.5,
    "apps": 0.35,
    "custom": 0.0,
    "play": 0.0,
    "plugin": 0.0,
    "countdown": 0.1,
}
EXACT = {
    "static",
    "system",
    "focus",
    "custom",
    "play",
    "plugin",
    "countdown",
}  # shown as they are, without Boost
MADE = {"sound", "screen", "game", "webcam", "sky", "apps"}  # colours nobody chose by hand

DEFAULTS = {
    "on": True,
    "mode": "aurora",
    "colors": [[0, 150, 255], [0, 220, 170], [90, 90, 255], [200, 40, 255]],
    "brightness": 1.0,
    "speed": 1.0,
    "saturation": 1.0,
    "smoothing": 1.0,
    "direction": 1,
    "sensitivity": 1.0,
    "boost": 0.7,
    "floor": 0.12,
    "flash": 0.5,
    "idle_minutes": 5,
    "gains": [1.0, 1.0, 1.0],
    "allow_unlisted": False,
    "hotkeys": True,
    "auto_update": True,
    "alert_heat": True,
    "alert_battery": True,
    "alert_notify": True,
    "focus_minutes": 25,
    "break_minutes": 5,
    "games": {},
    "beat_lead": 0.04,
    "custom": "",
    "customs": {},
    "place": {},
    "schedule": [],
    "smart_sleep": True,
    "coach": False,
    "best": {},
    "sight": "all",
    "apps": {},
    "remote": False,
    "downloads": True,
    "remind_minutes": 10,
    "plugin": "",
    "plugin_ok": {},
    "profiles": {},
}
RANGE = {
    "brightness": (0, 1),
    "speed": (0.1, 3),
    "saturation": (0, 1.6),
    "smoothing": (0, 4),
    "sensitivity": (0.2, 3),
    "boost": (0, 1),
    "floor": (0, 0.6),
    "flash": (0, 1),
    "idle_minutes": (0, 60),
    "beat_lead": (-0.2, 0.3),
    "focus_minutes": (1, 120),
    "break_minutes": (1, 60),
    "remind_minutes": (1, 60),
}
PROFILE_KEYS = [
    "mode",
    "colors",
    "brightness",
    "speed",
    "saturation",
    "smoothing",
    "direction",
    "sensitivity",
    "boost",
    "floor",
    "flash",
]


def lift(c, boost, floor):
    """Make dim zones brighter without changing their hue. Black stays black."""
    m = c.max(1, keepdims=True)
    goal = floor + (1 - floor) * m ** (1 / (1 + 2 * boost))
    goal = np.maximum(goal, m) * np.clip(m / 0.01, 0, 1)
    return np.clip(c * goal / np.maximum(m, 1e-6), 0, 1)


def _num(v, lo, hi):
    """A real number kept inside its limits."""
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
        elif k in (
            "on",
            "allow_unlisted",
            "hotkeys",
            "auto_update",
            "smart_sleep",
            "coach",
            "remote",
            "downloads",
            "alert_heat",
            "alert_battery",
            "alert_notify",
        ):
            out[k] = bool(v)
        elif k == "mode":
            if v not in MODES:
                raise ValueError(f"unknown mode {v!r}")
            out[k] = v
        elif k == "best":
            out[k] = {g: int(_num(v[g], 0, 1e5)) for g in ("reaction", "memory") if g in v}
        elif k == "sight":
            if v not in sight.CHOICES:
                raise ValueError("unknown kind of sight")
            out[k] = v
        elif k == "place":
            out[k] = (
                {
                    "name": str(v["name"])[:60],
                    "lat": _num(v["lat"], -90, 90),
                    "lon": _num(v["lon"], -180, 180),
                }
                if v
                else {}
            )
        elif k == "apps":
            out[k] = {str(n)[:80]: clean({"colors": c})["colors"] for n, c in list(v.items())[:200]}
        elif k == "schedule":
            out[k] = [entry(e) for e in v[:30]]
        elif k in ("custom", "plugin"):
            out[k] = str(v)[:80]
        elif k == "plugin_ok":
            out[k] = {str(n)[:80]: str(c)[:64] for n, c in list(v.items())[:50]}
        elif k == "direction":
            out[k] = 1 if float(v) >= 0 else -1
        elif k == "colors":
            if len(v) != 4 or any(len(c) != 3 for c in v):
                raise ValueError("colors must be four RGB values")
            out[k] = [[int(_num(x, 0, 255)) for x in c] for c in v]
        elif k == "gains":
            if len(v) != 3:
                raise ValueError("gains must be three numbers")
            out[k] = [_num(x, 0.2, 1) for x in v]
        else:
            raise ValueError(f"unknown setting {k!r}")
    return out


def entry(e):
    """Check one line of the daily schedule."""
    h, m = str(e["at"]).split(":")
    do, days = str(e["do"])[:60], sorted({int(d) for d in e["days"]} & set(range(7)))
    if not days:
        raise ValueError("Choose at least one day.")
    if do != "off" and not do.startswith("profile:") and do.removeprefix("mode:") not in MODES:
        raise ValueError("Choose what should happen.")
    return {"at": f"{int(_num(h, 0, 23)):02d}:{int(_num(m, 0, 59)):02d}", "days": days, "do": do}


def animation(d):
    """Check an effect that came from the effect maker, from disk or from a friend."""
    frames = d["frames"]
    if not 1 <= len(frames) <= 32:
        raise ValueError("an effect needs 1 to 32 steps")
    return {
        "frames": [clean({"colors": f})["colors"] for f in frames],
        "step": _num(d["step"], 0.05, 5),
        "smooth": bool(d.get("smooth")),
    }


class Engine(threading.Thread):
    """Owns the settings and turns the chosen mode into colours, 30 times a second."""

    def __init__(self, folder, simulate=False):
        super().__init__(daemon=True)
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.settings = json.loads(json.dumps(DEFAULTS))
        self.save_lock, self.dirty = threading.Lock(), 0.0
        self._load()
        self.keyboard = Keyboard(simulate, self.settings["allow_unlisted"])
        self.ears, self.eyes, self.keys = audio.Listener(), screen.Watcher(), keys.KeyWatcher()
        self.sensor, self.habits = context.Sensor(), habits.Habits(self.folder)
        self.raw = np.zeros((4, 3))  # after gliding, before brightness
        self.shown = [[0, 0, 0]] * 4  # what the page draws
        self.active, self.why = self.settings["mode"], ""
        self.phase, self.dim, self.running, self.error = 0.0, 1.0, True, ""
        self._auto, self._auto_since = "habits", 0.0
        self._blink, self.open_window = 0.0, lambda: None
        self.hotkeys = hotkeys.Hotkeys(self)
        self.focus, self.reactions = focus.Focus(), game.Reactions()
        self.monitor = system.Monitor(self.settings, lambda: self.focus.phase == "work")
        self.voice, self.language = speech.Voice(self.folder, self.obey), None
        self.language_lock = threading.Lock()
        self.viewers, self.tray_error, self.updater = 0, "", update.Updater(self)
        self.sensor.known_games = self.settings["games"]
        self.camera = vision.Camera(self.gesture)
        self.sky, self.apps, self.sleeper, self.clock = (
            sky.Sky(self.settings),
            apps.Apps(self.settings),
            day.Sleeper(self.folder),
            time.time(),
        )
        self.happened = ""
        self.arcade, self.coach, self.helper = play.Arcade(), coach.Coach(self.folder), chat.Helper(self)
        self.downloads = timer.Downloads()
        self.countdown, self.calendar = timer.Countdown(), timer.Calendar(self.folder)
        self.plugins, self.remote = (
            plugins.Plugins(self.folder, lambda: self.settings["plugin_ok"]),
            remote.Remote(self),
        )
        self.monitor.also = self.watch
        self.stats, self.trying, self.trying_until = stats.Stats(self.folder), None, 0.0
        self._guess, self._guess_at = np.zeros((4, 3)), 0.0

    # settings -----------------------------------------------------------
    @property
    def _file(self):
        return self.folder / "settings.json"

    def _load(self):
        try:
            d = json.loads(self._file.read_text("utf-8"))
            prof, games = d.pop("profiles", {}), d.pop("games", {})
            self.settings["customs"] = {str(n)[:40]: animation(a) for n, a in d.pop("customs", {}).items()}
            self.settings.update(clean({k: v for k, v in d.items() if k in DEFAULTS}))
            self.settings["profiles"] = {str(n)[:40]: clean(p) for n, p in prof.items()}
            self.settings["games"] = {str(n)[:80]: clean(g) for n, g in games.items()}
        except FileNotFoundError:
            pass
        except Exception as e:
            print("Settings were unreadable, using defaults:", e)

    def save(self):
        with self.save_lock:
            tmp = self._file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.settings, indent=1), "utf-8")
            tmp.replace(self._file)
            self.dirty = 0.0

    def set(self, changes):
        """Check changed settings, apply them, and save them a moment later."""
        c = clean(changes)
        self.settings.update(c)
        if "allow_unlisted" in c:
            self.keyboard.allow_unlisted, self.keyboard.next_try = c["allow_unlisted"], 0.0
        self.dirty = time.monotonic()

    def profile(self, action, name):
        """Save, apply or delete a named setup."""
        name = str(name).strip()[:40]
        if not name:
            raise ValueError("give the profile a name")
        if action == "save":
            self.settings["profiles"][name] = {k: self.settings[k] for k in PROFILE_KEYS}
        elif action == "apply":
            self.set(self.settings["profiles"][name])
        elif action == "delete":
            self.settings["profiles"].pop(name, None)
        else:
            raise ValueError("unknown action")
        self.save()

    def custom(self, d):
        """The effect maker: save, try or delete an animation. Also shares any look, or loads a friend's."""
        do, name, customs = d.get("do"), str(d.get("name", "")).strip()[:40], self.settings["customs"]
        if do == "try":
            self.trying, self.trying_until = animation(d["effect"]), time.monotonic() + 4
            return name
        if do == "share":
            look = (
                customs.get(name)
                if d.get("effect")
                else self.settings["profiles"].get(name)
                if name
                else {k: self.settings[k] for k in PROFILE_KEYS}
            )
            if not look or look.get("mode") == "custom":
                raise ValueError("Share this one from the effect maker.")
            return looks.share(name or "Shared look", look)
        if do == "save":
            if not name:
                raise ValueError("Give the effect a name.")
            if name not in customs and len(customs) >= 60:
                raise ValueError("Delete an effect first. 60 is the most.")
            customs[name] = animation(d["effect"])
            self.set({"mode": "custom", "custom": name, "on": True})
        elif do == "delete":
            customs.pop(name, None)
            if self.settings["mode"] == "custom" and self.settings["custom"] == name:
                self.set({"mode": "aurora"})
        elif do == "load":
            name, look = looks.unshare(d["code"])
            moving = "frames" in look
            look = animation(look) if moving else clean({k: v for k, v in look.items() if k in PROFILE_KEYS})
            box, base, n = customs if moving else self.settings["profiles"], name, 2
            while name in box:  # never write over one of yours
                name, n = f"{base[:36]} {n}", n + 1
            box[name] = look
            self.set({"mode": "custom", "custom": name, "on": True} if moving else {**look, "on": True})
        else:
            raise ValueError("unknown action")
        self.save()
        return name

    def teach(self):
        """Teach the colours the user chose, or the ones on show if the mode makes its own."""
        z = np.array(self.settings["colors"]) / 255 if self.settings["mode"] in OWN_COLORS else self.raw
        self.habits.teach(self.sensor.snapshot(), z)

    def game_look(self, action, name=""):
        """Save the current colours and effect for the game in front, or forget a game."""
        if action == "save":
            name = self.sensor.exe
            if not name:
                raise ValueError("Open the game first, then come back here and save.")
            mode = self.settings["mode"] if self.settings["mode"] in OWN_COLORS else "static"
            self.settings["games"][name[:80]] = {
                "mode": mode,
                "colors": [list(c) for c in self.settings["colors"]],
                "speed": self.settings["speed"],
            }
        elif action == "delete":
            self.settings["games"].pop(name, None)
        else:
            raise ValueError("unknown action")
        self.save()

    def focus_timer(self, on):
        if on:
            self.countdown.stop()
            self.focus.start(self.settings["focus_minutes"], self.settings["break_minutes"])
            self.set({"on": True})
        else:
            self.focus.stop()

    def count(self, seconds=0, label=""):
        """Start a countdown, or stop it with 0."""
        if seconds:
            self.focus.stop()
            self.countdown.start(_num(seconds, 5, 86400), label)
            self.set({"on": True})
        else:
            self.countdown.stop()

    def watch(self, now):
        """Runs beside the system monitor: the calendar and finished downloads."""
        if self.settings["downloads"] and self.downloads.look(now):
            self.monitor.alerts.show("download", now, 4)
        title = self.calendar.check(self.settings["remind_minutes"])
        if title:
            self.happened = title
            self.monitor.alerts.show("event", now, 10)

    def plugin(self, d):
        """Read, allow, forbid, play or add a plugin file. Returns its source for 'read'."""
        do, ok = d.get("do"), dict(self.settings["plugin_ok"])
        if do == "folder":
            return self.plugins.open_folder()
        name = str(d.get("file", ""))
        path = self.plugins.path(name)
        if do == "add":
            source = str(d["source"])
            if path.exists():
                raise ValueError("You already have a plugin with this file name.")
            if len(source) > 60000:
                raise ValueError("This file is too big for a plugin.")
            path.write_bytes(source.encode())
        elif do == "read":
            source = path.read_bytes()
            return {"source": source.decode("utf-8", "replace"), "sum": self.plugins.checksum(path)}
        elif do == "allow":  # only the exact text that was shown to you
            if d.get("sum") != self.plugins.checksum(path):
                raise ValueError("The file changed. Read it again first.")
            ok[name] = d["sum"]
            self.set({"plugin_ok": ok, "plugin": name, "mode": "plugin", "on": True})
        elif do == "play" and name in ok:
            self.set({"plugin": name, "mode": "plugin", "on": True})
        elif do == "forbid":
            ok.pop(name, None)
            self.set(
                {
                    "plugin_ok": ok,
                    **(
                        {"mode": "aurora"}
                        if self.settings["mode"] == "plugin" and self.settings["plugin"] == name
                        else {}
                    ),
                }
            )
        else:
            raise ValueError("unknown action")
        self.plugins.forget(name)

    def lang(self):
        with self.language_lock:
            if self.language is None:
                self.language = words.Language()
            return self.language

    def picture(self, text):
        """Settings that match a phrase, and what the language model saw in it."""
        d = self.lang().describe(words.phrase(text))
        if not d:
            raise ValueError("I couldn't picture that. Try something like: rainy night in Tokyo.")
        change = {"mode": d["effect"], "on": True}
        if d["colors"]:
            change["colors"] = d["colors"]
        return change, ", ".join(d["found"])

    def photo(self, pixels):
        """Colours for the keys from a small copy of a picture: N rows of red, green, blue."""
        px = np.asarray(pixels, float).reshape(-1, 3) / 255
        if not 16 <= len(px) <= 10000 or not np.isfinite(px).all():
            raise ValueError("I couldn't read that picture.")
        c, share = screen.kmeans(px, screen.seed(px))
        vivid = share * (0.15 + np.ptp(c, axis=1))
        pick = c[vivid.argsort()[::-1][:4]]
        pick = np.concatenate([pick, pick])[:4]
        pick = pick[np.argsort([colorsys.rgb_to_hsv(*p)[0] for p in pick])]
        pick = pick - pick.min(1, keepdims=True) * 0.6  # LEDs wash out, so take some grey away
        pick = (
            pick
            / np.maximum(pick.max(1, keepdims=True), 0.02)
            * np.clip(pick.max(1, keepdims=True) * 1.6, 0.35, 1)
        )
        # A picture full of different colours moves, a quiet one stays still.
        busy = float(np.ptp(c, axis=1).mean() + c.std(0).mean())
        self.focus.stop()
        self.set(
            {
                "colors": (pick * 255).clip(0, 255).tolist(),
                "mode": "aurora" if busy > 0.55 else "static",
                "on": True,
            }
        )
        return "Your picture is on the keys" + (
            ", moving because it is so colourful." if busy > 0.55 else "."
        )

    def arcade_press(self, zone):
        """Pass a key press to the game and remember a new best score."""
        a = self.arcade
        was = a.state
        a.press(zone)
        if a.state == "over" and was != "over" and a.counts:
            best = self.settings["best"].get(a.game)
            if best is None or (a.score < best if a.game == "reaction" else a.score > best):
                self.set({"best": {**self.settings["best"], a.game: a.score}})
                a.note += ", your best!"

    def obey(self, text, spoken=True):
        """Anything typed or said to the app."""
        text = str(text)[:200]
        if spoken:
            text = words.repair(text)
        return self.helper.reply(text)

    def town(self, name):
        name = str(name).strip()[:60]
        self.set({"place": sky.find_town(name) if name else {}})

    def app_look(self, action, name=""):
        """Save the current colours for the app in front, or forget an app."""
        mine = dict(self.settings["apps"])
        if action == "save":
            if not self.sensor.exe:
                raise ValueError("Open the app first, then come back here and save.")
            mine[self.sensor.exe] = [list(c) for c in self.settings["colors"]]
        else:
            mine.pop(name, None)
        self.settings["apps"] = mine
        self.save()

    def follow_schedule(self):
        """Do what the daily schedule says for the minutes since the last look."""
        before, self.clock = self.clock, time.time()
        for e in day.due(self.settings["schedule"], before, self.clock):
            do = e["do"]
            if do == "off":
                self.set({"on": False})
            elif do.startswith("mode:"):
                self.set({"mode": do[5:], "on": True})
            elif do[8:] in self.settings["profiles"]:
                self.set({**self.settings["profiles"][do[8:]], "on": True})
            self.happened = f"{e['at']} {do.split(':', 1)[-1]}"

    def gesture(self, action):
        hotkeys.act(self, action)
        self.blink()

    def blink(self):
        self._blink = time.monotonic() + 0.3

    # colours ------------------------------------------------------------
    def choose(self):
        """Autopilot: rules on top of the models' readings, held for at least 4 s."""
        self.ears.want()
        app, mood = self.sensor.app, self.ears.mood
        if app == "game":
            pick, why = "game", "a game is in front"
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
        """The colours a mode wants right now, before smoothing and brightness."""
        if mode == "sound":
            self.ears.want()
            return audio.colors(
                self.ears, self.settings["sensitivity"], self.settings["flash"], self.settings["beat_lead"]
            )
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
        if mode == "game":
            self.eyes.want()
            self.ears.want()
            look = self.settings["games"].get(self.sensor.exe)
            c = (
                effects.EFFECTS[look["mode"]](
                    self.phase * look["speed"] / self.settings["speed"],
                    np.array(look["colors"]) / 255,
                    self.settings["direction"],
                )
                if look
                else self.eyes.out
            )
            self.reactions.blast(self.ears.impact, self.ears.beat, dt)
            return c
        if mode == "system":
            return self.monitor.colors()
        if mode == "focus":
            return self.focus.colors()
        if mode == "webcam":
            return (
                self.camera.colors() if self.camera.live else np.array(self.settings["colors"]) / 255 * 0.35
            )
        if mode == "play":
            return self.arcade.colors(time.monotonic())
        if mode == "countdown":
            return self.countdown.colors(np.array(self.settings["colors"]) / 255, time.monotonic())
        if mode == "plugin":
            hour = time.localtime()
            c = self.plugins.run(
                self.settings["plugin"],
                self.phase,
                np.array(self.settings["colors"]) / 255,
                {
                    "cpu": float(self.sensor.cpu),
                    "beat": float(self.ears.tempo.pulse(time.monotonic(), self.settings["beat_lead"])),
                    "bands": [float(x) for x in self.ears.bands],
                    "hour": hour.tm_hour + hour.tm_min / 60,
                },
            )
            self.ears.want()
            return np.array(self.settings["colors"]) / 255 if c is None else c
        if mode == "sky":
            return self.sky.colors(self.phase)
        if mode == "apps":
            return self.apps.colors(self.sensor.exe, context.PATHS.get(self.sensor.exe, ""))
        if mode == "custom":
            a = (
                self.trying
                if time.monotonic() < self.trying_until
                else self.settings["customs"].get(self.settings["custom"])
            )
            return looks.play(a, self.phase) if a else np.array(self.settings["colors"]) / 255
        if mode == "cpu":
            return effects.load_colors(self.sensor.cpu)
        return effects.EFFECTS[mode](
            self.phase, np.array(self.settings["colors"]) / 255, self.settings["direction"]
        )

    def step(self, dt):
        """Work out and send one frame of light."""
        s = self.settings
        self.sensor.update()
        self.phase += dt * s["speed"]
        self.focus.update()
        if time.time() // 60 != self.clock // 60:
            self.follow_schedule()
        self.active = (
            "focus"
            if self.focus.phase
            else "countdown"
            if self.countdown.on
            else self.choose()
            if s["mode"] == "autopilot"
            else s["mode"]
        )
        if time.monotonic() < self.trying_until:
            self.active = "custom"
        if self.arcade.game:
            self.active = "play"
        self.keys.coach = self.coach if s["coach"] else None
        if s["coach"]:
            self.keys.want()
            if self.coach.turn(time.time()):
                self.monitor.alerts.show("tired", time.monotonic(), 8)
        self.ears.quick = self.active == "game"
        c = np.clip(self.target(self.active, dt), 0, 1)
        tau = GLIDE.get(self.active, 0.06) * s["smoothing"]
        self.raw = self.raw + (c - self.raw) * (1 - math.exp(-dt / tau) if tau > 0 else 1)

        grey = self.raw.mean(1, keepdims=True)
        out = np.clip(grey + (self.raw - grey) * s["saturation"], 0, 1)
        if self.active not in EXACT:
            out = lift(out, s["boost"], s["floor"])
        if self.active == "game":
            out = self.reactions.apply(
                out, self.eyes.danger.level, time.monotonic(), sight.SETS[s["sight"]]["danger"]
            )
        if self.active in MADE:
            out = sight.shift(out, s["sight"])
        c = self.camera
        watching = (
            self.active in ("screen", "game", "sound")
            and time.monotonic() - self.ears.last_audio < 3
            or self.sensor.app in ("game", "media")
        )
        light = self.sleeper.update(
            context.idle_seconds(),
            s["idle_minutes"] * 60,
            s["smart_sleep"],
            watching,
            time.monotonic() - c.seen if c.live else None,
            self.sensor.locked,
        )
        goal = (
            0.0
            if not s["on"]
            else 1.0
            if self.focus.phase or self.countdown.on or self.arcade.game
            else light
        )
        self.dim += (goal - self.dim) * min(1, dt * 4)
        if abs(goal - self.dim) < 0.004:
            self.dim = goal
        if self.dim > 0.5:
            self.stats.add(self.active, dt)
        out = out * s["brightness"] * self.dim * 255
        now = time.monotonic()
        warning = self.monitor.alerts.overlay(now, s["sight"]) if s["on"] else None
        if warning:  # shown even while the keys sleep
            c, a = warning
            out = out + (c * 255 * max(s["brightness"], 0.4) - out) * a[:, None]
        if self.voice.state in ("listening", "thinking"):
            a = (
                0.35 + 0.65 * max(self.voice.level * 8, 0.5 + 0.5 * math.sin(now * 9))
                if self.voice.state == "listening"
                else 0.35
            )
            out = np.tile([0, 200, 255], (4, 1)) * min(1, a)
        if now < self._blink:
            out = np.full((4, 3), 255.0)
        self.shown = out.round().astype(int).tolist()
        # White balance is for the real LEDs only, so the page keeps true colours.
        self.keyboard.write((out * s["gains"]).round().astype(int).tolist())

    def run(self):
        """The main loop. An error in one frame is reported and the lights go on."""
        for t in (
            self.ears,
            self.eyes,
            self.keys,
            self.hotkeys,
            self.monitor,
            self.updater,
            self.camera,
            self.remote,
        ):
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
        """Save everything and let go of the keyboard."""
        self.running = False
        if self.is_alive():
            self.join(2)
        self.camera.on = False
        self.remote.stop()
        self.stats.save()
        self.coach.save()
        self.save()
        self.keyboard.close()

    def info(self):
        h, r = self.habits, self.keys.rhythm
        return {
            "settings": self.settings,
            "device": self.keyboard.status,
            "active": self.active,
            "why": self.why,
            "error": self.error,
            "hotkeys": self.hotkeys.info(),
            "context": self.sensor.snapshot(),
            "update": self.updater.info(),
            "tray_error": self.tray_error,
            "camera": self.camera.info(),
            "sky": self.sky.info(),
            "sleep": self.sleeper.info(),
            "app": self.sensor.exe,
            "play": self.arcade.info(),
            "coach": self.coach.info(),
            "countdown": self.countdown.info(),
            "downloads": self.downloads.info(),
            "calendar": self.calendar.info(),
            "remote": self.remote.info(),
            "plugins": self.plugins.files(),
            "voice": self.voice.info(),
            "focus": self.focus.info(),
            "system": self.monitor.info(),
            "alert": self.monitor.alerts.now_showing
            if time.monotonic() < self.monitor.alerts.until
            else None,
            "game": {
                "exe": self.sensor.exe,
                "danger": round(self.eyes.danger.level, 2),
                "blast": round(self.reactions.flash, 2),
                "error": self.eyes.error or self.ears.error,
            },
            "sound": {
                "mood": self.ears.mood,
                "top": self.ears.top,
                "ms": round(self.ears.ms, 1),
                "bpm": round(self.ears.tempo.bpm),
                "sure": round(self.ears.tempo.sure, 2),
                "feel": self.ears.song.word(),
                "key": self.ears.song.name,
                "error": self.ears.error,
            },
            "screen": {"detail": self.eyes.detail, "ms": round(self.eyes.ms, 1), "error": self.eyes.error},
            "habits": {"count": len(h.examples), "loss": h.hist, "fit": h.fit, "busy": h.busy},
            "typing": {
                "rate": round(r.rate, 1),
                "normal": round(r.mean, 1),
                "energy": round(r.energy, 2),
                "steady": round(r.steady, 2),
            },
        }
