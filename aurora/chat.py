"""The helper: ordinary sentences about the lights, such as "make it calmer at night".

It is not a general chatbot. MiniLM compares a sentence with examples of things the
app can do, rules find times, amounts and app names, and what is left is a look to
describe. That is why it needs 23 MB instead of the gigabytes a talking model takes.
"""

import re

import numpy as np

from . import words

# name: (examples, what changes for "normal" strength)
ADJUST = {
    "calmer": [
        "make it calmer",
        "more relaxing",
        "too intense",
        "more peaceful",
        "less aggressive",
        "tone the mood down",
    ],
    "livelier": [
        "make it livelier",
        "more energetic",
        "too boring",
        "the lights are boring",
        "more exciting",
        "more fun",
        "wake me up",
    ],
    "warmer": ["make it warmer", "warmer colours", "more orange and cosy", "too cold"],
    "cooler": ["make it cooler", "cooler colours", "more blue and icy", "too warm"],
    "brighter": ["make it brighter", "too dark", "i can't see the keys", "more light"],
    "dimmer": ["make it dimmer", "too bright", "it hurts my eyes", "less light"],
    "more colourful": ["more colourful", "stronger colours", "the colours look pale", "more vivid"],
    "softer": ["softer colours", "more pastel", "less colourful", "the colours are too strong"],
    "faster": ["make it faster", "too slow", "speed it up"],
    "slower": ["make it slower", "too fast", "slow it down"],
    "less flashy": ["less flashy", "stop the flashing", "it flashes too much", "no strobe"],
}
WHEN = {
    "in the morning": "07:00",
    "every morning": "07:00",
    "at noon": "12:00",
    "in the afternoon": "13:00",
    "in the evening": "18:00",
    "every evening": "18:00",
    "at night": "21:00",
    "every night": "21:00",
    "at bedtime": "22:30",
    "before bed": "22:00",
    "at midnight": "00:00",
}
DAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
APPS = {
    "spotify": "spotify",
    "vs code": "code",
    "visual studio code": "code",
    "chrome": "chrome",
    "edge": "msedge",
    "firefox": "firefox",
    "discord": "discord",
    "whatsapp": "whatsapp",
    "telegram": "telegram",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "vlc": "vlc",
    "steam": "steam",
    "photoshop": "photoshop",
    "pycharm": "pycharm64",
    "teams": "ms-teams",
    "zoom": "zoom",
    "valorant": "valorant-win64-shipping",
    "gta": "gta5",
    "gta 5": "gta5",
    "counter strike": "cs2",
    "cs2": "cs2",
    "roblox": "robloxplayerbeta",
    "fortnite": "fortniteclient-win64-shipping",
}
HELP = (
    "I can change the lights in ordinary words. Try: make it calmer at night. Use music mode. When I open Spotify, make it green. "
    "Start a 45 minute focus. Save this as study. Undo."
)


def when(text):
    """(time, days, the text without them, a note) or None."""
    t, at, note = text, None, ""
    m = re.search(
        r"\b(?:at|after|from|around) (\d{1,2})(?:[:.](\d\d))?\s*(am|pm|a\.m\.|p\.m\.|o'?clock)?(?=\W|$)", t
    )
    if m and int(m[1]) < 24 and int(m[2] or 0) < 60:
        h, half = int(m[1]), (m[3] or "")[:1]
        if half == "p" and h < 12:
            h += 12
        elif half == "a" and h == 12:
            h = 0
        elif half not in ("a", "p") and 1 <= h <= 11 and not re.search(r"morning", t):
            h += 12
            note = f" I took {m[1]} as {m[1]} PM."
        at, t = f"{h:02d}:{int(m[2] or 0):02d}", t.replace(m[0], " ")
    for phrase, clock in WHEN.items():
        if phrase in t:
            at, t = at or clock, t.replace(phrase, " ")
    if not at:
        return None
    days = list(range(7))
    for pattern, d in (
        (r"\b(on )?(weekdays|school days|work days)\b", [0, 1, 2, 3, 4]),
        (r"\b(on |at )?(the )?weekends?\b", [5, 6]),
    ):
        if re.search(pattern, t):
            days, t = d, re.sub(pattern, " ", t)
    named = [n for d, n in DAYS.items() if re.search(rf"\b{d}s?\b", t)]
    if named:
        days, t = sorted(named), re.sub(r"\b(on|and|every)?\s*(" + "|".join(DAYS) + r")s?\b", " ", t)
    t = re.sub(r"\b(every ?day|daily|each day|tonight)\b", " ", t)
    return at, days, " ".join(t.split()).strip(" ,"), note


