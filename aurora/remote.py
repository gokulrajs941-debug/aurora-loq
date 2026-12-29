"""Phone remote: a small page for phones on the same Wi-Fi. Off until you turn it on.

It is a separate server with its own code, and it can only change lights. The
webcam, microphone, updates, plugins and everything else stay out of its reach.
"""

import ipaddress
import json
import secrets
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).parent / "web"
FILES = {
    "/": ("phone.html", "text/html"),
    "/phone.js": ("phone.js", "text/javascript"),
    "/phone.css": ("phone.css", "text/css"),
}
PORT = 8735


def address():
    """This laptop's address on the home network. Nothing is sent to find it."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def near(ip):
    """True for addresses on a home network or this laptop."""
    try:
        a = ipaddress.ip_address(ip)
        return a.is_private or a.is_loopback
    except ValueError:
        return False


class Remote(threading.Thread):
    """Runs the phone page while the setting is on."""

    def __init__(self, engine):
        super().__init__(daemon=True)
        self.engine, self.server, self.url, self.error = engine, None, "", ""
        self.ip, self.rows, self.fresh = "", [], False
        self.file = engine.folder / "remote.json"

    def code(self, fresh=False):
        """The same code is kept, so a bookmark on the phone goes on working."""
        try:
            if not fresh:
                return str(json.loads(self.file.read_text("utf-8"))["code"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        code = secrets.token_urlsafe(18)
        self.file.write_text(json.dumps({"code": code}), "utf-8")
        return code

    def state(self):
        s = self.engine.settings
        return {
            "on": s["on"],
            "mode": s["mode"],
            "brightness": s["brightness"],
            "colors": s["colors"],
            "shown": self.engine.shown,
            "profiles": list(s["profiles"]),
            "customs": list(s["customs"]),
            "custom": s["custom"],
            "focus": bool(self.engine.focus.phase),
        }

    def do(self, d):
        """The only things a phone can do."""
        e = self.engine
        kind = d.get("do")
        if kind == "set":
            allowed = {k: d[k] for k in ("on", "brightness", "colors") if k in d}
            if "mode" in d and d["mode"] not in ("webcam", "plugin"):
                allowed["mode"] = d["mode"]
            if d.get("custom") in e.settings["customs"]:
                allowed.update(custom=d["custom"], mode="custom")
            e.set(allowed)
        elif kind == "profile" and d.get("name") in e.settings["profiles"]:
            e.profile("apply", d["name"])
        elif kind == "look":
            change, _ = e.picture(str(d.get("text", ""))[:200])
            e.set(change)
        elif kind == "focus":
            e.focus_timer(bool(d.get("on")))
        else:
            raise ValueError("unknown action")

    def run(self):
        """Opens and closes the page as the setting changes, and follows the laptop to another network."""
        while self.engine.running:
            want = self.engine.settings["remote"]
            if self.server and (not want or self.fresh or self.ip != address()):
                self.stop()
            if want and not self.server:
                try:
                    self.open(address())
                except Exception as e:
                    self.error = f"Can't open the phone remote: {e}"
            time.sleep(1)

    def open(self, ip):
        """Start the phone page on this network address."""
        fresh, self.fresh = self.fresh, False
        code, remote = self.code(fresh), self
        self.ip = ip
        if not ip or not near(ip) or ip.startswith("127."):
            self.error = "This laptop isn't on a home network right now."
            return

        class Handler(BaseHTTPRequestHandler):
            timeout = 10

            def log_message(self, *a):
                pass

            def reply(self, status, body, kind="application/json"):
                body = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                for k, v in (
                    ("Content-Type", kind + "; charset=utf-8"),
                    ("Content-Length", str(len(body))),
                    ("Cache-Control", "no-store"),
                    ("Referrer-Policy", "no-referrer"),
                    ("X-Content-Type-Options", "nosniff"),
                    (
                        "Content-Security-Policy",
                        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'",
                    ),
                ):
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def fits(self):
                return (
                    near(self.client_address[0])
                    and self.headers.get("Host", "") == f"{ip}:{self.server.server_port}"
                )

            def do_GET(self):
                if not self.fits() or self.path not in FILES:
                    return self.reply(404, {"error": "not found"})
                name, kind = FILES[self.path]
                self.reply(200, (WEB / name).read_bytes(), kind)

            def do_POST(self):
                size = self.headers.get("Content-Length", "")
                if not self.fits() or not size.isdigit() or int(size) > 4096:
                    return self.reply(404, {"error": "not found"})
                body = self.rfile.read(int(size))
                if not secrets.compare_digest(self.headers.get("X-Key", "").encode(), code.encode()):
                    return self.reply(403, {"error": "This code no longer works. Scan the new one."})
                try:
                    d = json.loads(body or b"{}")
                    if d:
                        remote.do(d)
                    self.reply(200, remote.state())
                except (ValueError, KeyError, TypeError, AttributeError) as e:
                    self.reply(400, {"error": str(e)})

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = (
                sys.platform != "win32"
            )  # on Windows this would let two programs share the port

        for port in (PORT, PORT + 1, 0):
            try:
                self.server = Server((ip, port), Handler)
                break
            except OSError as e:
                self.error = f"Can't open the phone remote: {e}"
        if self.server:
            self.rows = self.picture(f"http://{ip}:{self.server.server_port}/#{code}")
            self.url, self.error = f"http://{ip}:{self.server.server_port}/#{code}", ""
            threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        self.server, self.url, self.rows, self.error = None, "", [], ""

    @staticmethod
    def picture(url):
        """The address as a QR code: rows of 0 and 1."""
        import segno

        return [
            "".join("1" if c else "0" for c in row) for row in segno.make(url, error="m", micro=False).matrix
        ]

    def info(self):
        return {"on": bool(self.server), "url": self.url, "rows": self.rows, "error": self.error}
