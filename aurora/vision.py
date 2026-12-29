"""Sees your hand gestures and expression through the webcam, only while you have it turned on.

Seven small Google MediaPipe networks run on the processor: find a hand, place 21
points on it, name the gesture; find a face, place 478 points on it, and score 52
face movements such as a smile. Pictures stay in memory and are replaced at once.
"""

import math
import sys
import threading
import time
from collections import deque

import numpy as np

from .audio import MODELS

GESTURES = ["none", "fist", "palm", "point", "thumb_down", "thumb_up", "victory", "love"]
FACE_POINTS = [
    int(n)
    for n in (
        "0 1 4 5 6 7 8 10 13 14 17 21 33 37 39 40 46 52 53 54 55 58 61 63 65 66 67 70 78 80 81 82 84 87 88 91 93 95 103 105 107 "
        "109 127 132 133 136 144 145 146 148 149 150 152 153 154 155 157 158 159 160 161 162 163 168 172 173 176 178 181 185 191 "
        "195 197 234 246 249 251 263 267 269 270 276 282 283 284 285 288 291 293 295 296 297 300 308 310 311 312 314 317 318 321 "
        "323 324 332 334 336 338 356 361 362 365 373 374 375 377 378 379 380 381 382 384 385 386 387 388 389 390 397 398 400 402 "
        "405 409 415 454 466 468 469 470 471 472 473 474 475 476 477"
    ).split()
]
BROW_DOWN, BROW_UP, EYE_WIDE, JAW_OPEN, FROWN, SMILE = (1, 2), (3, 4, 5), (21, 22), (25,), (30, 31), (44, 45)

sigmoid = lambda x: 1 / (1 + np.exp(-np.clip(x, -80, 80)))