class Helper:
    """Turns a sentence into a change of settings, and answers simple questions."""

    def __init__(self, engine):
        self.e, self.vectors, self.names, self.before = engine, None, [], None

    # understanding ----------------------------------------------------------
    def adjustment(self, text):
        """The name of the nearest adjustment, or None."""
        lang = self.e.lang()
        if self.vectors is None:
            flat = [(n, x) for n, xs in ADJUST.items() for x in [n] + xs]
            self.names, self.vectors = [n for n, _ in flat], lang.embed([x for _, x in flat])
        for n in ADJUST:
            if re.search(rf"\b{n}\b", text):
                return n
        near = self.vectors @ lang.embed([text])[0]
        i = int(near.argmax())
        return self.names[i] if near[i] > 0.62 else None

    def adjust(self, name, text):
        """The settings after an adjustment."""
        s = self.e.settings
        k = (
            0.5
            if re.search(r"\b(a (little|bit|touch)|slightly)\b", text)
            else 1.6
            if re.search(r"\b(much|a lot|way|very|far)\b", text)
            else 1.0
        )
        c, out = np.array(s["colors"], float), {}

        def tint(to, by):
            out["colors"] = (c + (np.array(to) - c) * min(0.9, by * k)).tolist()

        if name == "calmer":
            tint([20, 110, 200], 0.4)
            out.update(
                speed=s["speed"] * 0.6**k,
                brightness=max(0.15, s["brightness"] * 0.7**k),
                flash=s["flash"] * 0.4**k,
            )
            if s["mode"] in ("rainbow", "scanner", "heartbeat", "fire", "wave"):
                out["mode"] = "aurora"
        elif name == "livelier":
            out.update(
                speed=s["speed"] * 1.5**k,
                brightness=min(1, s["brightness"] * 1.3**k),
                saturation=min(1.6, s["saturation"] + 0.3 * k),
            )
            if s["mode"] in ("static", "breathe"):
                out["mode"] = "wave"
        elif name in ("warmer", "cooler"):
            tint([255, 110, 10] if name == "warmer" else [20, 130, 255], 0.45)
        elif name in ("brighter", "dimmer"):
            out["brightness"] = (
                min(1, s["brightness"] + 0.25 * k)
                if name == "brighter"
                else max(0.1, s["brightness"] - 0.25 * k)
            )
            if name == "brighter" and s["brightness"] >= 0.99:
                out.update(boost=min(1, s["boost"] + 0.2 * k), floor=min(0.6, s["floor"] + 0.12 * k))
        elif name in ("more colourful", "softer"):
            out["saturation"] = (
                min(1.6, s["saturation"] + 0.35 * k)
                if name == "more colourful"
                else max(0.2, s["saturation"] - 0.35 * k)
            )
        elif name in ("faster", "slower"):
            out["speed"] = s["speed"] * (1.5 if name == "faster" else 0.65) ** k
        else:
            out.update(flash=s["flash"] * 0.2, smoothing=min(4, s["smoothing"] + k))
        return out

    def plan(self, text):
        """(settings to change, what to call it). Changes nothing yet. Raises ValueError if it makes no sense."""
        action = words.command(text)
        if action and action.startswith("mode:"):
            return {
                "mode": action[5:],
                "on": True,
            }, f"{action[5:] if action[5:] != 'sound' else 'music'} mode"
        if action in ("on", "off"):
            return {"on": action == "on"}, "lights " + action
        if action == "full":
            return {"brightness": 1.0, "on": True}, "full brightness"
        named = any(re.search(rf"\b{c}\b", text) for c in words.COLORS)
        name = {"up": "brighter", "down": "dimmer"}.get(
            action, action if action in ("faster", "slower") else None
        ) or (None if named else self.adjustment(text))
        if name:
            return {**self.adjust(name, text), "on": True}, name
        return self.e.picture(text)

    # doing ------------------------------------------------------------------
    def remember(self):
        self.before = {
            k: self.e.settings[k]
            for k in (
                "mode",
                "colors",
                "brightness",
                "speed",
                "saturation",
                "smoothing",
                "boost",
                "floor",
                "flash",
                "on",
                "custom",
            )
        }

    def reply(self, text):
        """Do what one sentence asks and return the answer to show."""
        e, s = self.e, self.e.settings
        t = " ".join(re.sub(r"[.!?]+$", "", str(text).strip().lower()).split())[:200]
        t = re.sub(
            r"^(hey |hi |ok |okay )?(aurora[, ]+)?(can|could|would|will) you (please )?|^(hey |ok )?aurora[, ]+|^please |,? please$|^i (want|would like|need) (you )?to ",
            "",
            t,
        ).strip()
        if re.fullmatch(r"(hi|hello|hey|help|what can (you|i) (do|say).*|how does this work)?", t):
            return HELP
        if re.fullmatch(r"thanks?( you)?( so much)?|thx", t):
            return "You're welcome."
        if re.search(r"^(undo|go back|change it back|put it back)|\bundo (that|it)\b", t):
            if not self.before:
                return "There is nothing to undo yet."
            back, self.before = self.before, None
            e.set(back)
            return "Done, it's back to how it was."
        if re.match(r"(when|what)\b.*\b(meeting|event|class|appointment|calendar)", t):
            q = e.calendar.info()
            return (
                "Paste your calendar's address on the My day page first."
                if not q["set"]
                else f"{q['next']['title']} at {q['next']['at']}."
                if q["next"]
                else "Nothing in the next day."
            )
        if re.match(r"(what|which|why|how|is|are)\b", t):
            return self.answer(t)
        m = re.match(r"(save|remember|store) (this|it|that)( look)?( as)? (.+)", t)
        if m:
            e.profile("save", m[5].strip("\"' ").capitalize())
            return f"Saved as “{m[5].strip(chr(34) + chr(39) + ' ').capitalize()}”. Say “use {m[5]}” to bring it back."
        m = re.match(r"(use|load|apply|switch to|go to) (my |the )?(.+?)( profile| look)?$", t)
        if m:
            for n in s["profiles"]:
                if n.lower() == m[3]:
                    self.remember()
                    e.profile("apply", n)
                    return f"Using “{n}”."
        if e.countdown.on and re.search(r"\b(stop|cancel|end)\b.*\b(timer|count ?down)", t):
            e.count()
            return "The countdown is off."
        m = re.search(
            r"(\d{1,3}) ?-?min(ute)?s? (of )?(focus|study|work)|(focus|study|work) (session |timer )?(for )?(\d{1,3}) ?min",
            t,
        )
        if m:
            e.set({"focus_minutes": int(m[1] or m[8])})
            e.focus_timer(True)
            return f"Focus started: {int(s['focus_minutes'])} minutes of work, then a {int(s['break_minutes'])} minute break."
        if words.command(t) in ("focus:start", "focus:stop"):
            e.focus_timer(words.command(t) == "focus:start")
            return "Focus started." if e.focus.phase else "The focus timer is off."
        m = re.search(
            r"\b(?:timer|count ?down|remind me|wake me)\b.*?(\d{1,4}) ?-?(sec|min|hour|hr)", t
        ) or re.search(r"(\d{1,4}) ?-?(sec|min|hour|hr)\w* (?:timer|count ?down)", t)
        if m:
            e.count(int(m[1]) * {"sec": 1, "min": 60}.get(m[2], 3600))
            return f"The keys fill up over {m[1]} {dict(sec='second', min='minute').get(m[2], 'hour')}{'' if m[1] == '1' else 's'}, then celebrate."
        m = re.search(
            r"\b(turn |switch )?(on|off|stop|disable|enable)\b.*\b(notification|battery|heat|hot)\w*", t
        )
        if m:
            key = {"notification": "alert_notify", "battery": "alert_battery"}.get(m[3], "alert_heat")
            e.set({key: m[2] in ("on", "enable")})
            return f"{'On' if s[key] else 'Off'}: {dict(alert_notify='notification', alert_battery='low battery', alert_heat='heat')[key]} alerts."
        m = re.match(
            r"(?:when(?:ever)? i(?:'m| am)? ?(?:open|use|using|play|playing|start|in|am in)|for|in) (.+?)(?:,| then| (?=make|use|turn|set|show|go)) ?(.+)",
            t,
        ) or next(
            (
                x
                for x in [
                    re.match(
                        r"(.+?) (?:when(?:ever)? i(?:'m| am)? ?(?:open|use|using|play|playing|start|in)) (.+)",
                        t,
                    )
                ]
                if x
            ),
            None,
        )
        if m:
            a, b = m[1].strip(), m[2].strip()
            app, rest = (a, b) if a in APPS else (b, a)
            if app in APPS:
                return self.for_app(app, rest)
            if re.match(r"when", t) or " when " in t:
                return "I don't know that app by name. Open it, then use “App colours” or “Game” on the Lights page to save a look for it."
        w = when(t)
        if (
            w
            and w[2]
            and not re.search(r"look like|feel like|\blike an?\b", t)
            and (
                re.match(r"(make|turn|use|set|switch|go|start|put|change|lights?)\b", w[2])
                or self.adjustment(w[2])
            )
        ):
            return self.at_time(*w)
        parts = [
            p for p in re.split(r",? (?:and then|then) |,? and (?=make|turn|use|set|switch|go )|; ?", t) if p
        ]
        self.remember()
        said = []
        for p in parts:
            if words.command(p) in ("effect", "random", "teach"):
                from . import hotkeys

                hotkeys.act(e, words.command(p))
                said.append(
                    {
                        "effect": "next effect",
                        "random": "surprise colours",
                        "teach": "I'll remember that you like this",
                    }[words.command(p)]
                )
                continue
            change, name = self.plan(p)
            if "mode" in change:
                e.focus.stop()
            e.set(change)
            said.append(name)
        return "Done: " + ", ".join(said) + "."

    def at_time(self, at, days, rest, note):
        """Add an order such as 'calmer at 21:00' to the daily schedule."""
        s = self.e.settings
        if len(s["schedule"]) >= 30:
            return "Your schedule is full. Delete something on the My day page first."
        change, name = self.plan(rest)
        if change == {"on": False}:
            do = "off"
        elif set(change) <= {"mode", "on"} and "mode" in change:
            do = "mode:" + change["mode"]
        else:
            from .engine import PROFILE_KEYS, clean

            label = f"{name.capitalize()} {at}"[:40]
            s["profiles"][label] = clean(
                {**{k: s[k] for k in PROFILE_KEYS}, **{k: v for k, v in change.items() if k in PROFILE_KEYS}}
            )
            do = "profile:" + label
        self.e.set(
            {"schedule": sorted(s["schedule"] + [{"at": at, "days": days, "do": do}], key=lambda x: x["at"])}
        )
        self.e.save()
        which = (
            "every day"
            if len(days) == 7
            else "on weekdays"
            if days == [0, 1, 2, 3, 4]
            else "at weekends"
            if days == [5, 6]
            else "on " + ", ".join(d.capitalize() for d, n in DAYS.items() if n in days)
        )
        return f"Added to your day: {name} at {at}, {which}.{note}" + (
            ""
            if do == "off"
            else " It stays that way until you, or another time in your schedule, change it."
        )

    def for_app(self, app, rest):
        """Save colours for one app or game."""
        change, name = self.plan(rest)
        exe, s = APPS[app], self.e.settings
        if "colors" not in change:
            return f"For one app I can save colours. Try: when I open {app}, make it green."
        if exe in ("gta5", "cs2") or "win64" in exe or exe == "robloxplayerbeta":
            from .engine import OWN_COLORS, clean

            mode = change.get("mode", "static")
            s["games"][exe] = clean(
                {
                    "mode": mode if mode in OWN_COLORS else "static",
                    "colors": change["colors"],
                    "speed": s["speed"],
                }
            )
            self.e.save()
            return f"Saved: {name} for {app}. Game mode and Autopilot use it."
        self.e.set({"apps": {**s["apps"], exe: change["colors"]}, "mode": "apps"})
        return f"Saved: {name} for {app}. I turned App colours on, so the keys follow the app you're using."

    def answer(self, t):
        """Answer a question about the lights, the laptop, the music or the weather."""
        e, i = self.e, self.e.info()
        y = i["system"]
        if re.search(r"hot|temperature|heat|battery|cpu|processor|gpu|graphics|memory", t):
            parts = [
                f"processor {round(y['cpu'] * 100)}% busy" if y.get("cpu") is not None else "",
                f"graphics chip {y['gpu_temp']}°C" if y.get("gpu_temp") else "",
                f"memory {round(y['memory'] * 100)}% full" if y.get("memory") else "",
                f"battery {y['battery']}%" if y.get("battery") is not None else "",
            ]
            return (
                ("Right now: " + ", ".join(p for p in parts if p) + ".")
                if any(parts)
                else "I haven't measured that yet. Ask again in a few seconds."
            )
        if re.search(r"song|music|beat|tempo|bpm", t):
            q = i["sound"]
            return (
                f"It sounds {q['feel']}, about {q['bpm']} beats a minute."
                if q["sure"] > 0.25
                else "I don't hear a steady beat. Turn on Music mode while something plays."
            )
        if re.search(r"weather|sun\b|outside", t):
            q = i["sky"]
            return (
                f"{q['place']}: {q['weather']}"
                + (f", {round(q['temp'])}°C." if q["temp"] is not None else ".")
                if q["place"]
                else "Choose your town on the My day page, then turn on Sky mode."
            )
        if re.search(r"mode|doing|colou?r|lights?|this|red|blue|why", t):
            why = (
                f" Autopilot chose it because {i['why']}."
                if e.settings["mode"] == "autopilot" and i["why"]
                else ""
            )
            return (
                f"The {({'sound': 'music', 'apps': 'app colours', 'cpu': 'processor meter'}).get(i['active'], i['active'])} mode is on, at {round(e.settings['brightness'] * 100)}% brightness."
                + why
                if e.settings["on"]
                else "The lights are off."
            )
        return HELP
