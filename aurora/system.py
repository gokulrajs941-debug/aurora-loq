"""Heat, load, memory, battery and new notifications, and the alerts they cause."""

import math
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path

import numpy as np
import psutil

from . import sight
from .effects import X, ramp

WIN = sys.platform == "win32"
HOT = {"cpu": 95, "gpu": 86}  # degrees C, held for HOLD seconds
HOLD, REPEAT = 12, 180


class Thermal:
    """The processor's temperature from Windows' own counters, where the laptop offers it."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes as w

        self.c, self.pdh = ctypes, ctypes.WinDLL("pdh")

        class Value(ctypes.Structure):
            _fields_ = [("status", w.DWORD), ("value", ctypes.c_double)]

        class Item(ctypes.Structure):
            _fields_ = [("name", w.LPWSTR), ("v", Value)]

        self.Item, self.query, self.counter = Item, ctypes.c_void_p(), ctypes.c_void_p()
        p = ctypes.POINTER
        self.pdh.PdhOpenQueryW.argtypes = [w.LPCWSTR, ctypes.c_void_p, p(ctypes.c_void_p)]
        self.pdh.PdhAddEnglishCounterW.argtypes = [
            ctypes.c_void_p,
            w.LPCWSTR,
            ctypes.c_void_p,
            p(ctypes.c_void_p),
        ]
        self.pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
        self.pdh.PdhGetFormattedCounterArrayW.argtypes = [
            ctypes.c_void_p,
            w.DWORD,
            p(w.DWORD),
            p(w.DWORD),
            ctypes.c_void_p,
        ]
        self.DWORD = w.DWORD
        if self.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.query)) or self.pdh.PdhAddEnglishCounterW(
            self.query, r"\Thermal Zone Information(*)\Temperature", None, ctypes.byref(self.counter)
        ):
            raise OSError("no temperature counter")

    def read(self):
        """The hottest zone in Celsius, or None."""
        c = self.c
        if self.pdh.PdhCollectQueryData(self.query):
            return None
        size, n = self.DWORD(0), self.DWORD(0)
        double = 0x200
        self.pdh.PdhGetFormattedCounterArrayW(self.counter, double, c.byref(size), c.byref(n), None)
        if not size.value:
            return None
        buf = c.create_string_buffer(size.value)
        if self.pdh.PdhGetFormattedCounterArrayW(self.counter, double, c.byref(size), c.byref(n), buf):
            return None
        items = c.cast(buf, c.POINTER(self.Item))
        t = [items[i].v.value - 273.15 for i in range(n.value) if items[i].v.status in (0, 1)]
        t = [x for x in t if 10 < x < 120]
        return max(t) if t else None


class Moving:
    """Some laptops report one fixed temperature for ever. Believe a sensor only once it has moved."""

    def __init__(self):
        self.first, self.real = None, False

    def __call__(self, v):
        if v is None:
            return None
        if self.first is None:
            self.first = v
        self.real = self.real or abs(v - self.first) >= 1
        return v if self.real else None


class Gpu:
    """Temperature and load of an NVIDIA chip."""

    def __init__(self):
        import pynvml

        pynvml.nvmlInit()
        self.n, self.h = pynvml, pynvml.nvmlDeviceGetHandleByIndex(0)

    def read(self):
        return (
            self.n.nvmlDeviceGetTemperature(self.h, self.n.NVML_TEMPERATURE_GPU),
            self.n.nvmlDeviceGetUtilizationRates(self.h).gpu / 100,
        )

    def close(self):
        self.n.nvmlShutdown()


def last_notification():
    """The number of the newest pop-up. Its text, sender and time are never read."""
    p = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Notifications/wpndatabase.db"
    if not WIN or not p.exists():
        return None
    db = sqlite3.connect(f"{p.as_uri()}?mode=ro", uri=True, timeout=0.2)
    try:
        return db.execute("SELECT COALESCE(MAX(Id), 0) FROM Notification WHERE Type = 'toast'").fetchone()[0]
    finally:
        db.close()


class Alerts:
    """Decides when to warn. Kept apart from the reading so it can be tested."""

    def __init__(self):
        self.hot_since, self.told, self.battery_told, self.note = {}, {}, 101, None
        self.now_showing, self.until, self.began = None, 0.0, 0.0

    def show(self, kind, now, seconds):
        self.now_showing, self.began, self.until = kind, now, now + seconds

    def check(self, r, now, on, focused=False):
        """Start an alert if a new reading calls for one."""
        if on["alert_heat"]:
            for part, limit in HOT.items():
                t = r.get(part + "_temp")
                if t is None or t < limit:
                    self.hot_since.pop(part, None)
                elif (
                    now - self.hot_since.setdefault(part, now) >= HOLD
                    and now - self.told.get(part, -1e9) > REPEAT
                ):
                    self.told[part] = now
                    self.show("heat", now, 4)
        b = r.get("battery")
        if b is None or r.get("plugged"):
            self.battery_told = 101
        elif on["alert_battery"]:
            for step in (20, 10, 5):
                if b <= step < self.battery_told:
                    self.battery_told = step
                    self.show("battery", now, 5)
        note = r.get("note")
        if note is not None:
            if (
                self.note is not None
                and note > self.note
                and on["alert_notify"]
                and not focused
                and now >= self.until
            ):
                self.show("notify", now, 1.6)
            self.note = note

    def overlay(self, now, kind_of_sight="all"):
        """(colours, strength for each zone), or None. Each alert also has its own movement."""
        colors = sight.SETS[kind_of_sight]
        if now >= self.until:
            return None
        t = now - self.began
        if self.now_showing == "notify":
            a = np.exp(-((((X * 1.6 - 0.2) - (t * 1.5 - 0.5)) / 0.28) ** 2))
            return np.tile(colors["note"], (4, 1)), a
        if self.now_showing == "heat":  # a slow glow from the middle outwards
            a = 0.5 - 0.5 * np.cos((t - np.abs(X - 0.5) * 0.5) * math.tau)
            return np.tile(colors["heat"], (4, 1)), a
        if self.now_showing == "download":  # fills from the left, then fades
            return np.tile(colors["load"][0], (4, 1)), np.clip(t * 4 - np.arange(4), 0, 1) * min(
                1, max(0, (4 - t) / 1.5)
            )
        if self.now_showing == "event":  # the outer and inner zones take turns
            a = 0.5 - 0.5 * math.cos(t * math.tau / 1.6)
            return np.tile([0.65, 0.1, 1], (4, 1)), np.array([a, 1 - a, 1 - a, a])
        if self.now_showing == "tired":  # slow breathing, like a yawn
            return np.tile([1, 0.4, 0.05], (4, 1)), np.full(4, 0.5 - 0.5 * math.cos(t * math.tau / 4))
        a = np.full(4, 1.0 if t % 1.25 < 0.18 or 0.32 < t % 1.25 < 0.5 else 0.0)  # two short blinks
        return np.tile(colors["battery"], (4, 1)), a


class Monitor(threading.Thread):
    """Reads the laptop's sensors in the background."""

    def __init__(self, settings, focused):
        super().__init__(daemon=True)
        self.settings, self.focused, self.wanted = settings, focused, 0.0
        self.now, self.alerts, self.gpu, self.thermal = {}, Alerts(), None, None
        self.gpu_retry, self.moving, self.also = 0.0, Moving(), lambda now: None

    def read(self):
        """One set of readings. Anything missing is left out."""
        b = psutil.sensors_battery()
        r = {
            "cpu": psutil.cpu_percent() / 100,
            "memory": psutil.virtual_memory().percent / 100,
            "battery": round(b.percent) if b else None,
            "plugged": bool(b and b.power_plugged),
        }
        try:
            r["cpu_temp"] = self.moving(self.thermal.read()) if self.thermal else None
        except Exception:
            r["cpu_temp"] = None
        # Asking an NVIDIA chip for its temperature keeps it awake, so on battery it is left alone.
        try:
            if r["plugged"] or b is None:
                if self.gpu is None and time.monotonic() > self.gpu_retry:
                    self.gpu_retry = time.monotonic() + 120
                    self.gpu = Gpu()
                if self.gpu:
                    r["gpu_temp"], r["gpu"] = self.gpu.read()
            elif self.gpu:
                self.gpu.close()
                self.gpu = None
                self.gpu_retry = 0.0
        except Exception:
            self.gpu = None
        if self.settings["alert_notify"]:
            try:
                r["note"] = last_notification()
            except Exception:
                r["note"] = None
        return r

    def run(self):
        try:
            self.thermal = Thermal() if WIN else None
        except Exception:
            self.thermal = None
        while True:
            try:
                self.also(time.monotonic())
            except Exception as e:
                print("Watching failed:", type(e).__name__)
            busy = time.monotonic() - self.wanted < 3
            if busy or any(self.settings[k] for k in ("alert_heat", "alert_battery", "alert_notify")):
                try:
                    self.now = self.read()
                    self.alerts.check(self.now, time.monotonic(), self.settings, self.focused())
                except Exception as e:
                    self.now = {"error": str(e)}
            time.sleep(1 if busy or self.settings["alert_notify"] else 3)

    def info(self):
        return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in self.now.items() if k != "note"}

    def colors(self):
        """Zones: processor, graphics, memory, battery. Green is easy, red is hard at work or empty."""
        self.wanted = time.monotonic()
        r = self.now
        heat = lambda load, temp: max(load or 0, ((temp or 0) - 45) / 50)
        battery = r.get("battery")
        v = np.clip(
            [
                heat(r.get("cpu"), r.get("cpu_temp")),
                heat(r.get("gpu"), r.get("gpu_temp")),
                r.get("memory") or 0,
                1 - (100 if battery is None else battery) / 100,
            ],
            0,
            1,
        )
        load = sight.SETS[self.settings["sight"]]["load"]
        return ramp(load + load[-1:], v * 0.6)
