"""Animations from the effect maker, and share codes for sending a look to a friend."""

import base64
import json
import zlib

import numpy as np


def play(a, t):
    """The four colours of an animation at time t."""
    f = np.array(a["frames"]) / 255
    p = t / a["step"] % len(f)
    i, part = int(p), p % 1
    return f[i] + (f[(i + 1) % len(f)] - f[i]) * (part if a["smooth"] else 0)


def share(name, look):
    """Pack a look into a short text code."""
    raw = json.dumps({"name": name, **look}, separators=(",", ":")).encode()
    return "AURORA1." + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode().rstrip("=")


def unshare(code):
    """The name and look in a code, not checked yet. Raises ValueError for anything that isn't one."""
    code = "".join(str(code).split())
    if not code.startswith("AURORA1.") or len(code) > 20000:
        raise ValueError("That isn't an Aurora look. A code starts with AURORA1.")
    try:
        raw = zlib.decompressobj().decompress(
            base64.urlsafe_b64decode(code[8:] + "=" * (-len(code[8:]) % 4)), 200000
        )
        d = json.loads(raw)
        return str(d.pop("name")).strip()[:40] or "Shared look", d
    except (ValueError, KeyError, TypeError, AttributeError, zlib.error):
        raise ValueError("That code is damaged. Copy all of it and try again.") from None
