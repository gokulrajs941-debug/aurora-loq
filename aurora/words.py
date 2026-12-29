"""Turns words into lights.

A small language model (MiniLM) places a phrase near scenes with a similar
meaning, so "rainy night in Tokyo" finds rain and neon city although neither
is spelled that way in the list. Colour names in the phrase always win.
"""

import re
import unicodedata

import numpy as np

from .audio import MODELS

# phrase the model compares with: (four colours, effect)
SCENES = {
    "rain, a rainy day, raindrops": ("2060ff 40a0ff 2080c0 80c0ff", "rain"),
    "thunderstorm, lightning, a violent storm": ("3010a0 ffffff 5030ff c0d0ff", "rain"),
    "snow, winter, a frozen landscape": ("ffffff a0e0ff 60b0ff d0e8ff", "aurora"),
    "ocean, deep sea, waves, underwater": ("0030ff 0080ff 00c0e0 00ffc0", "wave"),
    "tropical beach, summer holiday, paradise": ("00d0ff 00ffc0 ffd060 ff8040", "wave"),
    "sunset, golden hour, dusk": ("ff3000 ff7000 ff2060 8020ff", "aurora"),
    "sunrise, early morning, dawn": ("ff6040 ffa040 ffd080 60a0ff", "breathe"),
    "sunny day, bright sunshine, clear sky": ("ffc000 ffe060 60c0ff 2090ff", "breathe"),
    "night sky, stars, midnight, moonlight": ("1020ff 3010a0 6040ff a0b0ff", "aurora"),
    "outer space, galaxy, planets, universe": ("4000ff 9000ff ff00c0 0040ff", "aurora"),
    "northern lights, aurora borealis": ("00ff80 00ffc0 4080ff a020ff", "aurora"),
    "forest, trees, jungle, green nature": ("00a020 40ff30 a0e000 00b070", "aurora"),
    "spring, flowers, cherry blossom, garden": ("ff70b0 ffb0d0 80ff80 ff50a0", "breathe"),
    "autumn leaves, fall season": ("ff4000 ff8000 d04000 ffb000", "aurora"),
    "desert, sand dunes, hot and dry": ("ff9030 ffb050 ff6010 ffd080", "wave"),
    "fire, flames, campfire, burning": ("ff2000 ff6000 ff9000 ff3000", "fire"),
    "volcano, lava, magma": ("ff0000 ff4000 ff9000 ff1000", "fire"),
    "Tokyo, neon city at night, cyberpunk street": ("ff0080 a000ff 00e0ff ff0050", "aurora"),
    "New York, big city lights, skyline": ("ffb040 ffffff 4080ff ffd080", "scanner"),
    "Paris, romantic evening, candlelight": ("ff5030 ff8040 ff3070 ffa050", "breathe"),
    "love, romance, Valentine's day, heart": ("ff0040 ff3080 ff0060 ff60a0", "heartbeat"),
    "party, nightclub, dancing, disco": ("ff0080 00ff60 ffe000 0060ff", "rainbow"),
    "birthday, celebration, fireworks, new year": ("ffd000 ff0060 00c0ff a040ff", "rain"),
    "Diwali, festival of lights, oil lamps": ("ff8000 ffc000 ff2040 ffa000", "fire"),
    "Holi, festival of colours": ("ff0090 ffe000 00e060 8020ff", "rainbow"),
    "Christmas, Santa, Christmas tree": ("ff0000 00c020 ff0000 00c020", "breathe"),
    "Halloween, pumpkins, ghosts": ("ff6000 8000ff 40ff00 ff6000", "breathe"),
    "horror, scary, haunted house, blood": ("ff0000 600000 a00000 ff0000", "heartbeat"),
    "war, battle, danger, explosion": ("ff2000 ff6000 a00000 ff3000", "fire"),
    "police car, siren, emergency": ("ff0000 ff0000 0020ff 0020ff", "scanner"),
    "racing, fast cars, speed, adrenaline": ("ff0000 ff5000 ffffff ff0000", "scanner"),
    "gaming, esports, competition": ("ff0040 a000ff 0060ff 00e0ff", "wave"),
    "hacker, matrix, computer code, terminal": ("00ff20 00a010 00ff60 008010", "rain"),
    "robot, science fiction, futuristic technology": ("00e0ff 0080ff 00ffd0 4060ff", "scanner"),
    "magic, wizard, fairy tale, unicorn": ("c040ff ff60e0 6080ff 60ffe0", "aurora"),
    "king, luxury, gold, royal palace": ("ffb000 ffd060 a020c0 ffb000", "breathe"),
    "calm, relax, meditation, peaceful": ("0080a0 00a0a0 2080c0 4060c0", "breathe"),
    "sleep, bedtime, cosy, quiet night": ("802000 601000 601000 802000", "breathe"),
    "study, reading, concentration, work": ("ffd0a0 ffe0c0 ffe0c0 ffd0a0", "static"),
    "coffee, cafe, chocolate, warm drink": ("c05010 ff8030 a04010 ffa060", "breathe"),
    "happy, joyful, cheerful, fun": ("ffd000 ff8000 ff4080 40e0ff", "wave"),
    "sad, lonely, heartbroken, melancholy": ("1030a0 2040c0 3050a0 102080", "breathe"),
    "angry, rage, furious": ("ff0000 ff1000 c00000 ff0000", "heartbeat"),
    "energetic, workout, gym, power": ("ff4000 ffe000 ff0040 ff8000", "heartbeat"),
    "candy, ice cream, sweet pastel": ("ff80b0 ffc080 90ffd0 90b0ff", "wave"),
    "fruit, mango, lemon": ("ff8000 ffc000 e0ff20 ff5000", "wave"),
    "sport, football match, cricket stadium": ("00c030 ffffff 0060ff 00c030", "wave"),
    "superhero, comic book hero": ("ff0000 0040ff ffc000 ff0000", "scanner"),
    "rainbow, all the colours": ("ff0000 ffd000 00e060 4040ff", "rainbow"),
    "retro, 1980s synthwave, arcade": ("ff0090 ff40c0 6000ff 00c0ff", "scanner"),
    "poison, toxic waste, alien, slime": ("80ff00 30ff00 b0ff20 40c000", "aurora"),
    "dragon, medieval fantasy": ("ff3000 00a040 ff8000 008060", "fire"),
}
COLORS = {
    "red": "ff0000",
    "crimson": "e00020",
    "maroon": "800010",
    "orange": "ff6000",
    "amber": "ff9000",
    "gold": "ffb000",
    "golden": "ffb000",
    "yellow": "ffd800",
    "lime": "90ff00",
    "green": "00ff20",
    "emerald": "00d060",
    "mint": "60ffb0",
    "teal": "00b0a0",
    "turquoise": "00e0c8",
    "cyan": "00f0ff",
    "sky blue": "50b8ff",
    "blue": "0030ff",
    "navy": "001090",
    "indigo": "4000ff",
    "violet": "8000ff",
    "purple": "a000ff",
    "lavender": "b090ff",
    "magenta": "ff00d0",
    "pink": "ff4090",
    "white": "ffffff",
    "silver": "c8d4e8",
    "brown": "a04808",
}
EFFECT_WORDS = {
    "static": "static",
    "still": "static",
    "solid": "static",
    "breathe": "breathe",
    "breathing": "breathe",
    "wave": "wave",
    "waves": "wave",
    "rainbow": "rainbow",
    "aurora": "aurora",
    "scanner": "scanner",
    "fire": "fire",
    "rain": "rain",
    "heartbeat": "heartbeat",
}


