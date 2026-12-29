"""An example effect. Copy it, change it, and share your own.

A plugin needs a NAME and a function colors(t, zones, info).
  t      seconds, already multiplied by the Effect speed dial
  zones  your four zone colours, each red, green, blue from 0 to 1
  info   {"cpu": 0..1, "beat": 0..1, "bands": four numbers 0..1, "hour": 0..24}
It returns four colours, left to right. It runs 30 times a second, so keep it quick.
"""

import math

NAME = "Comet"


def colors(t, zones, info):
    head = (t * 1.5) % 6 - 1
    out = []
    for i, zone in enumerate(zones):
        behind = head - i
        glow = math.exp(-behind * 1.4) if behind >= 0 else math.exp(behind * 6)
        out.append([c * min(1, glow) for c in zone])
    return out
