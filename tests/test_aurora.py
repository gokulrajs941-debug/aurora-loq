import hashlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from threading import Thread
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import run
from aurora import (
    apps,
    audio,
    beat,
    coach,
    context,
    day,
    device,
    effects,
    engine,
    focus,
    game,
    habits,
    hotkeys,
    keys,
    looks,
    mood,
    remote,
    screen,
    server,
    sight,
    sky,
    speech,
    stats,
    system,
    timer,
    update,
    vision,
    words,
)


class FakeHid:
    def __init__(self):
        self.sent, self.fail = [], False

    def send_feature_report(self, p):
        if self.fail:
            return -1
        self.sent.append(bytes(p))
        return len(p)

    def close(self):
        pass


def hid_row(pid, page=0xFF89, usage=0xCC):
    return {"vendor_id": 0x048D, "product_id": pid, "usage_page": page, "usage": usage, "path": b"x"}


class Device(unittest.TestCase):
    def test_packet_layout(self):
        p = device.packet([[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 300]])
        self.assertEqual(p, bytes([0xCC, 0x16, 1, 1, 2, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 255]) + bytes(16))

    def test_pick_needs_the_4_zone_interface(self):
        self.assertIsNone(device.pick([hid_row(0xC993, usage=0x07), hid_row(0x5702)]))
        self.assertEqual(device.pick([hid_row(0xC9AA), hid_row(0xC993)])["product_id"], 0xC993)

    def test_unlisted_keyboard_gets_nothing_until_allowed(self):
        fake = FakeHid()
        fake.open_path = lambda p: None
        mod = mock.Mock()
        mod.device.return_value = fake
        with (
            mock.patch.object(device, "scan", return_value=([hid_row(0xC9AA)], None)),
            mock.patch.dict(sys.modules, hid=mod),
        ):
            k = device.Keyboard()
            self.assertFalse(k.write([[1, 1, 1]] * 4))
            self.assertEqual(k.status["state"], "unlisted")
            self.assertEqual(fake.sent, [])
            k.allow_unlisted, k.next_try = True, 0
            self.assertTrue(k.write([[1, 1, 1]] * 4))
            self.assertEqual(len(fake.sent), 1)

    def test_repeats_are_skipped_and_failure_disconnects(self):
        k, k_dev = device.Keyboard(), FakeHid()
        k.dev = k_dev
        k.write([[1, 1, 1]] * 4)
        k.write([[1, 1, 1]] * 4)
        k.write([[2, 1, 1]] * 4)
        self.assertEqual(len(k_dev.sent), 2)
        k_dev.fail = True
        self.assertFalse(k.write([[3, 1, 1]] * 4))
        self.assertIsNone(k.dev)


class Lights(unittest.TestCase):
    def test_every_effect_stays_in_range_and_moves(self):
        z = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 1.0]])
        for name, f in effects.EFFECTS.items():
            for d in (1, -1):
                a = np.array([f(t, z, d) for t in np.arange(0, 30, 0.1)])
                self.assertEqual(a.shape[1:], (4, 3), name)
                self.assertTrue((a >= -1e-9).all() and (a <= 1 + 1e-9).all(), name)
                if name != "static":
                    self.assertGreater(a.std(0).max(), 0.05, name)

    def test_screen_finds_the_vivid_colour_not_the_average(self):
        img = np.full((60, 160, 3), 0.25)
        for i, c in enumerate([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0.8, 0]]):
            img[10:40, i * 40 + 5 : i * 40 + 30] = c
        out, _ = screen.zones(img)
        np.testing.assert_allclose(out, [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0.8, 0]], atol=0.02)
        self.assertTrue(np.isfinite(screen.zones(np.zeros((60, 160, 3)))[0]).all())


class Sound(unittest.TestCase):
    def test_bands_follow_frequency(self):
        for hz, band in ((80, 0), (300, 1), (1500, 2), (5000, 3)):
            l = audio.Listener()
            l.feed(np.sin(2 * np.pi * hz * np.arange(48000) / 48000).astype("f") * 0.3)
            l.analyse()
            self.assertEqual(int(l.bands.argmax()), band)
        l.last_audio = 0
        for _ in range(80):
            l.analyse()
        self.assertLess(l.bands.max(), 0.01)

    def test_model_runs_and_silence_is_quiet(self):
        m = audio.SoundModel()
        self.assertEqual(len(m.names), 521)
        p = m(np.zeros(audio.WINDOW, "f"))
        self.assertEqual(m.names[p.argmax()], "Silence")
        self.assertEqual(m.mood(p, 0), "quiet")
        for group in (audio.SPEECH, audio.ACTION, audio.NATURE, *audio.MUSIC.values()):
            for n in group:
                self.assertIn(n, m.idx)

    def test_resampling_keeps_pitch(self):
        x = np.sin(2 * np.pi * 440 * np.arange(44100) / 44100)
        f = np.abs(np.fft.rfft(audio.to_16k(x, 44100)))
        self.assertAlmostEqual(f.argmax() * 16000 / audio.WINDOW, 440, delta=2)


