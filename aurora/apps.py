"""App colours: a look for the program in front, from a short list or from the program's own icon."""

import sys
import threading

import numpy as np

KNOWN = {
    n: c
    for c, names in {
        "007acc 1f9cf0 1f9cf0 0065a9": "code",
        "1db954 1ed760 1ed760 0f8a3a": "spotify",
        "5865f2 7983ff 7983ff 404eed": "discord",
        "ea4335 fbbc05 34a853 4285f4": "chrome",
        "0f6cbd 28c7a0 35c1f1 0c59a4": "msedge",
        "ff7139 ff3750 a02bff ffbd4f": "firefox",
        "fb542b ff7a45 ff7a45 fb542b": "brave",
        "25d366 25d366 128c7e 128c7e": "whatsapp whatsapp.root",
        "2aabee 2aabee 229ed9 229ed9": "telegram",
        "185abd 2b7cd3 41a5ee 185abd": "winword",
        "107c41 21a366 33c481 107c41": "excel",
        "c43e1c ed6c47 ff8f6b c43e1c": "powerpnt",
        "0a4fa8 1a9fff 1a9fff 0a4fa8": "steam",
        "ff8800 ff8800 ffb84d ff8800": "vlc",
        "21d789 087cfa fcf84a 21d789": "pycharm64",
        "2d8cff 2d8cff 0b5cff 0b5cff": "zoom",
        "5b5fc7 7b83eb 7b83eb 5b5fc7": "ms-teams teams",
        "00d4ff 7b2ff7 7b2ff7 00d4ff": "windowsterminal powershell cmd",
        "001e36 31a8ff 31a8ff 001e36": "photoshop",
        "e50914 e50914 b20710 e50914": "netflix",
        "0063b1 00b7c3 00b7c3 0063b1": "explorer",
    }.items()
    for n in names.split()
}


def _hex(text):
    """'ff8000 0040ff' becomes rows of three numbers from 0 to 1."""
    return np.array([[int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)] for h in text.split()])


def icon_pixels(path):
    """The program's icon as N x 4 values (red, green, blue, alpha), read with plain Windows calls."""
    import ctypes
    from ctypes import wintypes as w

    shell, user, gdi = ctypes.WinDLL("shell32"), ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")

    class Info(ctypes.Structure):
        _fields_ = [
            ("icon", w.BOOL),
            ("x", w.DWORD),
            ("y", w.DWORD),
            ("mask", w.HBITMAP),
            ("color", w.HBITMAP),
        ]

    class Header(ctypes.Structure):
        _fields_ = [
            ("size", w.DWORD),
            ("w", w.LONG),
            ("h", w.LONG),
            ("planes", w.WORD),
            ("bits", w.WORD),
            ("rest", w.DWORD * 6),
        ]

    big = w.HICON()
    shell.ExtractIconExW.argtypes = [
        w.LPCWSTR,
        ctypes.c_int,
        ctypes.POINTER(w.HICON),
        ctypes.c_void_p,
        w.UINT,
    ]
    if shell.ExtractIconExW(path, 0, ctypes.byref(big), None, 1) < 1 or not big.value:
        return None
    user.GetIconInfo.argtypes, user.DestroyIcon.argtypes = [w.HICON, ctypes.POINTER(Info)], [w.HICON]
    user.GetDC.restype, user.GetDC.argtypes, user.ReleaseDC.argtypes = w.HDC, [w.HWND], [w.HWND, w.HDC]
    gdi.GetDIBits.argtypes = [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT]
    gdi.DeleteObject.argtypes = [w.HGDIOBJ]
    info, dc = Info(), user.GetDC(None)
    try:
        if not user.GetIconInfo(big, ctypes.byref(info)) or not info.color:
            return None
        h = Header(40, 32, -32, 1, 32)
        buf = ctypes.create_string_buffer(32 * 32 * 4)
        if not gdi.GetDIBits(dc, info.color, 0, 32, buf, ctypes.byref(h), 0):
            return None
        return np.frombuffer(buf.raw, np.uint8).reshape(-1, 4)[:, [2, 1, 0, 3]] / 255
    finally:
        for b in (info.mask, info.color):
            if b:
                gdi.DeleteObject(b)
        user.ReleaseDC(None, dc)
        user.DestroyIcon(big)


def look(px):
    """Four colours from an icon: its two main vivid colours, or soft white for a grey icon."""
    from .screen import dominant

    px = px[px[:, 3] > 0.5][:, :3] if px[:, 3].max() > 0.5 else px[:, :3]
    vivid = px[np.ptp(px, axis=1) > 0.25]
    if len(vivid) < 20:
        return np.tile([0.8, 0.85, 1], (4, 1))
    _, c, share = dominant(vivid)
    order = np.argsort(share)[::-1]
    a, b = c[order[0]], c[order[1]] if share[order[1]] > 0.15 else c[order[0]]
    pair = [x / max(x.max(), 0.01) for x in (a, b)]
    return np.array([pair[0], pair[0], pair[1], pair[1]])


class Apps:
    """Chooses four colours for the program in front."""

    def __init__(self, settings):
        self.settings, self.found, self.now = settings, {}, np.tile([0.5, 0.7, 1], (4, 1))

    def colors(self, exe, path):
        """Your own colours first, then the built-in ones, then the main colours of the icon."""
        mine = self.settings["apps"].get(exe)
        if mine:
            self.now = np.array(mine) / 255
        elif exe in KNOWN:
            self.now = _hex(KNOWN[exe])
        elif exe and exe not in self.found:
            self.found[exe] = None
            threading.Thread(target=self.learn, args=(exe, path), daemon=True).start()
        elif self.found.get(exe) is not None:
            self.now = self.found[exe]
        return self.now

    def learn(self, exe, path):
        try:
            px = icon_pixels(path) if sys.platform == "win32" and path else None
            self.found[exe] = look(px) if px is not None else np.tile([0.8, 0.85, 1], (4, 1))
        except Exception:
            self.found[exe] = np.tile([0.8, 0.85, 1], (4, 1))