def anchors(size):
    """The grid of places where the finders look: two per cell at stride 8, six at stride 16."""
    out = []
    for stride, n in ((8, 2), (16, 6)):
        g = (np.arange(size // stride) + 0.5) / (size // stride)
        y, x = np.meshgrid(g, g, indexing="ij")
        out.append(np.repeat(np.stack([x, y], -1).reshape(-1, 2), n, 0))
    return np.concatenate(out)


def crop(img, cx, cy, size, angle, n):
    """An n x n picture of a turned square, black outside the frame."""
    g = ((np.arange(n) + 0.5) / n - 0.5) * size
    x, y = np.meshgrid(g, g)
    c, s = math.cos(angle), math.sin(angle)
    px, py = cx + x * c - y * s - 0.5, cy + x * s + y * c - 0.5
    x0, y0 = np.floor(px).astype(int), np.floor(py).astype(int)
    fx, fy = (px - x0)[..., None], (py - y0)[..., None]
    h, w = img.shape[:2]

    def at(yy, xx):
        ok = (xx >= 0) & (xx < w) & (yy >= 0) & (yy < h)
        return img[yy.clip(0, h - 1), xx.clip(0, w - 1)] * ok[..., None]

    top = at(y0, x0) * (1 - fx) + at(y0, x0 + 1) * fx
    low = at(y0 + 1, x0) * (1 - fx) + at(y0 + 1, x0 + 1) * fx
    return ((top * (1 - fy) + low * fy) / 255).astype(np.float32)


class Finder:
    """A single-shot detector: the best box and its key points, in pixels."""

    def __init__(self, net, size, signed):
        self.net, self.size, self.signed, self.anchors = net, size, signed, anchors(size)

    def __call__(self, img, threshold=0.5):
        h, w = img.shape[:2]
        side = max(h, w)
        x = crop(img, w / 2, h / 2, side, 0, self.size)
        boxes, scores = self.net(x[None] * 2 - 1 if self.signed else x[None])
        score = sigmoid(scores[0, :, 0])
        i = int(score.argmax())
        if score[i] < threshold:
            return None
        # Average the overlapping answers, as the original does, for a steadier box.
        near = (np.abs(self.anchors - self.anchors[i]).max(1) < 0.12) & (score > threshold)
        b = boxes[0][near] / self.size
        b[:, :2] += self.anchors[near]
        b[:, 4:] += np.tile(self.anchors[near], (1, (b.shape[1] - 4) // 2))
        b = (b * score[near, None]).sum(0) / score[near].sum()
        off = np.array([(side - w) / 2, (side - h) / 2])
        return b[:2] * side - off, b[2:4] * side, b[4:].reshape(-1, 2) * side - off


def turn(a, b, target):
    """The angle that would make the line from a to b point at the target."""
    r = target - math.atan2(-(b[1] - a[1]), b[0] - a[0])
    return r - math.tau * math.floor((r + math.pi) / math.tau)


def place(points, center, size, angle, n):
    """Points from a crop back to pixels of the whole picture."""
    q = (points[:, :2] / n - 0.5) * size
    c, s = math.cos(angle), math.sin(angle)
    return np.stack([center[0] + q[:, 0] * c - q[:, 1] * s, center[1] + q[:, 0] * s + q[:, 1] * c], 1)


def shape_of(p, angle):
    """Hand points without position, size or tilt."""
    c, s = math.cos(angle), math.sin(-angle)
    q = np.stack([p[:, 0] * c - p[:, 1] * s, p[:, 1] * c + p[:, 0] * s, p[:, 2]], 1)
    q -= q[0]
    return (q / (np.ptp(q[:, :2], axis=0).max() + 1e-5))[None].astype(np.float32)


class Vision:
    """Seven MediaPipe networks for hands and faces."""

    def __init__(self):
        import onnxruntime as ort

        o = ort.SessionOptions()
        o.intra_op_num_threads = 2

        def load(name):
            s = ort.InferenceSession(str(MODELS / f"{name}.onnx"), o, providers=["CPUExecutionProvider"])
            names = [i.name for i in s.get_inputs()]
            return lambda *x: s.run(None, dict(zip(names, x)))

        self.find_hand = Finder(load("hand_detector"), 192, False)
        self.find_face = Finder(load("face_detector"), 128, True)
        self.hand_points, self.face_points = load("hand_landmarks_detector"), load("face_landmarks_detector")
        self.embed, self.classify, self.moves = (
            load("gesture_embedder"),
            load("canned_gesture_classifier"),
            load("face_blendshapes"),
        )

    def hand(self, img):
        """(gesture, how sure, palm x and y as a share of the picture), or None."""
        found = self.find_hand(img)
        if not found:
            return None
        center, size, kp = found
        angle = turn(kp[0], kp[2], math.pi / 2)
        size = size.max()
        center = center + np.array([math.sin(angle), -math.cos(angle)]) * 0.5 * size
        size *= 2.6
        pts, sure, right, world = self.hand_points(crop(img, *center, size, angle, 224)[None])
        if sure[0, 0] < 0.5:
            return None
        pts = pts.reshape(21, 3)
        flat = np.concatenate([place(pts, center, size, angle, 224), pts[:, 2:] * size / 224], 1)
        side = np.array([[right[0, 0]]], np.float32)
        # The gesture network wants to know which way the hand points, so both sets keep the tilt of the picture.
        p = self.classify(self.embed(shape_of(flat, 0), side, shape_of(world.reshape(21, 3), -angle))[0])[0][
            0
        ]
        i = int(p.argmax())
        h, w = img.shape[:2]
        return (
            GESTURES[i],
            float(p[i]),
            float(flat[[0, 5, 17], 0].mean() / w),
            float(flat[[0, 5, 17], 1].mean() / h),
            flat,
        )

    def face(self, img):
        """The 52 face movements from 0 to 1, or None."""
        found = self.find_face(img)
        if not found:
            return None
        center, size, kp = found
        angle, size = turn(kp[0], kp[1], 0), size.max() * 1.5
        pts, sure, _ = self.face_points(crop(img, *center, size, angle, 256)[None])
        if float(np.ravel(sure)[0]) < 0.5:
            return None
        flat = place(pts.reshape(478, 3), center, size, angle, 256)
        return self.moves(flat[FACE_POINTS][None].astype(np.float32))[0]


# What the camera sees -> what the lights do -----------------------------------
ACTIONS = {
    "wave": "effect",
    "thumb_up": "up",
    "thumb_down": "down",
    "victory": "random",
    "fist": "off",
    "palm": "on",
}


class Gestures:
    """Turns a stream of answers into single orders. A sign must be held; a wave is a hand going left and right."""

    HOLD = 0.7

    def __init__(self):
        self.sign, self.since, self.done, self.path = None, 0.0, False, deque(maxlen=30)
        self.quiet = 0.0

    def see(self, sign, x, t):
        """sign: None without a hand. x: 0 to 1 across the picture. Returns an order's name or None."""
        if sign is None:
            self.sign, self.done = None, False
            if self.path and t - self.path[-1][0] > 0.5:
                self.path.clear()
            return None
        self.path.append((t, x))
        if t < self.quiet:
            return None
        if sign in ("palm", "none") and self.waving(t):
            self.path.clear()
            self.quiet, self.sign = t + 1.2, None
            return "wave"
        if sign != self.sign:
            self.sign, self.since, self.done = sign, t, False
        moving = np.ptp([p for s, p in self.path if t - s < self.HOLD]) > 0.12
        if moving:
            self.since = t
        if not self.done and sign in ACTIONS and t - self.since >= self.HOLD:
            self.done = True
            return sign
        return None

    def waving(self, t):
        """True when the hand has moved from side to side a few times."""
        turns, low, high, way = 0, None, None, 0
        for s, x in self.path:
            if t - s > 1.8:
                continue
            low, high = (x, x) if low is None else (min(low, x), max(high, x))
            if way >= 0 and high - x > 0.08:
                turns, way, low = turns + (way != 0), -1, x
                high = x
            elif way <= 0 and x - low > 0.08:
                turns, way, high = turns + (way != 0), 1, x
                low = x
        return turns >= 2


def expression(b):
    """A plain word for the 52 face movements. It describes the face, not what someone feels."""
    g = lambda idx: float(np.mean([b[i] for i in idx]))
    score = {
        "smile": g(SMILE),
        "surprise": min(1, g(JAW_OPEN) * 0.9 + g(EYE_WIDE)) * (0.4 + g(BROW_UP)),
        "frown": g(BROW_DOWN) * 0.7 + g(FROWN) if g(SMILE) < 0.3 else 0.0,
    }
    best = max(score, key=score.get)
    return best if score[best] > 0.4 else "calm"


LOOKS = {
    "smile": [[1, 0.55, 0], [1, 0.8, 0], [1, 0.45, 0.1], [1, 0.15, 0.45]],
    "surprise": [[1, 1, 1], [0, 0.9, 1], [0.5, 0.3, 1], [1, 1, 1]],
    "frown": [[1, 0.06, 0], [0.8, 0, 0.25], [0.8, 0, 0.25], [1, 0.06, 0]],
    "calm": [[0, 0.45, 1], [0, 0.75, 0.75], [0.1, 0.6, 0.9], [0.3, 0.3, 1]],
}


class Camera(threading.Thread):
    """Closed unless `on`. That choice is never saved, so the camera is always off after a start."""

    def __init__(self, on_order):
        super().__init__(daemon=True)
        self.on, self.on_order, self.vision, self.error = False, on_order, None, ""
        self.face, self.sign, self.order, self.order_at, self.ms, self.live = "", None, "", 0.0, 0.0, False
        self.seen = 0.0  # when it last saw a face
        self.mood = np.array(LOOKS["calm"])
        self.votes = deque(maxlen=5)

    def colors(self):
        return self.mood

    def look(self, img, gestures, now):
        """Handle one picture (RGB)."""
        t = time.perf_counter()
        hand = self.vision.hand(img)
        self.sign = hand[0] if hand and hand[1] > 0.55 else "none" if hand else None
        got = gestures.see(self.sign, hand[2] if hand else 0, now)
        if got:
            self.order, self.order_at = got, now
            self.on_order(ACTIONS[got])
        b = self.vision.face(img)
        if b is None:
            self.face = ""
        else:
            self.seen = now
            self.votes.append(expression(b))
            self.face = max(set(self.votes), key=self.votes.count)
            self.mood = np.array(LOOKS[self.face])
        self.ms = (time.perf_counter() - t) * 1000

    def run(self):
        while True:
            if not self.on:
                time.sleep(0.2)
                continue
            self.error, cap = "", None
            try:
                import cv2

                if self.vision is None:
                    self.vision = Vision()
                cap = cv2.VideoCapture(0, cv2.CAP_MSMF if sys.platform == "win32" else cv2.CAP_ANY)
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                if not cap.isOpened():
                    raise OSError(
                        "no webcam answered. Another app may be using it, or its privacy switch is on"
                    )
                gestures, missed, self.seen = Gestures(), 0, time.monotonic()
                while self.on:
                    start = time.monotonic()
                    ok, frame = cap.read()
                    missed = 0 if ok else missed + 1
                    if missed > 20:
                        raise OSError("the webcam stopped sending pictures")
                    if ok:
                        self.live = True
                        self.look(frame[:, :, ::-1], gestures, start)
                    time.sleep(max(0.01, 0.09 - (time.monotonic() - start)))
            except Exception as e:
                self.error, self.on = f"Can't use the webcam: {e}", False
            finally:
                if cap is not None:
                    cap.release()
                self.live, self.sign, self.face = False, None, ""

    def info(self):
        return {
            "on": self.on,
            "live": self.live,
            "face": self.face,
            "sign": self.sign,
            "ms": round(self.ms),
            "error": self.error,
            "order": self.order if time.monotonic() - self.order_at < 3 else "",
        }