class Habit(unittest.TestCase):
    def test_gradients(self):
        r = np.random.default_rng(1)
        n = habits.Net(1)
        x, y, w = r.normal(size=(5, context.SIZE)), r.random((5, 12)), r.random(5)
        _, g = n.loss_grad(x, y, w, decay=0)
        for i in range(6):
            for ix in [tuple(r.integers(0, s) for s in n.p[i].shape) for _ in range(5)]:
                keep = n.p[i][ix]
                n.p[i][ix] = keep + 1e-5
                up = n.loss_grad(x, y, w, 0)[0]
                n.p[i][ix] = keep - 1e-5
                dn = n.loss_grad(x, y, w, 0)[0]
                n.p[i][ix] = keep
                self.assertAlmostEqual((up - dn) / 2e-5, g[i][ix], places=7)

    def test_learns_and_survives_restart(self):
        c = lambda h, app: {"hour": h, "day": 2, "cpu": 0.2, "active": 0.3, "battery": False, "app": app}
        red, green = [[1, 0, 0]] * 4, [[0, 1, 0]] * 4
        with tempfile.TemporaryDirectory() as d:
            h = habits.Habits(d)
            for i in range(3):
                h.teach(c(21 + i * 0.3, "game"), red)
                h.teach(c(10 + i * 0.3, "code"), green)
            end = time.time() + 30
            while (h.busy or h.version < 7) and time.time() < end:
                time.sleep(0.05)
            h = habits.Habits(d)
            self.assertEqual(len(h.examples), 6)
            # moments near, not equal to, the taught ones
            self.assertLess(np.abs(h.predict(c(22.2, "game")) - red).mean(), 0.15)
            self.assertLess(np.abs(h.predict(c(9.6, "code")) - green).mean(), 0.15)


class Typing(unittest.TestCase):
    def test_faster_than_normal_raises_energy(self):
        def run(rate):
            r, t, nxt = keys.Rhythm(), 0.0, 0.0
            for i in range(1500):
                t += 0.02
                speed = 3.5 if i < 1000 else rate
                if t >= nxt:
                    r.hit(i % 4, t)
                    nxt = t + 1 / speed
                r.update(t, 0.02)
            c = r.colors(t)
            self.assertTrue((c >= 0).all() and (c <= 1).all())
            return r.energy

        self.assertLess(run(1.5), run(3.5))
        self.assertLess(run(3.5), run(9))

    def test_zones(self):
        self.assertEqual([keys.ZONE[ord(c)] for c in "AFK"], [0, 1, 2])
        self.assertEqual(keys.ZONE[0x65], 3)


