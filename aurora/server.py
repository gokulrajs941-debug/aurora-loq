"""Local web server for the control window. Only this laptop can reach it.

Every call needs a random key made at start, and the Host header is checked, so
a website open in the browser can't drive the keyboard.
"""

import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

WEB = Path(__file__).parent / "web"
FILES = {
    "/": ("index.html", "text/html"),
    "/app.css": ("app.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/pages.js": ("pages.js", "text/javascript"),
}


def make(engine, port=0):
    """Create the web server and the secret address of the control window."""
    key = secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def reply(self, code, body, kind="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def allowed(self, given):
            host = self.headers.get("Host", "")
            return host == f"127.0.0.1:{self.server.server_port}" and secrets.compare_digest(
                (given or "").encode(), key.encode()
            )

        def do_GET(self):
            u = urlparse(self.path)
            given = parse_qs(u.query).get("k", [""])[0]
            if u.path == "/api/stream":
                return self.stream() if self.allowed(given) else self.reply(403, {"error": "no key"})
            if u.path in FILES:
                name, kind = FILES[u.path]
                return self.reply(200, (WEB / name).read_bytes(), kind)
            self.reply(404, {"error": "not found"})

        def stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            n = 0
            engine.viewers += 1
            try:
                while engine.running:
                    d = {
                        "z": engine.shown,
                        "b": [round(float(x), 2) for x in engine.ears.bands],
                        "p": round(
                            engine.ears.tempo.pulse(time.monotonic(), engine.settings["beat_lead"]), 2
                        ),
                    }
                    if n % 8 == 0:
                        d["info"] = engine.info()
                    self.wfile.write(b"data: " + json.dumps(d).encode() + b"\n\n")
                    self.wfile.flush()
                    n += 1
                    time.sleep(0.05)
                self.wfile.write(b'data: {"bye": true}\n\n')
                self.wfile.flush()
            except OSError:
                pass
            finally:
                engine.viewers -= 1

        def do_POST(self):
            size = self.headers.get("Content-Length", "0")
            if not size.isdigit() or int(size) > 65536:
                self.close_connection = True
                return self.reply(413, {"error": "too large"})
            body = self.rfile.read(int(size))
            if not self.allowed(self.headers.get("X-Key")):
                return self.reply(403, {"error": "no key"})
            try:
                d = json.loads(body or b"{}")
                path = self.path
                if path == "/api/set":
                    engine.set(d)
                elif path == "/api/profile":
                    engine.profile(d.get("action"), d.get("name", ""))
                elif path == "/api/teach":
                    engine.teach()
                elif path == "/api/ask":
                    said = engine.obey(d["text"], spoken=False)
                    return self.reply(200, {**engine.info(), "said": said})
                elif path == "/api/voice":
                    {"install": engine.voice.install, "start": engine.voice.start, "stop": engine.voice.stop}[
                        d["do"]
                    ]()
                elif path == "/api/camera":
                    engine.camera.on = bool(d["on"])
                elif path == "/api/custom":
                    return self.reply(200, {**engine.info(), "result": engine.custom(d)})
                elif path == "/api/stats":
                    if d.get("reset"):
                        engine.stats.reset()
                    return self.reply(200, engine.stats.info(engine.habits))
                elif path == "/api/photo":
                    said = engine.photo(d["pixels"])
                    return self.reply(200, {**engine.info(), "said": said})
                elif path == "/api/play":
                    if "zone" in d:
                        engine.arcade_press(d["zone"])
                    elif d.get("game"):
                        engine.arcade.start(d["game"])
                    else:
                        engine.arcade.stop()
                elif path == "/api/count":
                    engine.count(d.get("seconds", 0), d.get("label", ""))
                elif path == "/api/calendar":
                    engine.calendar.set(d.get("url", ""))
                elif path == "/api/remote":
                    engine.remote.fresh = True  # a new code; old phones stop working
                elif path == "/api/plugin":
                    return self.reply(200, {"result": engine.plugin(d), **engine.info()})
                elif path == "/api/coach":
                    engine.coach.forget()
                elif path == "/api/town":
                    engine.town(d.get("name", ""))
                elif path == "/api/app":
                    engine.app_look(d.get("action"), str(d.get("name", "")))
                elif path == "/api/update":
                    if d["do"] == "check":
                        engine.updater.check()
                    else:
                        threading.Thread(target=engine.updater.install, args=(True,), daemon=True).start()
                elif path == "/api/focus":
                    engine.focus_timer(bool(d["on"]))
                elif path == "/api/game":
                    engine.game_look(d.get("action"), str(d.get("name", "")))
                elif path == "/api/undo":
                    engine.habits.undo()
                elif path == "/api/window":
                    engine.open_window()
                elif path == "/api/quit":
                    self.reply(200, {"ok": True})
                    engine.running = False
                    return
                else:
                    return self.reply(404, {"error": "not found"})
                self.reply(200, engine.info())
            except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
                self.reply(400, {"error": str(e)})

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = False

    srv = Server(("127.0.0.1", port), Handler)
    return srv, f"http://127.0.0.1:{srv.server_port}/#{key}"