def rgb(h):
    """'ff8000' becomes [255, 128, 0]."""
    return [int(h[i : i + 2], 16) for i in (0, 2, 4)]


class Language:
    """MiniLM with its own small WordPiece tokenizer."""

    def __init__(self):
        import onnxruntime as ort

        o = ort.SessionOptions()
        o.intra_op_num_threads = 2
        self.net = ort.InferenceSession(str(MODELS / "minilm.onnx"), o, providers=["CPUExecutionProvider"])
        self.vocab = {
            w: i for i, w in enumerate((MODELS / "minilm_vocab.txt").read_text("utf-8").splitlines())
        }
        self.names = list(SCENES)
        # Compare with each part of a scene's description, and with the whole of it.
        texts, self.owner = [], []
        for i, name in enumerate(self.names):
            for t in [name] + [p.strip() for p in name.split(",")]:
                texts.append(t)
                self.owner.append(i)
        self.owner, self.scene_vectors = np.array(self.owner), self.embed(texts)

    def tokens(self, text):
        """Split text into MiniLM's word pieces."""
        text = unicodedata.normalize("NFD", text.lower())
        text = "".join(c for c in text if unicodedata.category(c) != "Mn")
        ids = [101]
        for word in re.findall(r"\w+|[^\w\s]", text)[:60]:
            start, pieces = 0, []
            while start < len(word):
                for end in range(len(word), start, -1):
                    piece = ("##" if start else "") + word[start:end]
                    if piece in self.vocab:
                        pieces.append(self.vocab[piece])
                        start = end
                        break
                else:
                    pieces = [100]
                    break
            ids += pieces
        return ids[:127] + [102]

    def embed(self, texts):
        """One vector per text. Similar meanings point in similar directions."""
        rows = [self.tokens(t) for t in texts]
        ids = np.zeros((len(rows), max(map(len, rows))), np.int64)
        for i, r in enumerate(rows):
            ids[i, : len(r)] = r
        mask = (np.arange(ids.shape[1]) < np.array([len(r) for r in rows])[:, None]).astype(np.int64)
        h = self.net.run(None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": ids * 0})[0]
        v = (h * mask[..., None]).sum(1) / mask.sum(1)[:, None]
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def match(self, text):
        """The best scenes: one for each part of the phrase, else one for the whole."""
        parts = [
            p.strip()
            for p in re.split(r"\b(?:in|with|and|at|on|over|under|during|near|of)\b|,", text.lower())
        ]
        parts = [p for p in parts if len(p) > 2]
        near = self.embed([text] + parts) @ self.scene_vectors.T
        score = np.zeros((len(near), len(self.names)))
        for row, n in zip(score, near):
            np.maximum.at(row, self.owner, n)
        picks = [int(r.argmax()) for r in score[1:] if r.max() >= 0.48]
        if not picks and score[0].max() >= 0.42:
            picks = [int(score[0].argmax())]
        return list(dict.fromkeys(picks))[:3]

    def describe(self, text):
        """Returns {'colors', 'effect', 'found'} or None when nothing fits."""
        text = text.strip()[:200]
        if not text:
            return None
        low = " " + re.sub(r"[^\w\s]", " ", text.lower()) + " "
        spots, taken = [], low
        for name in sorted(COLORS, key=len, reverse=True):
            for m in re.finditer(rf"\b{name}\b", taken):
                spots.append((m.start(), name))
            taken = re.sub(rf"\b{name}\b", lambda m: " " * len(m[0]), taken)
        named = [n for _, n in sorted(spots)]
        effect = next((e for w, e in EFFECT_WORDS.items() if f" {w} " in low), None)
        rest = " ".join(
            w
            for w in taken.split()
            if w
            not in (
                "and",
                "the",
                "a",
                "light",
                "lights",
                "colour",
                "color",
                "keyboard",
                "keys",
                "with",
                "some",
            )
        )
        strong = self.match(rest if named else text) if rest and rest not in EFFECT_WORDS else []
        if not (strong or named or effect):
            return None
        looks = [SCENES[self.names[i]] for i in strong]
        if named:
            c = (
                [rgb(COLORS[named[i * len(named) // 4]]) for i in range(4)]
                if len(named) <= 4
                else [rgb(COLORS[n]) for n in named[:4]]
            )
        elif looks:
            p = [[rgb(h) for h in look[0].split()] for look in looks]
            c = p[0] if len(p) == 1 else [p[0][0], p[1][0], p[0][2], p[1][2]]
        else:
            c = None
        moving = [look[1] for look in looks if look[1] not in ("static", "aurora", "breathe")]
        effect = effect or (moving[0] if moving else looks[0][1] if looks else "static")
        if c and effect == "rainbow":  # these two make their own colours
            effect = "wave"
        if named and effect == "fire":
            effect = "aurora"
        found = named + [self.names[i].split(",")[0] for i in strong]
        return {"colors": c, "effect": effect, "found": found[:4] or [effect]}


MODE_WORDS = {
    "autopilot": "autopilot",
    "auto pilot": "autopilot",
    "automatic": "autopilot",
    "music": "sound",
    "sound": "sound",
    "screen": "screen",
    "movie": "screen",
    "habits": "habits",
    "habit": "habits",
    "typing": "typing",
    "game": "game",
    "gaming": "game",
    "system": "system",
    "webcam": "webcam",
    "camera": "webcam",
    "sky": "sky",
    "weather": "sky",
    "apps": "apps",
    "app": "apps",
    "app colour": "apps",
    "app colours": "apps",
}
ORDERS = [
    (r"(lights?|keyboard|it|everything) off|(turn|switch) off|go dark|lights out", "off"),
    (r"(lights?|keyboard|it|everything) (back )?on$|(turn|switch) on", "on"),
    (r"(stop|end|cancel|quit) (the )?(focus|timer|break|pomodoro)", "focus:stop"),
    (
        r"(start|begin) (the |a |my )?(focus|timer|pomodoro)|focus (time|timer|mode)|^focus$|pomodoro",
        "focus:start",
    ),
    (r"(full|max|maximum) (brightness|light)|brightest", "full"),
    (r"brighter|more (light|brightness|bright)|(turn|light) it up", "up"),
    (r"dimmer|darker|less (light|brightness|bright)|(turn|tone) it down|\bdim\b", "down"),
    (r"next (effect|one|mode)|change (the )?effect", "effect"),
    (r"surprise|random", "random"),
    (r"i (like|love) (this|it)", "teach"),
    (r"\bfaster\b|speed up", "faster"),
    (r"\bslower\b|slow down", "slower"),
]


def command(text):
    """A plain order such as 'music mode' or 'lights off', or None."""
    t = re.sub(r"[^\w\s]", " ", text.lower())
    t = re.sub(r"\b(please|hey|okay|ok|aurora|can you|could you|now)\b", " ", t)
    t = " ".join(t.split())
    short = re.sub(r"^(switch to|change to|go to|turn on|start|set|use|play|activate)\s+", "", t)
    short = re.sub(r"^(the|a)\s+|\s+(mode|lights?)$", "", short)
    if short in MODE_WORDS:
        return "mode:" + MODE_WORDS[short]
    for pattern, action in ORDERS:
        if re.search(pattern, t):
            return action
    return None


def phrase(text):
    """Drops 'make it', 'give me' and the like before describing."""
    t = text.strip().rstrip(".!?")
    return re.sub(
        r"(?i)^(please\s+)?((make|turn|set|paint|give me|show me|i want|change|put on|switch)\s*)(it|the lights?|the keyboard|the keys|my keyboard|them)?\s*(to|into|look like|feel like|like)?\s+",
        "",
        t + " ",
    ).strip()


KNOWN = [f"{w} mode" for w in MODE_WORDS] + [
    "lights off",
    "lights on",
    "turn off the lights",
    "turn on the lights",
    "make it brighter",
    "make it dimmer",
    "brighter",
    "dimmer",
    "full brightness",
    "next effect",
    "surprise me",
    "i like this",
    "faster",
    "slower",
    "start the focus timer",
    "stop the focus timer",
    "start focus",
    "stop focus",
]


def _sound(text):
    """A rough sound spelling: p and b, k and g, t and d are easy to mishear."""
    t = re.sub(r"[^a-z ]", "", text.lower()).replace("ck", "k").replace("ph", "f")
    return re.sub(r"(.)\1", r"\1", t.translate(str.maketrans("bgcdvzyw", "pkktfsiu")).replace("h", ""))


def repair(heard):
    """Speech recognition slips on short orders ("gay mode"). Snap near misses to known ones."""
    from difflib import SequenceMatcher

    if command(heard) or any(re.search(rf"\b{c}\b", heard.lower()) for c in COLORS):
        return heard
    s = _sound(heard)
    best = max(KNOWN, key=lambda k: SequenceMatcher(None, s, _sound(k)).ratio())
    return best if SequenceMatcher(None, s, _sound(best)).ratio() >= 0.8 else heard