class App(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.e = engine.Engine(self.tmp.name, simulate=True)
        self.e.set({"idle_minutes": 0})  # a build machine counts as idle, which would dim the keys

    def test_every_mode_steps(self):
        for m in engine.MODES:
            self.e.set({"mode": m})
            for _ in range(5):
                self.e.step(1 / 30)
            self.assertTrue(all(0 <= v <= 255 for z in self.e.shown for v in z), m)

    def test_controls(self):
        self.e.set({"mode": "static", "colors": [[200, 0, 0]] * 4, "smoothing": 0})
        self.e.step(0.03)
        self.assertEqual(self.e.shown[0], [200, 0, 0])
        self.e.set({"brightness": 0.5})
        self.e.step(0.03)
        self.assertEqual(self.e.shown[0], [100, 0, 0])
        self.e.set({"on": False})
        for _ in range(100):
            self.e.step(0.05)
        self.assertEqual(self.e.shown, [[0, 0, 0]] * 4)

    def test_boost_lifts_dim_colours_and_keeps_hue(self):
        c = np.array([[0.2, 0.1, 0], [0, 0, 0], [1, 0, 0], [0.02, 0.02, 0.02]])
        out = engine.lift(c, 0.7, 0.12)
        self.assertGreater(out[0, 0], 0.5)
        self.assertAlmostEqual(out[0, 1] / out[0, 0], 0.5)
        self.assertEqual(out[1].tolist(), [0, 0, 0])
        self.assertEqual(out[2].tolist(), [1, 0, 0])
        np.testing.assert_allclose(engine.lift(c[:3], 0, 0), c[:3])

    def test_shortcuts(self):
        go, s = lambda a: hotkeys.act(self.e, a), self.e.settings
        codes = [k[1] for k in hotkeys.KEYS]
        self.assertEqual(len(codes), len(set(codes)))
        for _, _, action, _ in hotkeys.KEYS:
            if action != "teach":
                go(action)
        go("power")
        self.assertEqual(s["on"], False)
        go("mode:sound")
        self.assertEqual((s["on"], s["mode"]), (True, "sound"))
        go("effect")
        self.assertEqual(s["mode"], "static")
        go("effect")
        self.assertEqual(s["mode"], "breathe")
        go("mode:sound")
        go("random")
        self.assertEqual(s["mode"], "static")
        for _ in range(15):
            go("down")
        self.assertEqual(s["brightness"], 0)
        for _ in range(15):
            go("up")
        self.assertEqual(s["brightness"], 1)
        with mock.patch.object(self.e, "teach"):
            go("teach")
        self.e.step(0.03)
        self.assertEqual(self.e.shown, [[255] * 3] * 4)

    def test_autopilot_picks(self):
        s, l = self.e.sensor, self.e.ears
        s.update = lambda: None
        for app, song, active, want in (
            ("game", "calm", 0, "game"),
            ("other", "energetic", 0, "sound"),
            ("code", "quiet", 1, "typing"),
            ("other", "quiet", 0, "habits"),
        ):
            s.app, l.mood, s.active, self.e._auto_since = app, song, active, -99
            self.assertEqual(self.e.choose(), want)

    def test_profiles_and_bad_settings(self):
        self.e.set({"mode": "fire"})
        self.e.profile("save", "Night")
        self.e.set({"mode": "wave"})
        again = engine.Engine(self.tmp.name, simulate=True)
        again.profile("apply", "Night")
        self.assertEqual(again.settings["mode"], "fire")
        for bad in ({"mode": "x"}, {"speed": "nan"}, {"colors": [[1]]}, {"zzz": 1}):
            with self.assertRaises((ValueError, TypeError)):
                self.e.set(bad)
        (Path(self.tmp.name) / "settings.json").write_text("{broken")
        self.assertEqual(engine.Engine(self.tmp.name, simulate=True).settings["mode"], "aurora")

    def test_ask_in_words(self):
        said = self.e.obey("rainy night in Tokyo", spoken=False)
        self.assertIn("rain", said)
        self.assertIn("Tokyo", said)
        self.assertEqual(self.e.settings["mode"], "rain")
        self.e.obey("make it blue")
        self.assertEqual(self.e.settings["colors"][0], self.e.settings["colors"][3])
        self.assertGreater(self.e.settings["colors"][0][2], 200)
        self.e.obey("game mode")
        self.assertEqual(self.e.settings["mode"], "game")
        self.e.obey("start focus")
        self.assertEqual(self.e.focus.phase, "work")
        self.e.obey("lights off")
        self.assertFalse(self.e.settings["on"])
        with self.assertRaises(ValueError):
            self.e.obey("tax paperwork")

    def test_game_looks_are_saved_and_used(self):
        self.e.sensor.exe = "racer"
        self.e.set({"mode": "static", "colors": [[0, 255, 0]] * 4})
        self.e.game_look("save")
        self.assertIn("racer", engine.Engine(self.tmp.name).settings["games"])
        self.e.set({"mode": "game", "colors": [[255, 0, 0]] * 4})
        np.testing.assert_allclose(self.e.target("game", 0.03), [[0, 1, 0]] * 4)
        self.e.game_look("delete", "racer")
        self.assertEqual(self.e.settings["games"], {})

    def test_focus_and_alerts_reach_the_keys(self):
        self.e.set({"mode": "static", "colors": [[255, 255, 255]] * 4, "on": True})
        self.e.focus_timer(True)
        for _ in range(60):
            self.e.step(0.033)
        self.assertEqual(self.e.active, "focus")
        self.assertLess(self.e.shown[0][0], 30)
        self.e.monitor.alerts.show("battery", time.monotonic() - 0.05, 5)
        self.e.step(0.033)
        self.assertGreater(self.e.shown[0][0], 200)

    def test_effect_maker_and_sharing(self):
        fx = {"frames": [[[255, 0, 0]] * 4, [[0, 0, 255]] * 4], "step": 0.5, "smooth": True}
        self.assertEqual(self.e.custom({"do": "save", "name": "Two", "effect": fx}), "Two")
        self.assertEqual(self.e.settings["mode"], "custom")
        np.testing.assert_allclose(looks.play(fx, 0.25)[0], [0.5, 0, 0.5])
        np.testing.assert_allclose(looks.play({**fx, "smooth": False}, 0.25)[0], [1, 0, 0])
        code = self.e.custom({"do": "share", "name": "Two", "effect": True})
        self.assertEqual(
            self.e.custom({"do": "load", "code": code[:30] + "\n" + code[30:]}), "Two 2"
        )  # line breaks from chat apps
        self.assertEqual(self.e.settings["customs"]["Two 2"], self.e.settings["customs"]["Two"])
        self.assertEqual(engine.Engine(self.tmp.name).settings["customs"]["Two"]["step"], 0.5)
        self.e.set({"mode": "wave", "brightness": 0.5})
        code = self.e.custom({"do": "share"})
        self.e.set({"mode": "fire"})
        self.assertEqual(self.e.custom({"do": "load", "code": code}), "Shared look")
        self.assertEqual((self.e.settings["mode"], self.e.settings["brightness"]), ("wave", 0.5))
        before = json.dumps(self.e.settings)
        for bad in (
            "hello",
            "AURORA1.@@@",
            "AURORA1.",
            looks.share("x", {"frames": []}),
            looks.share("x", {"frames": [[[1, 2]]], "step": 1}),
            looks.share("x", {"mode": "nope"}),
            looks.share("x", {"frames": 5, "step": 1}),
        ):
            with self.assertRaises((ValueError, TypeError, KeyError)):
                self.e.custom({"do": "load", "code": bad})
        self.assertEqual(json.dumps(self.e.settings), before)

    def test_stats_count_only_lit_time(self):
        self.e.set({"mode": "fire"})
        for _ in range(60):
            self.e.step(1)
        self.assertAlmostEqual(self.e.stats.info(self.e.habits)["modes"]["fire"], 1, 1)
        self.e.set({"on": False})
        for _ in range(60):
            self.e.step(1)
        self.assertLess(self.e.stats.d["modes"]["fire"], 1.1)
        self.e.stats.save()
        self.assertEqual(len(stats.Stats(self.tmp.name).d["hours"]), 24)

    def test_webcam_is_off_at_the_start(self):
        self.assertFalse(self.e.camera.on)
        self.assertNotIn("camera", self.e.settings)

    def test_helper(self):
        say = lambda t: self.e.obey(t, spoken=False)
        self.assertIn("21:00", say("Make it calmer at night."))
        x = self.e.settings["schedule"][0]
        self.assertEqual((x["at"], len(x["days"])), ("21:00", 7))
        self.assertLess(self.e.settings["profiles"][x["do"][8:]]["speed"], 1)
        self.assertEqual(self.e.settings["speed"], 1)
        say("turn off the lights at 11:30 pm on weekdays")
        self.assertIn({"at": "23:30", "days": [0, 1, 2, 3, 4], "do": "off"}, self.e.settings["schedule"])
        say("every morning at 7 use sky mode")
        self.assertIn({"at": "07:00", "days": list(range(7)), "do": "mode:sky"}, self.e.settings["schedule"])
        before = self.e.settings["colors"]
        say("make it a bit warmer")
        self.assertNotEqual(self.e.settings["colors"], before)
        say("undo")
        self.assertEqual(self.e.settings["colors"], before)
        say("when I open Spotify, make it green")
        self.assertGreater(self.e.settings["apps"]["spotify"][0][1], 150)
        say("make it red when I play valorant")
        self.assertEqual(self.e.settings["games"]["valorant-win64-shipping"]["colors"][0][0], 255)
        say("start a 45 minute focus")
        self.assertEqual((self.e.focus.phase, self.e.focus.length), ("work", 2700))
        say("stop the focus timer")
        say("save this as study")
        say("fire")
        say("use study")
        self.assertEqual(self.e.settings["mode"], "apps")
        say("my eyes hurt")
        self.assertLess(self.e.settings["brightness"], 1)
        self.assertIn("mode is on", say("what mode is on?"))
        engine.Engine(self.tmp.name)  # everything it saved can be read again

    def test_photo(self):
        self.e.photo([[200, 30, 20]] * 900 + [[20, 40, 200]] * 900)
        c = np.array(self.e.settings["colors"])
        self.assertTrue((c[:, 0] > 200).any() and (c[:, 2] > 200).any())
        for bad in ([[1, 2, 3]], [[float("nan")] * 3] * 100):
            with self.assertRaises(ValueError):
                self.e.photo(bad)

    def test_games(self):
        a = self.e.arcade
        a.start("reaction", 0)
        a.press(0, 0.1)
        self.assertEqual((a.state, a.counts), ("over", False))
        a.start("reaction", 0)
        now = 0
        for _ in range(5):
            now = a.at + 0.01
            a.colors(now)
            self.assertEqual(a.state, "go")
            now += 0.25
            a.press(a.zone, now)
        self.assertEqual((a.state, a.counts, round(a.score, -1)), ("over", True, 250))
        a.start("memory", 100)
        now = 100
        for n in range(1, 4):
            now = a.at + a.pace * n + 0.01
            a.colors(now)
            self.assertEqual((a.state, len(a.order)), ("repeat", n))
            for z in list(a.order):
                now += 0.2
                a.press(z, now)
        now = a.at + a.pace * 4 + 0.01
        a.press((a.order[0] + 1) % 4, now)
        self.assertEqual((a.state, a.score), ("over", 3))
        a.start("reaction", 0)
        a.colors(100)
        self.assertIsNone(a.game)  # left alone

    def test_typing_coach(self):
        c = coach.Coach(self.tmp.name)
        told = []
        for m in range(1000, 1040):
            slow = m >= 1030
            for i in range(120 if slow else 200):
                c.hit(i % (10 if slow else 25) == 0, m * 60 + i * 0.2)
            if c.turn((m + 1) * 60):
                told.append(m)
        self.assertEqual(len(told), 1)
        self.assertGreater(told[0], 1030)
        self.assertEqual(c.info()["speed"], 22)
        c.save()
        self.assertEqual(coach.Coach(self.tmp.name).days, c.days)
        c.forget()
        self.assertFalse((Path(self.tmp.name) / "typing.json").exists())
        self.assertFalse(self.e.settings["coach"])

    def test_countdown(self):
        self.e.focus_timer(True)
        self.e.obey("set a timer for 10 minutes", spoken=False)
        c = self.e.countdown
        self.assertEqual((c.length, bool(self.e.focus.phase)), (600, False))
        self.e.step(0.03)
        self.assertEqual(self.e.active, "countdown")
        c.start(100, now=0)
        z = np.ones((4, 3))
        half = c.colors(z, 50)
        self.assertGreater(half[:2].min(), 0.9)
        self.assertLess(half[2:].max(), 0.1)
        c.colors(z, 101)
        self.assertTrue(c.on)
        c.colors(z, 109)
        self.assertFalse(c.on)
        self.e.obey("5 minute timer", spoken=False)
        self.e.obey("stop the timer", spoken=False)
        self.assertFalse(c.on)
        with self.assertRaises(ValueError):
            self.e.count(float("nan"))

    def test_downloads(self):
        folder = Path(self.tmp.name) / "dl"
        folder.mkdir()
        f = folder / "film.crdownload"
        d = timer.Downloads(folder)
        f.write_bytes(b"x")
        self.assertIsNone(d.look(1))
        os.truncate(f, 30_000_000)
        self.assertIsNone(d.look(2))
        self.assertGreater(d.info()["speed"], 5)
        f.unlink()
        self.assertEqual(d.look(3), "finished")
        self.assertIsNone(d.look(4))

    def test_calendar(self):
        text = (Path(__file__).parent.parent / "installer/smoke.ics").read_text()
        now = 1782864000  # 2026-07-01 00:00 UTC, 05:30 in India
        self.assertEqual(timer.upcoming(text, now)[0], (now + 3600, "Hourly test"))
        c = timer.Calendar(self.tmp.name)
        c.events = [(now + 900, "Maths")]
        self.assertIsNone(c.check(10, now))
        self.assertEqual(c.check(10, now + 400), "Maths")
        self.assertIsNone(c.check(10, now + 401))
        with self.assertRaises(ValueError):
            c.set("http://example.com/a.ics")
        c.set("webcal://example.com/secret.ics")
        self.assertNotIn("secret", json.dumps(c.info()))
        self.assertTrue(timer.Calendar(self.tmp.name).url.startswith("https"))
        c.set("")
        self.assertFalse(c.file.exists())

    def test_plugins(self):
        e = self.e
        f = e.plugins.folder / "comet.py"
        self.assertTrue(f.exists())
        with self.assertRaises(ValueError):
            e.plugin({"do": "allow", "file": "comet.py", "sum": "0"})
        self.assertIsNone(
            e.plugins.run("comet.py", 1, np.ones((4, 3)), {})
        )  # never runs before it is allowed
        e.plugin(
            {"do": "allow", "file": "comet.py", "sum": e.plugin({"do": "read", "file": "comet.py"})["sum"]}
        )
        e.step(0.03)
        self.assertEqual((e.active, e.error), ("plugin", ""))
        self.assertEqual(e.plugins.run("comet.py", 1, np.ones((4, 3)), {}).shape, (4, 3))
        f.write_text("raise SystemExit")
        e.plugins.forget("comet.py")
        self.assertIsNone(e.plugins.run("comet.py", 1, np.ones((4, 3)), {}))
        self.assertTrue(e.plugins.files()[0]["changed"])
        e.plugin(
            {"do": "allow", "file": "comet.py", "sum": e.plugin({"do": "read", "file": "comet.py"})["sum"]}
        )
        e.step(0.03)
        self.assertIn("SystemExit", e.plugins.files()[0]["error"])
        for bad in ("../x.py", "x.txt", "a/b.py"):
            with self.assertRaises(ValueError):
                e.plugin({"do": "add", "file": bad, "source": ""})

    def test_phone_remote(self):
        r = self.e.remote
        r.fresh = False
        ask = lambda d, key, host=None: self.phone(r, d, key, host)
        with mock.patch.object(remote.Remote, "code", lambda s, fresh=False: "k" * 24):
            r.open(remote.address())
        if not r.server:
            self.skipTest(r.error)
        try:
            self.assertEqual(ask({}, "wrong")[0], 403)
            self.assertEqual(ask({}, "k" * 24, "evil.example")[0], 404)
            self.assertEqual(ask({"do": "set", "mode": "wave", "on": True}, "k" * 24)[1]["mode"], "wave")
            ask({"do": "set", "mode": "webcam"}, "k" * 24)
            ask({"do": "set", "allow_unlisted": True, "remote": True}, "k" * 24)
            self.assertEqual(
                (self.e.settings["mode"], self.e.settings["allow_unlisted"], self.e.settings["remote"]),
                ("wave", False, False),
            )
            self.assertEqual(ask({"do": "quit"}, "k" * 24)[0], 400)
            self.assertGreater(len(r.info()["rows"]), 20)
        finally:
            r.stop()

    def phone(self, r, d, key, host):
        import http.client

        ip, port = r.server.server_address
        c = http.client.HTTPConnection(ip, port, timeout=5)
        c.request("POST", "/api", json.dumps(d), {"X-Key": key, **({"Host": host} if host else {})})
        a = c.getresponse()
        return a.status, json.loads(a.read())

    def test_second_start_finds_the_first(self):
        opened, file = [], Path(self.tmp.name) / "running.json"
        note = [file]
        self.assertFalse(run.already_running(note, True))
        self.e.open_window = lambda: opened.append(1)
        srv, url = server.make(self.e)
        Thread(target=srv.serve_forever, daemon=True).start()
        file.write_text(json.dumps({"url": url}))
        self.assertTrue(run.already_running(note, False))
        self.assertEqual(opened, [])
        self.assertTrue(run.already_running(note, True))
        self.assertEqual(opened, [1])
        file.write_text(json.dumps({"url": url + "x"}))
        self.assertFalse(run.already_running(note, True))
        srv.shutdown()
        srv.server_close()
        file.write_text(json.dumps({"url": url}))
        self.assertFalse(run.already_running(note, True))

    def test_an_older_copy_is_replaced(self):
        file = Path(self.tmp.name) / "running.json"
        srv, url = server.make(self.e)
        Thread(target=srv.serve_forever, daemon=True).start()
        file.write_text(json.dumps({"url": url}))

        def leave():  # what run.py does when it stops
            while self.e.running:
                time.sleep(0.02)
            srv.shutdown()
            srv.server_close()
            file.unlink()

        Thread(target=leave, daemon=True).start()
        for old in ({"version": "1.0"}, None):  # the first versions had no number at all
            with mock.patch.object(self.e.updater, "info", return_value=old):
                self.assertFalse(run.already_running([file], True))
                self.assertFalse(self.e.running)

    def test_settings_move_to_the_installed_app(self):
        with tempfile.TemporaryDirectory() as d:
            old, new = Path(d) / "old", Path(d) / "new"
            (old / "voice").mkdir(parents=True)
            for f in ("settings.json", "running.json", "voice/complete"):
                (old / f).write_text("{}")
            run.bring_settings(new, [old])
            self.assertTrue((new / "voice/complete").exists())
            self.assertFalse((new / "running.json").exists())
            (old / "settings.json").write_text('{"on": 1}')
            run.bring_settings(new, [old])
            self.assertEqual((new / "settings.json").read_text(), "{}")

    def test_server_needs_key_and_host(self):
        srv, url = server.make(self.e)
        Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base, key = url.split("/#")

        def call(path, body, **h):
            try:
                with urllib.request.urlopen(
                    urllib.request.Request(base + path, json.dumps(body).encode(), h), timeout=5
                ) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code

        self.assertEqual(call("/api/set", {"mode": "fire"}, **{"X-Key": key}), 200)
        self.assertEqual(call("/api/set", {"mode": "wave"}), 403)
        self.assertEqual(call("/api/set", {"mode": "wave"}, **{"X-Key": key, "Host": "evil.example"}), 403)
        self.assertEqual(call("/api/set", {"mode": "nope"}, **{"X-Key": key}), 400)
        self.assertEqual(self.e.settings["mode"], "fire")


class Beats(unittest.TestCase):
    def test_predicts_the_beat(self):
        r, n = 44100, 44100 * 14
        for bpm in (90, 128):
            x, clicks = np.random.default_rng(0).normal(0, 0.003, n), np.arange(0.4, 13.8, 60 / bpm)
            for t in clicks:
                q = np.arange(int(0.08 * r)) / r
                i = int(t * r)
                m = min(len(q), n - i)
                x[i : i + m] += (0.6 * np.exp(-q * 40) * np.sin(377 * q))[:m]
            b = beat.Beat(r)
            for i in range(0, n, 1100):
                b.feed(x[i : i + 1100].astype(np.float32), 50 + (i + 1100) / r)
            self.assertAlmostEqual(b.bpm, bpm, delta=1)
            since = b.phase(63.5)[0]
            true = 13.5 - clicks[clicks <= 13.5].max()
            self.assertLess(abs((since - true + 0.2) % b.period - 0.2), 0.03)
            self.assertGreater(b.pulse(63.5 - since + 0.01), 0.8)
            self.assertEqual(b.pulse(70), 0)

    def test_key_and_mood_colours(self):
        r, t = 48000, np.arange(48000 * 2) / 48000
        chord = lambda *n: sum(np.sin(2 * np.pi * 261.63 * 2 ** (k / 12) * t) for k in n)
        self.assertEqual(mood.key(mood.notes(chord(0, 4, 7, 12), r))[:2], (0, True))
        self.assertEqual(mood.key(mood.notes(chord(9, 12, 16, 21), r))[:2], (9, False))
        m = mood.Mood()
        m.happy = m.wild = 0.8
        hot = m.palette()
        m.happy = m.wild = -0.8
        cold = m.palette()
        self.assertGreater(hot[:, 0].mean(), hot[:, 2].mean() + 0.3)
        self.assertGreater(cold[:, 2].mean(), cold[:, 0].mean() + 0.3)


class Webcam(unittest.TestCase):
    def test_signs_must_be_held_and_fire_once(self):
        g = vision.Gestures()
        got = [g.see("thumb_up", 0.5, i / 10) for i in range(30)]
        self.assertEqual(got.count("thumb_up"), 1)
        self.assertIsNone(got[3])
        g.see(None, 0, 3.1)
        self.assertIn("fist", [g.see("fist", 0.5, 3.2 + i / 10) for i in range(12)])
        g = vision.Gestures()
        self.assertEqual({g.see(("fist", "none")[i % 2], 0.5, i / 10) for i in range(20)}, {None})

    def test_wave(self):
        g = vision.Gestures()
        got = [g.see("palm", 0.5 + 0.15 * np.sin(i / 10 * 9), i / 10) for i in range(16)]
        self.assertIn("wave", got)
        self.assertNotIn("palm", got)
        g = vision.Gestures()
        got = [g.see("palm", 0.2 + i * 0.03, i / 10) for i in range(20)]
        self.assertNotIn("wave", got)

    def test_empty_picture_and_expressions(self):
        v = vision.Vision()
        img = np.full((480, 640, 3), 90, np.uint8)
        self.assertIsNone(v.hand(img))
        self.assertIsNone(v.face(img))
        b = np.zeros(52)
        self.assertEqual(vision.expression(b), "calm")
        b[[44, 45]] = 0.8
        self.assertEqual(vision.expression(b), "smile")


class Day(unittest.TestCase):
    def test_sun_height(self):
        # Equator at the March equinox: overhead at noon, on the horizon at 6 and 18. Then midsummer in Stockholm.
        noon = 1742472000 + 7 * 60  # 20 March 2025, 12:07 UTC
        self.assertGreater(sky.sun(0, 0, noon)[0], 89)
        self.assertAlmostEqual(sky.sun(0, 0, noon - 6 * 3600)[0], 0, delta=1)
        self.assertTrue(sky.sun(0, 0, noon - 3600)[1])
        self.assertFalse(sky.sun(0, 0, noon + 3600)[1])
        self.assertAlmostEqual(sky.sun(59.3, 18.1, 1750502880)[0], 54.1, delta=0.5)

    def test_sky_colours(self):
        s = sky.Sky({"place": {"name": "x", "lat": 0, "lon": 0}})
        s.next, s.known = 9e9, {"name": "x", "lat": 0, "lon": 0}
        noon = 1742472420
        for w in ("clear", "cloudy", "rain", "storm", "snow", "fog"):
            s.weather = w
            for t in range(40):
                c = s.colors(t / 5, noon)
                self.assertTrue(((c >= 0) & (c <= 1)).all())
        s.weather = "clear"
        day_, night = s.colors(0, noon).mean(), s.colors(0, noon + 43200).mean()
        self.assertGreater(day_, night * 3)
        low = s.colors(0, noon + 21000)
        self.assertGreater(low[0, 0], low[0, 2])
        self.assertGreater(low[0, 0], low[3, 0])  # sunset glows on the left
        self.assertEqual(
            [sky.kind(c) for c in (0, 3, 45, 61, 75, 81, 86, 95)],
            ["clear", "cloudy", "fog", "rain", "snow", "rain", "snow", "storm"],
        )

    def test_weather_is_asked_for_by_town_only(self):
        with mock.patch.object(
            sky,
            "ask",
            return_value={
                "results": [
                    {"name": "Chennai", "country": "India", "latitude": 13.0878, "longitude": 80.2785}
                ]
            },
        ):
            self.assertEqual(sky.find_town("chennai"), {"name": "Chennai, India", "lat": 13.1, "lon": 80.3})
        with mock.patch.object(sky, "ask", side_effect=AssertionError("asked without a town")):
            sky.Sky({"place": {}}).colors(0)

    def test_schedule(self):
        at = lambda h, m, s=0: time.mktime((2026, 12, 28, h, m, s, 0, 0, -1))  # a Monday
        e = [{"at": "21:30", "days": [0], "do": "off"}, {"at": "21:30", "days": [1], "do": "mode:fire"}]
        self.assertEqual(day.due(e, at(21, 29, 40), at(21, 30, 2)), e[:1])
        self.assertEqual(day.due(e, at(21, 30, 2), at(21, 31, 1)), [])
        self.assertEqual(day.due(e, at(20, 0), at(22, 0)), [])  # woke from a long sleep
        for bad in (
            {"at": "9", "days": [1], "do": "off"},
            {"at": "9:00", "days": [], "do": "off"},
            {"at": "9:00", "days": [1], "do": "mode:x"},
        ):
            with self.assertRaises(ValueError):
                engine.clean({"schedule": [bad]})

    def test_smart_sleep_learns(self):
        with tempfile.TemporaryDirectory() as d:
            s = day.Sleeper(d)
            self.assertEqual(s.patience, 90)
            for _ in range(20):
                s.update(100, 300, watching=True)
                s.update(0, 300)
            self.assertAlmostEqual(s.patience, 130)
            self.assertAlmostEqual(day.Sleeper(d).patience, 130)
            self.assertEqual([s.update(i, 300) for i in (100, 140, 310)], [1, 0.25, 0])
            self.assertEqual(s.update(310, 300, watching=True), 1)
            self.assertEqual(s.update(600, 300, face=1), 1)
            self.assertEqual(s.update(30, 300, face=25), 0)
            self.assertEqual(s.update(1, 300, locked=True), 0)
            self.assertEqual(s.update(200, 300, smart=False), 1)
            self.assertEqual(s.update(9999, 0), 1)

    def test_colour_blind_sets_stay_apart(self):
        for k in ("redgreen", "blueyellow"):
            seen = sight.seen(sight.SETS[k]["load"], k)
            far = np.linalg.norm(seen[0] - seen[-1])
            usual = sight.seen(sight.SETS["all"]["load"], k)
            self.assertGreater(far, 0.7)
            self.assertGreater(far, np.linalg.norm(usual[0] - usual[-1]))
        pair = np.array([[0.9, 0.3, 0.1], [0.45, 0.6, 0.1]])
        gap = lambda c: np.linalg.norm(np.subtract(*sight.seen(c, "redgreen")))
        self.assertGreater(gap(sight.shift(pair, "redgreen")), gap(pair) * 1.3)

    def test_app_colours(self):
        px = np.zeros((1024, 4))
        px[:500] = [0, 0.2, 0.8, 1]
        px[500:900] = [0.8, 0.1, 0.1, 1]
        c = apps.look(px)
        self.assertGreater(c[0, 2], 0.9)
        self.assertGreater(c[3, 0], 0.9)
        self.assertEqual(apps.look(np.tile([0.5, 0.5, 0.5, 1], (1024, 1))).shape, (4, 3))
        a = apps.Apps({"apps": {"mine": [[255, 0, 0]] * 4}})
        self.assertEqual(a.colors("mine", "")[0, 0], 1)
        self.assertGreater(a.colors("spotify", "")[0, 1], 0.6)
        if sys.platform == "win32":
            self.assertGreater(apps.icon_pixels(r"C:\Windows\explorer.exe")[:, 3].max(), 0.5)


class Updates(unittest.TestCase):
    def release(self, tag="v99.0.0", **asset):
        return {
            "tag_name": tag,
            "assets": [
                {
                    "name": update.SETUP,
                    "size": 3,
                    "digest": "sha256:" + hashlib.sha256(b"new").hexdigest(),
                    "browser_download_url": f"https://github.com/{update.REPO}/releases/download/{tag}/{update.SETUP}",
                    **asset,
                }
            ],
        }

    def test_versions_and_untrusted_releases(self):
        self.assertGreater(update.number("v2.10.0"), update.number("2.9.9"))
        self.assertEqual(update.parse(self.release())["version"], "99.0.0")
        for bad in (
            {"digest": None},
            {"name": "x.exe"},
            {"browser_download_url": "https://example.com/" + update.SETUP},
        ):
            self.assertIsNone(update.parse(self.release(**bad)))

    def test_download_must_match_its_checksum(self):
        with tempfile.TemporaryDirectory() as d:
            u = update.Updater(mock.Mock(folder=Path(d)))
            with mock.patch(
                "urllib.request.urlopen",
                side_effect=lambda *a, **k: io.BytesIO(json.dumps(self.release()).encode()),
            ):
                u.check()
            self.assertEqual(u.state, "available")
            for body, ok in ((b"new", True), (b"bad", False)):
                with (
                    mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: io.BytesIO(body)),
                    mock.patch.object(update, "INSTALLED", True),
                    mock.patch.object(update.subprocess, "Popen") as run_it,
                ):
                    u.install()
                    self.assertEqual(run_it.called, ok)
                    self.assertEqual("damaged" in u.error, not ok)
            with mock.patch(
                "urllib.request.urlopen",
                side_effect=lambda *a, **k: io.BytesIO(json.dumps(self.release("v1.0")).encode()),
            ):
                u.check()
            self.assertEqual(u.state, "latest")


