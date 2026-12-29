"""Shortcuts that work in every app: Ctrl+Alt plus one key.

Windows itself watches for these combinations (RegisterHotKey), so this file
never sees any other key you press.
"""

import colorsys
import random
import sys
import threading
import time

WIN = sys.platform == "win32"
CTRL_ALT, NO_REPEAT, WM_HOTKEY = 0x3, 0x4000, 0x0312

# (key shown, Windows key code, action, what it does)
KEYS = [
    ("L", 0x4C, "power", "Lights on or off"),
    ("1", 0x31, "mode:autopilot", "Autopilot"),
    ("2", 0x32, "mode:sound", "Music"),
    ("3", 0x33, "mode:screen", "Screen"),
    ("4", 0x34, "mode:habits", "Habits"),
    ("5", 0x35, "mode:typing", "Typing"),
    ("6", 0x36, "mode:game", "Game"),
    ("7", 0x37, "mode:system", "System"),
    ("8", 0x38, "mode:webcam", "Webcam"),
    ("9", 0x39, "mode:sky", "Sky"),
    ("0", 0x30, "mode:apps", "App colours"),
    ("V", 0x56, "voice", "Hold and speak"),
    ("F", 0x46, "focus", "Focus timer on or off"),
    ("E", 0x45, "effect", "Next effect"),
    ("R", 0x52, "random", "Surprise colours"),
    ("+", 0xBB, "up", "Brighter"),
    ("-", 0xBD, "down", "Dimmer"),
    ("T", 0x54, "teach", "I like this now"),
    ("O", 0x4F, "window", "Open this window"),
]


def act(engine, action):
    """Carry out one action, whether it came from a key, a hand sign or your voice."""
    from .effects import EFFECTS
    from .engine import OWN_COLORS

    s = engine.settings
    if action == "power":
        engine.set({"on": not s["on"]})
    elif action.startswith("mode:"):
        engine.set({"mode": action[5:], "on": True})
    elif action == "effect":
        names = list(EFFECTS)
        i = names.index(s["mode"]) + 1 if s["mode"] in names else 0
        engine.set({"mode": names[i % len(names)], "on": True})
    elif action == "random":
        h, step = random.random(), random.choice((0.08, 0.12, 0.25, 0.33))
        c = [
            [round(255 * v) for v in colorsys.hsv_to_rgb((h + i * step) % 1, random.uniform(0.75, 1), 1)]
            for i in range(4)
        ]
        engine.set({"colors": c, "on": True, "mode": s["mode"] if s["mode"] in OWN_COLORS else "static"})
    elif action in ("up", "down"):
        engine.set({"brightness": round(s["brightness"] + (0.1 if action == "up" else -0.1), 2)})
    elif action == "teach":
        engine.teach()
        engine.blink()  # the window may be hidden, so the keys say yes
    elif action == "voice":
        engine.voice.by_key = engine.voice.start()  # run() below ends it when the key is let go
    elif action == "focus":
        engine.focus_timer(not engine.focus.phase)
    elif action == "off":
        engine.set({"on": False})
    elif action == "on":
        engine.set({"on": True})
    elif action == "full":
        engine.set({"brightness": 1, "on": True})
    elif action in ("faster", "slower"):
        engine.set({"speed": s["speed"] * (1.4 if action == "faster" else 0.7)})
    elif action in ("focus:start", "focus:stop"):
        engine.focus_timer(action == "focus:start")
    elif action == "window":
        engine.open_window()


class Hotkeys(threading.Thread):
    """Registers the Ctrl+Alt shortcuts with Windows."""

    def __init__(self, engine):
        super().__init__(daemon=True)
        self.engine, self.taken, self.on = engine, [], False

    def info(self):
        return {"keys": [[k, text, k in self.taken] for k, _, _, text in KEYS], "available": WIN}

    def run(self):
        """Wait for shortcuts, and register or release them when the setting changes."""
        if not WIN:
            return
        import ctypes
        from ctypes import wintypes as w

        u, msg = ctypes.windll.user32, w.MSG()
        u.RegisterHotKey.argtypes = [w.HWND, ctypes.c_int, w.UINT, w.UINT]
        u.UnregisterHotKey.argtypes = [w.HWND, ctypes.c_int]
        u.GetAsyncKeyState.argtypes, u.GetAsyncKeyState.restype = [ctypes.c_int], ctypes.c_short
        u.PeekMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]
        # Everything happens on this thread, because Windows ties hotkeys to it.
        while self.engine.running:
            want = self.engine.settings["hotkeys"]
            if want != self.on:
                self.taken = []
                for i, (k, code, action, _) in enumerate(KEYS, 1):
                    if not want:
                        u.UnregisterHotKey(None, i)
                    elif not u.RegisterHotKey(
                        None, i, CTRL_ALT | (0 if action in ("up", "down") else NO_REPEAT), code
                    ):
                        self.taken.append(k)
                self.on = want
            while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == WM_HOTKEY and 1 <= msg.wParam <= len(KEYS):
                    try:
                        act(self.engine, KEYS[msg.wParam - 1][2])
                    except Exception as e:
                        print("Shortcut failed:", e)
            if self.engine.voice.by_key and not u.GetAsyncKeyState(0x56) & 0x8000:
                self.engine.voice.by_key = False
                self.engine.voice.stop()
            time.sleep(0.03)
        for i in range(1, len(KEYS) + 1):
            u.UnregisterHotKey(None, i)
