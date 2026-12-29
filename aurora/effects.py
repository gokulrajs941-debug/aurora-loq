"""Lighting effects. Each returns a 4x3 array of 0..1 colours for time t (s)."""

import colorsys

import numpy as np

X = np.arange(4) / 3.0


def hsv(h, s=1.0, v=1.0):
    """A bright colour from a hue between 0 and 1."""
    return np.array(colorsys.hsv_to_rgb(h % 1.0, s, v))


def ramp(colors, pos):
    """Colour at pos (0..1, wrapping) along a looped list of colours."""
    c = np.asarray(colors, float)
    p = np.mod(np.atleast_1d(pos), 1.0) * len(c)
    i = p.astype(int) % len(c)
    f = (p - np.floor(p))[:, None]
    return c[i] * (1 - f) + c[(i + 1) % len(c)] * f


def noise(x, seed=0):
    """Smooth 1-D value noise in 0..1."""
    i, f = np.floor(x), x - np.floor(x)
    r = lambda n: np.mod(np.sin(n * 127.1 + seed * 311.7) * 43758.5453, 1.0)
    f = f * f * (3 - 2 * f)
    return r(i) * (1 - f) + r(i + 1) * f


def static(t, z, d):
    """Your four colours, standing still."""
    return z


def breathe(t, z, d):
    """Fades slowly in and out."""
    return z * (0.08 + 0.92 * (0.5 - 0.5 * np.cos(t * 1.6)))


def wave(t, z, d):
    """Your colours travel across the keys."""
    return ramp(z, X * 0.75 - d * t * 0.2)


def rainbow(t, z, d):
    """Every hue travels across the keys."""
    return np.array([hsv(x * 0.6 - d * t * 0.12) for x in X])


def aurora(t, z, d):
    """Slow, overlapping waves, like northern lights."""
    n = noise(X * 1.4 + t * 0.35 * d, 1)
    m = noise(X * 2.1 - t * 0.22, 2)
    return ramp(z, n * 0.9) * (0.25 + 0.75 * m)[:, None]


def scanner(t, z, d):
    """One light runs from side to side."""
    pos = 0.5 - 0.5 * np.cos(t * 2.2)
    return z * np.exp(-(((X - pos) / 0.22) ** 2))[:, None]


def fire(t, z, d):
    """Flickering red and orange."""
    heat = 0.35 + 0.65 * noise(t * 5 + X * 17, 3) * (0.6 + 0.4 * noise(t * 1.3 + X * 5, 4))
    return np.stack([heat, heat**2.2 * 0.45, heat**6 * 0.08], 1)


def rain(t, z, d):
    """Drops of light fall on random zones and fade."""
    out = z * 0.06
    for i in range(4):
        period = 1.3 + 0.45 * i
        age = (t + i * 0.71) % period
        n = np.floor((t + i * 0.71) / period)
        zone = int(noise(n * 3.7, i) * 3.999)
        out[zone] = np.maximum(out[zone], z[zone] * np.exp(-age * 3.2))
    return out


def heartbeat(t, z, d):
    """Two quick beats, then a pause."""
    p = t % 1.15
    return z * (
        0.07 + 0.93 * max(np.exp(-(((p - 0.12) / 0.07) ** 2)), 0.65 * np.exp(-(((p - 0.36) / 0.09) ** 2)))
    )


EFFECTS = {f.__name__: f for f in (static, breathe, wave, rainbow, aurora, scanner, fire, rain, heartbeat)}


def load_colors(cpu):
    """CPU meter: zones fill left to right, from teal to red."""
    fill = np.clip(cpu * 4 - np.arange(4), 0, 1)
    c = ramp([[0, 0.75, 0.6], [1, 0.7, 0], [1, 0.08, 0], [1, 0.08, 0]], np.array([cpu * 0.5]))[0]
    return c[None] * (0.05 + 0.95 * fill)[:, None]