class NewSenses(unittest.TestCase):
    def test_orders(self):
        for text, want in (
            ("music mode", "mode:sound"),
            ("turn on music", "mode:sound"),
            ("Lights off.", "off"),
            ("full brightness", "full"),
            ("make it brighter", "up"),
            ("stop the timer", "focus:stop"),
            ("sunset on the beach", None),
        ):
            self.assertEqual(words.command(text), want, text)
        self.assertEqual(words.command(words.repair("Bright her.")), "up")
        for text in ("make it romantic", "make it scary"):
            self.assertIsNone(words.command(words.repair(text)))

    def test_red_edges_mean_danger_but_a_red_level_does_not(self):
        calm = np.full((36, 64, 3), 0.3)
        hurt = calm.copy()
        hurt[:6] = hurt[-6:] = hurt[:, :9] = hurt[:, -9:] = [0.9, 0.05, 0.05]
        red = np.zeros((36, 64, 3))
        red[..., 0] = 0.8
        for img, high in ((hurt, True), (red, False)):
            d = game.Danger()
            d.update(calm, 0)
            for i in range(20):
                d.update(img, i / 10)
            self.assertEqual(d.level > 0.5, high)

    def test_blast_needs_both_the_sound_and_the_hit(self):
        for impact, on_beat, high in ((0.8, 1.0, True), (0.8, 0.0, False), (0.0, 1.0, False)):
            self.assertEqual(game.Reactions().blast(impact, on_beat, 0.03) > 0.5, high)
        r = game.Reactions()
        r.blast(0, 1.0, 0.03)
        self.assertGreater(r.blast(0.7, 0, 0.3), 0.5)  # late answer

    def test_alerts(self):
        on = {"alert_heat": True, "alert_battery": True, "alert_notify": True}
        a = system.Alerts()

        def go(t, **r):
            a.until = 0
            a.check(r, t, on, r.pop("focused", False))
            return a.now_showing if a.until else None

        self.assertIsNone(go(0, cpu_temp=99))
        self.assertIsNone(go(5, cpu_temp=99))
        self.assertEqual(go(13, cpu_temp=99), "heat")
        self.assertIsNone(go(30, cpu_temp=99))
        self.assertIsNone(go(40, battery=21, plugged=False))
        self.assertEqual(go(41, battery=20, plugged=False), "battery")
        self.assertIsNone(go(42, battery=19, plugged=False))
        self.assertEqual(go(43, battery=9, plugged=False), "battery")
        self.assertIsNone(go(44, battery=4, plugged=True))
        self.assertIsNone(go(50, note=7))
        self.assertEqual(go(51, note=8), "notify")
        self.assertIsNone(go(52, note=8))
        c, s = a.overlay(a.began) or (np.zeros((4, 3)), np.zeros(4))
        self.assertEqual((c.shape, s.shape), ((4, 3), (4,)))

    def test_a_stuck_thermometer_is_ignored(self):
        m = system.Moving()
        self.assertEqual([m(28), m(28), m(None), m(61), m(28)], [None, None, None, 61, 28])

    def test_focus_cycle(self):
        f = focus.Focus()
        f.start(25, 5)
        t = f.began
        self.assertGreater(f.colors(t + 10)[3].sum(), 0.5)
        self.assertLess(f.colors(t + 1400)[3].sum(), 0.2)
        f.update(t + 1500.1)
        self.assertEqual((f.phase, f.rounds, f.length), ("rest", 1, 300))
        f.update(t + 1801)
        self.assertEqual(f.phase, "work")
        f.stop()
        f.update()
        self.assertIsNone(f.phase)

    def test_microphone_stays_shut_without_a_model(self):
        with tempfile.TemporaryDirectory() as d:
            v = speech.Voice(Path(d), str)
            self.assertFalse(v.start())
            self.assertEqual(v.state, "missing")
            self.assertIsNone(v.stream)


if __name__ == "__main__":
    unittest.main()
