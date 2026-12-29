"""What the habit model knows about the moment. Window titles and keys are never kept. A
program's name is saved only when you save a look for a game."""

import ctypes
import math
import sys
import time

import psutil

APPS = ["browser", "code", "game", "media", "chat", "office", "other"]
NAMES = {
    "browser": "chrome msedge firefox brave opera",
    "code": "code devenv pycharm64 idea64 cursor sublime_text windowsterminal powershell cmd jupyter-lab unity",
    "game": "steam epicgameslauncher valorant-win64-shipping cs2 gta5 minecraft.windows robloxplayerbeta fortniteclient-win64-shipping",
    "media": "spotify vlc wmplayer music.ui video.ui netflix",
    "chat": "discord whatsapp telegram slack ms-teams teams zoom",
    "office": "winword excel powerpnt onenote acrobat notepad outlook olk",
}
LOOKUP = {n: k for k, v in NAMES.items() for n in v.split()}
PATHS = {}  # program name -> file, for its icon. Memory only.
SIZE = 6 + 3 + len(APPS)
WIN = sys.platform == "win32"

if WIN:
    from ctypes import wintypes as w

    U, K = ctypes.windll.user32, ctypes.windll.kernel32
    U.GetForegroundWindow.restype = w.HWND
    U.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    U.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    U.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    K.GetTickCount.restype = w.DWORD

    class LASTINPUT(ctypes.Structure):
        _fields_ = [("cbSize", w.UINT), ("dwTime", w.DWORD)]


def idle_seconds():
    """Seconds since the last key press or mouse move."""
    if not WIN:
        return 0.0
    i = LASTINPUT(ctypes.sizeof(LASTINPUT), 0)
    U.GetLastInputInfo(ctypes.byref(i))
    return ((K.GetTickCount() - i.dwTime) & 0xFFFFFFFF) / 1000


def foreground(previous=("other", "")):
    """The kind of app in front, and its program name."""
    if not WIN:
        return "other", ""
    try:
        h = U.GetForegroundWindow()
        # Our own window must not count, or teaching would always record "browser".
        title = ctypes.create_unicode_buffer(32)
        U.GetWindowTextW(h, title, 32)
        if title.value.startswith("Aurora LOQ"):
            return previous
        pid = w.DWORD()
        U.GetWindowThreadProcessId(h, ctypes.byref(pid))
        p = psutil.Process(pid.value)
        name = p.name().lower().removesuffix(".exe")
        if name not in PATHS:
            try:
                PATHS[name] = p.exe()
            except psutil.Error:
                PATHS[name] = ""
        if name in LOOKUP:
            return LOOKUP[name], name
        r = w.RECT()
        U.GetWindowRect(h, ctypes.byref(r))
        full = r.right - r.left >= U.GetSystemMetrics(0) and r.bottom - r.top >= U.GetSystemMetrics(1)
        return ("game" if full and name != "explorer" else "other"), name
    except Exception:
        return "other", ""


class Sensor:
    """Notices the time, the kind of app in front, processor load and activity."""

    def __init__(self):
        self.cpu, self.active, self.app, self.battery, self.next = 0.0, 0.0, "other", False, 0.0
        self.exe, self.known_games, self.locked = "", {}, False

    def update(self):
        """Take a new reading twice a second."""
        now = time.monotonic()
        if now < self.next:
            return
        self.next = now + 0.5
        self.cpu += (psutil.cpu_percent() / 100 - self.cpu) * 0.4
        self.active += ((idle_seconds() < 0.6) - self.active) * 0.05
        app, exe = foreground((self.app, self.exe))
        self.locked = exe == "lockapp"
        if not self.locked:
            self.app, self.exe = app, exe
        if self.exe in self.known_games:  # you saved a look for it
            self.app = "game"
        try:
            b = psutil.sensors_battery()
            self.battery = bool(b and not b.power_plugged)
        except Exception:
            self.battery = False

    def snapshot(self):
        t = time.localtime()
        return {
            "hour": t.tm_hour + t.tm_min / 60,
            "day": t.tm_wday,
            "cpu": round(self.cpu, 3),
            "active": round(self.active, 3),
            "battery": self.battery,
            "app": self.app,
        }


def vector(c):
    """Turn a reading into the numbers the habit network learns from."""
    h, d = c["hour"] * math.tau / 24, c["day"] * math.tau / 7
    return [
        math.sin(h),
        math.cos(h),
        math.sin(2 * h),
        math.cos(2 * h),
        0.5 * math.sin(d),
        0.5 * math.cos(d),
        c["cpu"],
        c["active"],
        float(c["battery"]),
        *[float(c["app"] == a) for a in APPS],
    ]
