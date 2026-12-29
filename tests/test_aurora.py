import json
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
from aurora import audio, context, device, effects, engine, habits, hotkeys, keys, screen, server


class FakeHid:
    def __init__(self): self.sent, self.fail = [], False
    def send_feature_report(self, p):
        if self.fail: return -1
        self.sent.append(bytes(p)); return len(p)
    def close(self): pass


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
        fake = FakeHid(); fake.open_path = lambda p: None
        mod = mock.Mock(); mod.device.return_value = fake
        with mock.patch.object(device, "scan", return_value=([hid_row(0xC9AA)], None)), mock.patch.dict(sys.modules, hid=mod):
            k = device.Keyboard()
            self.assertFalse(k.write([[1, 1, 1]] * 4)); self.assertEqual(k.status["state"], "unlisted"); self.assertEqual(fake.sent, [])
            k.allow_unlisted, k.next_try = True, 0
            self.assertTrue(k.write([[1, 1, 1]] * 4)); self.assertEqual(len(fake.sent), 1)

    def test_repeats_are_skipped_and_failure_disconnects(self):
        k, k_dev = device.Keyboard(), FakeHid(); k.dev = k_dev
        k.write([[1, 1, 1]] * 4); k.write([[1, 1, 1]] * 4); k.write([[2, 1, 1]] * 4)
        self.assertEqual(len(k_dev.sent), 2)
        k_dev.fail = True
        self.assertFalse(k.write([[3, 1, 1]] * 4)); self.assertIsNone(k.dev)


class Lights(unittest.TestCase):
    def test_every_effect_stays_in_range_and_moves(self):
        z = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 1.]])
        for name, f in effects.EFFECTS.items():
            for d in (1, -1):
                a = np.array([f(t, z, d) for t in np.arange(0, 30, .1)])
                self.assertEqual(a.shape[1:], (4, 3), name)
                self.assertTrue((a >= -1e-9).all() and (a <= 1 + 1e-9).all(), name)
                if name != "static": self.assertGreater(a.std(0).max(), .05, name)

    def test_screen_finds_the_vivid_colour_not_the_average(self):
        img = np.full((60, 160, 3), .25)
        for i, c in enumerate([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, .8, 0]]):
            img[10:40, i * 40 + 5:i * 40 + 30] = c
        out, _ = screen.zones(img)
        np.testing.assert_allclose(out, [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, .8, 0]], atol=.02)
        self.assertTrue(np.isfinite(screen.zones(np.zeros((60, 160, 3)))[0]).all())


class Sound(unittest.TestCase):
    def test_bands_follow_frequency(self):
        for hz, band in ((80, 0), (300, 1), (1500, 2), (5000, 3)):
            l = audio.Listener()
            l.feed(np.sin(2 * np.pi * hz * np.arange(48000) / 48000).astype("f") * .3)
            l.analyse()
            self.assertEqual(int(l.bands.argmax()), band)
        l.last_audio = 0
        for _ in range(80): l.analyse()
        self.assertLess(l.bands.max(), .01)

    def test_model_runs_and_silence_is_quiet(self):
        m = audio.SoundModel()
        self.assertEqual(len(m.names), 521)
        p = m(np.zeros(audio.WINDOW, "f"))
        self.assertEqual(m.names[p.argmax()], "Silence"); self.assertEqual(m.mood(p, 0), "quiet")
        for group in (audio.SPEECH, audio.ACTION, audio.NATURE, *audio.MUSIC.values()):
            for n in group: self.assertIn(n, m.idx)

    def test_resampling_keeps_pitch(self):
        x = np.sin(2 * np.pi * 440 * np.arange(44100) / 44100)
        f = np.abs(np.fft.rfft(audio.to_16k(x, 44100)))
        self.assertAlmostEqual(f.argmax() * 16000 / audio.WINDOW, 440, delta=2)


class Habit(unittest.TestCase):
    def test_gradients(self):
        r = np.random.default_rng(1); n = habits.Net(1)
        x, y, w = r.normal(size=(5, context.SIZE)), r.random((5, 12)), r.random(5)
        _, g = n.loss_grad(x, y, w, decay=0)
        for i in range(6):
            for ix in [tuple(r.integers(0, s) for s in n.p[i].shape) for _ in range(5)]:
                keep = n.p[i][ix]
                n.p[i][ix] = keep + 1e-5; up = n.loss_grad(x, y, w, 0)[0]
                n.p[i][ix] = keep - 1e-5; dn = n.loss_grad(x, y, w, 0)[0]
                n.p[i][ix] = keep
                self.assertAlmostEqual((up - dn) / 2e-5, g[i][ix], places=7)

    def test_learns_and_survives_restart(self):
        c = lambda h, app: {"hour": h, "day": 2, "cpu": .2, "active": .3, "battery": False, "app": app}
        red, green = [[1, 0, 0]] * 4, [[0, 1, 0]] * 4
        with tempfile.TemporaryDirectory() as d:
            h = habits.Habits(d)
            for i in range(3): h.teach(c(21 + i * .3, "game"), red); h.teach(c(10 + i * .3, "code"), green)
            end = time.time() + 30
            while (h.busy or h.version < 7) and time.time() < end: time.sleep(.05)
            h = habits.Habits(d)
            self.assertEqual(len(h.examples), 6)
            # moments near, not equal to, the taught ones
            self.assertLess(np.abs(h.predict(c(22.2, "game")) - red).mean(), .15)
            self.assertLess(np.abs(h.predict(c(9.6, "code")) - green).mean(), .15)


