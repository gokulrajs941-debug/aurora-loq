"""Sky mode: the sun's real height where you are, with today's weather on top.

The sun is worked out on the laptop. The weather comes from Open-Meteo, asked only
while this mode is on and only after you have chosen a town.
"""

import json
import math
import threading
import time
import urllib.parse
import urllib.request

import numpy as np

from .effects import X, noise

# Sun's height in degrees -> colours on the side of the sun and on the other side.
STAGES = [
    (-90, [0.03, 0.04, 0.30], [0.02, 0.03, 0.22]),
    (-14, [0.05, 0.06, 0.42], [0.03, 0.04, 0.30]),
    (-6, [0.45, 0.12, 0.55], [0.10, 0.08, 0.50]),
    (-1, [1, 0.28, 0.12], [0.35, 0.15, 0.60]),
    (4, [1, 0.50, 0.08], [0.95, 0.45, 0.35]),
    (12, [1, 0.80, 0.35], [0.45, 0.70, 1]),
    (30, [0.55, 0.85, 1], [0.20, 0.60, 1]),
    (90, [0.65, 0.90, 1], [0.25, 0.65, 1]),
]


def sun(lat, lon, when):
    """(height in degrees, True before noon) for a time in seconds since 1970."""
    d = when / 86400 - 10957.5  # days since 1 January 2000, noon
    g = math.radians((357.529 + 0.98560028 * d) % 360)
    way = math.radians((280.459 + 0.98564736 * d + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) % 360)
    tilt = math.radians(23.439)
    down = math.asin(math.sin(tilt) * math.sin(way))
    right = math.degrees(math.atan2(math.cos(tilt) * math.sin(way), math.cos(way)))
    turn = (280.46061837 + 360.98564736629 * d + lon - right + 180) % 360 - 180
    a, h = math.radians(lat), math.radians(turn)
    return math.degrees(
        math.asin(math.sin(a) * math.sin(down) + math.cos(a) * math.cos(down) * math.cos(h))
    ), turn < 0


def kind(code):
    """Open-Meteo's weather number as one of our looks."""
    if code in (45, 48):
        return "fog"
    if 95 <= code <= 99:
        return "storm"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if 51 <= code <= 67 or 80 <= code <= 82:
        return "rain"
    return "cloudy" if code == 3 else "clear"


def ask(url, **params):
    """Fetch JSON from Open-Meteo."""
    try:
        with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=15) as r:
            return json.load(r)
    except OSError:
        raise OSError("The weather service can't be reached. Check your internet connection.") from None


def find_town(name):
    """The position of a town, rounded to about 10 km."""
    d = ask(
        "https://geocoding-api.open-meteo.com/v1/search", name=name, count=1, language="en", format="json"
    )
    if not d.get("results"):
        raise ValueError(f"I don't know a town called {name}.")
    r = d["results"][0]
    # One decimal is about 10 km, near enough for the sky and no closer to your home.
    return {
        "name": ", ".join(p for p in (r["name"], r.get("country")) if p)[:60],
        "lat": round(r["latitude"], 1),
        "lon": round(r["longitude"], 1),
    }


class Sky:
    """Colours from the sun's height and the weather."""

    def __init__(self, settings):
        self.settings, self.weather, self.cloud, self.temp, self.error = settings, "clear", 0.0, None, ""
        self.next, self.busy, self.known = 0.0, False, None

    def refresh(self):
        """Fetch the weather in the background now and then."""
        place = self.settings["place"]
        if self.known != place:
            self.next, self.known, self.weather, self.temp = 0.0, dict(place), "clear", None
        if not place or self.busy or time.monotonic() < self.next:
            return
        self.busy, self.next = True, time.monotonic() + 1200

        def go():
            try:
                d = ask(
                    "https://api.open-meteo.com/v1/forecast",
                    latitude=place["lat"],
                    longitude=place["lon"],
                    current="temperature_2m,weather_code,cloud_cover",
                )["current"]
                self.weather, self.cloud, self.temp, self.error = (
                    kind(int(d["weather_code"])),
                    d["cloud_cover"] / 100,
                    d["temperature_2m"],
                    "",
                )
            except Exception as e:
                self.error, self.next = str(e), time.monotonic() + 180
            self.busy = False

        threading.Thread(target=go, daemon=True).start()

    def height(self, when):
        """(The sun's height in degrees, True if it is rising). Without a town, a plain day is used."""
        p = self.settings["place"]
        if p:
            return sun(p["lat"], p["lon"], when)
        t = time.localtime(when)  # no town yet: a plain day from 6 to 18
        h = t.tm_hour + t.tm_min / 60
        return 60 * math.sin((h - 6) / 12 * math.pi), h < 12

    def colors(self, t, when=None):
        """Night, dawn, day or dusk, changed by clouds, rain, snow or storms."""
        self.refresh()
        up, morning = self.height(time.time() if when is None else when)
        at = [s[0] for s in STAGES]
        near, far = ([np.interp(up, at, [s[k][i] for s in STAGES]) for i in range(3)] for k in (1, 2))
        side = (X if morning else 1 - X)[
            :, None
        ]  # the sun rises on the right (east, looking north) and sets on the left
        c = np.array(far) * (1 - side) + np.array(near) * side
        w = self.weather
        grey = c.max(1, keepdims=True) * np.array([0.62, 0.72, 0.85])
        dull = {"cloudy": 0.55, "rain": 0.6, "storm": 0.7, "snow": 0.6, "fog": 0.85}.get(w, self.cloud * 0.35)
        c = c * (1 - dull) + grey * dull
        c *= (0.9 + 0.1 * noise(X * 1.5 + t * 0.15))[:, None]
        if w in ("rain", "storm"):
            drop = np.exp(-((t * 0.9 + np.array([0, 0.63, 0.31, 0.87])) % 1) * 5)[:, None]
            c = c * 0.45 + np.array([0.05, 0.35, 1]) * drop * 0.9
        if w == "snow":
            c = c * 0.6 + (noise(X * 9 + t * 0.8, 3) ** 3)[:, None]
        if w == "storm" and noise(np.array([t * 1.3]), 9)[0] > 0.82:
            c = c + (0.9 if t * 11 % 1 < 0.5 else 0.2)
        return np.clip(c, 0, 1)

    def info(self):
        up, _ = self.height(time.time())
        return {
            "sun": round(up),
            "weather": self.weather,
            "temp": self.temp,
            "error": self.error,
            "place": self.settings["place"].get("name", ""),
        }
