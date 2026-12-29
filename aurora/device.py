"""The keyboard itself.

LOQ and Legion keyboards with 4 colour zones take one 33-byte HID feature
report. The layout was documented by the open source projects L5P-Keyboard-RGB
and Lenovo Legion Toolkit:

  0      0xCC report id      5..16  four zones, R G B each
  1      0x16                18     wave right
  2      effect (1=static)   19     wave left
  3      speed 1..4          rest   zero
  4      brightness 1..2
"""

import threading
import time

VENDOR = 0x048D
USAGE_PAGE, USAGE = 0xFF89, 0x00CC
KNOWN = {
    0xC993: "LOQ 2024",
    0xC983: "LOQ 2023",
    0xC995: "Legion Pro 2024",
    0xC994: "Legion 2024",
    0xC985: "Legion Pro 2023",
    0xC984: "Legion 2023",
    0xC975: "Legion 2022",
    0xC973: "IdeaPad Gaming 2022",
    0xC965: "Legion 2021",
    0xC963: "IdeaPad Gaming 2021",
    0xC955: "Legion 2020",
}


def packet(zones, brightness=2):
    """Build the 33-byte message that sets all four zones."""
    if len(zones) != 4 or any(len(z) != 3 for z in zones):
        raise ValueError("need four RGB zones")
    if brightness not in (1, 2):
        raise ValueError("brightness is 1 or 2")
    p = bytearray(33)
    p[0], p[1], p[2], p[3], p[4] = 0xCC, 0x16, 0x01, 1, brightness
    p[5:17] = bytes(max(0, min(255, int(c))) for z in zones for c in z)
    return bytes(p)


def scan():
    """List Lenovo lighting interfaces. Reads only, sends nothing."""
    try:
        import hid
    except ImportError as e:
        return [], f"hidapi is not installed ({e})"
    try:
        return [d for d in hid.enumerate() if d["vendor_id"] == VENDOR], None
    except Exception as e:
        return [], str(e)


def pick(devices):
    """The interface that speaks the 4-zone protocol, or None."""
    fits = [
        d
        for d in devices
        if d["usage_page"] == USAGE_PAGE and d["usage"] == USAGE and d["product_id"] & 0xFF00 == 0xC900
    ]
    fits.sort(key=lambda d: d["product_id"] not in KNOWN)
    return fits[0] if fits else None


class Keyboard:
    """Talks to the keyboard, or only simulates it when there is none.

    A keyboard whose id is not in KNOWN gets nothing until `allow_unlisted`.
    """

    def __init__(self, simulate=False, allow_unlisted=False):
        self.simulate, self.allow_unlisted = simulate, allow_unlisted
        self.dev = None
        self.last, self.last_time, self.next_try = None, 0.0, 0.0
        self.status = {"state": "simulator", "name": "Simulator", "detail": "", "id": ""}
        self.lock = threading.Lock()

    def connect(self):
        """Open the first supported keyboard, or fall back to the simulator."""
        self.next_try = time.monotonic() + 5
        if self.simulate:
            return
        found, err = scan()
        d = pick(found)
        if not d:
            ids = sorted({f"{x['vendor_id']:04x}:{x['product_id']:04x}" for x in found})
            detail = err or (
                "Lenovo lighting devices seen: " + ", ".join(ids)
                if ids
                else "No Lenovo lighting device was found."
            )
            self.status = {"state": "simulator", "name": "Simulator", "detail": detail, "id": ""}
            return
        pid = f"{d['vendor_id']:04x}:{d['product_id']:04x}"
        if d["product_id"] not in KNOWN and not self.allow_unlisted:
            self.status = {
                "state": "unlisted",
                "name": "Unlisted keyboard",
                "id": pid,
                "detail": "It uses the 4-zone interface, but this model id is new.",
            }
            return
        try:
            import hid

            dev = hid.device()
            dev.open_path(d["path"])
            self.dev, self.last = dev, None
            self.status = {
                "state": "connected",
                "id": pid,
                "detail": "",
                "name": KNOWN.get(d["product_id"], "4-zone keyboard"),
            }
        except Exception as e:
            self.status = {"state": "error", "name": "Keyboard busy", "id": pid, "detail": str(e)}

    def write(self, zones):
        with self.lock:
            now = time.monotonic()
            if self.dev is None:
                if now >= self.next_try:
                    self.connect()
                if self.dev is None:
                    return False
            p = packet(zones)
            # Repeat an unchanged colour now and then: Fn+Space or sleep may have changed it.
            if p == self.last and now - self.last_time < 5:
                return True
            try:
                if self.dev.send_feature_report(p) < 0:
                    raise OSError("the keyboard refused the report")
                self.last, self.last_time = p, now
                return True
            except Exception as e:
                self.status = {**self.status, "state": "error", "name": "Reconnecting", "detail": str(e)}
                self._drop()
                return False

    def _drop(self):
        try:
            self.dev.close()
        except Exception:
            pass
        self.dev, self.next_try = None, time.monotonic() + 2

    def close(self):
        with self.lock:
            if self.dev:
                self._drop()
            self.next_try = float("inf")