class Typing(unittest.TestCase):
    def test_faster_than_normal_raises_energy(self):
        def run(rate):
            r, t, nxt = keys.Rhythm(), 0., 0.
            for i in range(1500):
                t += .02
                speed = 3.5 if i < 1000 else rate
                if t >= nxt: r.hit(i % 4, t); nxt = t + 1 / speed
                r.update(t, .02)
            c = r.colors(t); self.assertTrue((c >= 0).all() and (c <= 1).all())
            return r.energy
        self.assertLess(run(1.5), run(3.5)); self.assertLess(run(3.5), run(9))

    def test_zones(self):
        self.assertEqual([keys.ZONE[ord(c)] for c in "AFK"], [0, 1, 2]); self.assertEqual(keys.ZONE[0x65], 3)


class App(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.e = engine.Engine(self.tmp.name, simulate=True)

    def test_every_mode_steps(self):
        for m in engine.MODES:
            self.e.set({"mode": m})
            for _ in range(5): self.e.step(1 / 30)
            self.assertTrue(all(0 <= v <= 255 for z in self.e.shown for v in z), m)

    def test_controls(self):
        self.e.set({"mode": "static", "colors": [[200, 0, 0]] * 4, "smoothing": 0})
        self.e.step(.03); self.assertEqual(self.e.shown[0], [200, 0, 0])
        self.e.set({"brightness": .5}); self.e.step(.03); self.assertEqual(self.e.shown[0], [100, 0, 0])
        self.e.set({"on": False})
        for _ in range(100): self.e.step(.05)
        self.assertEqual(self.e.shown, [[0, 0, 0]] * 4)

    def test_boost_lifts_dim_colours_and_keeps_hue(self):
        c = np.array([[.2, .1, 0], [0, 0, 0], [1, 0, 0], [.02, .02, .02]])
        out = engine.lift(c, .7, .12)
        self.assertGreater(out[0, 0], .5); self.assertAlmostEqual(out[0, 1] / out[0, 0], .5)
        self.assertEqual(out[1].tolist(), [0, 0, 0]); self.assertEqual(out[2].tolist(), [1, 0, 0])
        np.testing.assert_allclose(engine.lift(c[:3], 0, 0), c[:3])

    def test_shortcuts(self):
        go, s = lambda a: hotkeys.act(self.e, a), self.e.s
        codes = [k[1] for k in hotkeys.KEYS]; self.assertEqual(len(codes), len(set(codes)))
        for _, _, action, _ in hotkeys.KEYS:
            if action != "teach": go(action)
        go("power"); self.assertEqual(s["on"], False); go("mode:sound"); self.assertEqual((s["on"], s["mode"]), (True, "sound"))
        go("effect"); self.assertEqual(s["mode"], "static"); go("effect"); self.assertEqual(s["mode"], "breathe")
        go("mode:sound"); go("random"); self.assertEqual(s["mode"], "static")
        for _ in range(15): go("down")
        self.assertEqual(s["brightness"], 0)
        for _ in range(15): go("up")
        self.assertEqual(s["brightness"], 1)
        with mock.patch.object(self.e, "teach"): go("teach")
        self.e.step(.03); self.assertEqual(self.e.shown, [[255] * 3] * 4)

    def test_autopilot_picks(self):
        s, l = self.e.sensor, self.e.ears
        s.update = lambda: None
        for app, mood, active, want in (("game", "calm", 0, "screen"), ("other", "energetic", 0, "sound"),
                                        ("code", "quiet", 1, "typing"), ("other", "quiet", 0, "habits")):
            s.app, l.mood, s.active, self.e._auto_since = app, mood, active, -99
            self.assertEqual(self.e.choose(), want)

    def test_profiles_and_bad_settings(self):
        self.e.set({"mode": "fire"}); self.e.profile("save", "Night"); self.e.set({"mode": "wave"})
        again = engine.Engine(self.tmp.name, simulate=True)
        again.profile("apply", "Night"); self.assertEqual(again.s["mode"], "fire")
        for bad in ({"mode": "x"}, {"speed": "nan"}, {"colors": [[1]]}, {"zzz": 1}):
            with self.assertRaises((ValueError, TypeError)): self.e.set(bad)
        (Path(self.tmp.name) / "settings.json").write_text("{broken")
        self.assertEqual(engine.Engine(self.tmp.name, simulate=True).s["mode"], "aurora")

    def test_second_start_finds_the_first(self):
        opened, note = [], Path(self.tmp.name) / "running.json"
        self.assertFalse(run.already_running(note, True))
        self.e.open_window = lambda: opened.append(1)
        srv, url = server.make(self.e); Thread(target=srv.serve_forever, daemon=True).start()
        note.write_text(json.dumps({"url": url}))
        self.assertTrue(run.already_running(note, False)); self.assertEqual(opened, [])
        self.assertTrue(run.already_running(note, True)); self.assertEqual(opened, [1])
        note.write_text(json.dumps({"url": url + "x"})); self.assertFalse(run.already_running(note, True))
        srv.shutdown(); srv.server_close()
        note.write_text(json.dumps({"url": url})); self.assertFalse(run.already_running(note, True))

    def test_server_needs_key_and_host(self):
        srv, url = server.make(self.e); Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        base, key = url.split("/#")
        def call(path, body, **h):
            try:
                with urllib.request.urlopen(urllib.request.Request(base + path, json.dumps(body).encode(), h), timeout=5) as r: return r.status
            except urllib.error.HTTPError as e: return e.code
        self.assertEqual(call("/api/set", {"mode": "fire"}, **{"X-Key": key}), 200)
        self.assertEqual(call("/api/set", {"mode": "wave"}), 403)
        self.assertEqual(call("/api/set", {"mode": "wave"}, **{"X-Key": key, "Host": "evil.example"}), 403)
        self.assertEqual(call("/api/set", {"mode": "nope"}, **{"X-Key": key}), 400)
        self.assertEqual(self.e.s["mode"], "fire")


if __name__ == "__main__":
    unittest.main()
