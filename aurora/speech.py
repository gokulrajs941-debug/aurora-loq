"""Voice control. The microphone is open only while you hold the shortcut or the button.

Moonshine Tiny, a small speech recognition network, turns the recording into
words on this laptop. Its files (108 MB to download, 124 MB on disk) come from
the sherpa-onnx project the first time you turn voice on. Recordings stay in
memory and are thrown away once read.
"""

import hashlib
import shutil
import tarfile
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np

from .audio import to_rate

URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-moonshine-tiny-en-int8.tar.bz2"
SHA256 = "d5fe6ec4334fef36255b2a4010412cad4c007e33103fec62fb5d17cad88086f2"
FILES = [
    "preprocess.onnx",
    "encode.int8.onnx",
    "uncached_decode.int8.onnx",
    "cached_decode.int8.onnx",
    "tokens.txt",
    "LICENSE",
]
LONGEST = 8  # seconds of speech


class Recogniser:
    """Moonshine tiny, a small English speech model."""

    def __init__(self, folder):
        import onnxruntime as ort

        o = ort.SessionOptions()
        o.intra_op_num_threads = 4
        self.prep, self.enc, self.first, self.next = (
            ort.InferenceSession(str(Path(folder) / f), o, providers=["CPUExecutionProvider"])
            for f in FILES[:4]
        )
        self.words = {}
        for line in (Path(folder) / "tokens.txt").read_text("utf-8").splitlines():
            word, _, i = line.rpartition("\t")
            self.words[int(i)] = word

    @staticmethod
    def run(net, *args):
        return net.run(None, {i.name: a for i, a in zip(net.get_inputs(), args)})

    def __call__(self, wave16k):
        x = self.run(self.prep, wave16k.astype(np.float32)[None])[0]
        x = self.run(self.enc, x, np.array([x.shape[1]], np.int32))[0]
        out, state, token = [], None, 1
        for n in range(1, int(len(wave16k) / 16000 * 6) + 3):
            t, size = np.array([[token]], np.int32), np.array([n], np.int32)
            logits, *state = (
                self.run(self.first, t, x, size) if state is None else self.run(self.next, t, x, size, *state)
            )
            token = int(logits[0, -1].argmax())
            if token == 2:
                break
            out.append(token)
        return self.text(out)

    def text(self, ids):
        """Join word pieces into a sentence."""
        raw = b""
        for w in (self.words.get(i, "") for i in ids):
            if w.startswith("<0x") and w.endswith(">"):
                raw += bytes([int(w[3:-1], 16)])
            elif not (w.startswith("<") and w.endswith(">")):
                raw += w.replace("\u2581", " ").encode()
        return raw.decode("utf-8", "ignore").strip()


class Voice:
    """Installs the speech model, records while you hold the key, and passes on the text."""

    def __init__(self, folder, on_text):
        self.folder, self.on_text = Path(folder) / "speech", on_text
        self.state = "ready" if self.installed() else "missing"
        self.progress, self.heard, self.answer, self.error = 0.0, "", "", ""
        self.model, self.level, self.by_key = None, 0.0, False
        self.pa = self.stream = None
        self.parts, self.lock, self.started = [], threading.Lock(), 0.0

    def installed(self):
        return (self.folder / "complete").exists()

    # setting up -----------------------------------------------------------
    def install(self):
        with self.lock:
            if self.state != "missing":
                return
            self.state, self.error, self.progress = "downloading", "", 0.0
        threading.Thread(target=self._install, daemon=True).start()

    def _install(self):
        archive = self.folder / "download.part"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(self.folder).free < 1e9:
                raise OSError("there is less than 1 GB free on this drive")
            digest, done = hashlib.sha256(), 0
            with urllib.request.urlopen(URL, timeout=30) as r, open(archive, "wb") as f:
                size = int(r.headers.get("Content-Length") or 108e6)
                while chunk := r.read(1 << 18):
                    f.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    self.progress = min(0.95, done / size * 0.95)
            if digest.hexdigest() != SHA256:
                raise OSError("the download was damaged, please try again")
            with tarfile.open(archive, "r:bz2") as t:
                for m in t:  # copy the known files only, by plain name
                    name = m.name.rsplit("/", 1)[-1]
                    if m.isfile() and name in FILES and m.name.count("/") == 1:
                        with open(self.folder / name, "wb") as f:
                            shutil.copyfileobj(t.extractfile(m), f)
            (self.folder / "complete").write_text("ok")
            self.state, self.progress = "ready", 1.0
        except Exception as e:
            self.state, self.error = "missing", f"Voice setup failed: {e}"
        finally:
            archive.unlink(missing_ok=True)

    # listening ------------------------------------------------------------
    def start(self):
        with self.lock:
            if self.state != "ready":
                if self.state == "missing":
                    self.error = "Set up voice in the controls first."
                return False
            try:
                import pyaudiowpatch as pa

                self.pa = pa.PyAudio()
                d = self.pa.get_default_input_device_info()
                self.rate, self.parts = int(d["defaultSampleRate"]), []

                def cb(data, n, info, status):
                    x = np.frombuffer(data, np.float32)
                    self.level = float(np.sqrt((x**2).mean()))
                    if sum(map(len, self.parts)) < self.rate * LONGEST:
                        self.parts.append(x)
                    return None, pa.paContinue

                self.stream = self.pa.open(
                    format=pa.paFloat32,
                    channels=1,
                    rate=self.rate,
                    input=True,
                    input_device_index=d["index"],
                    frames_per_buffer=1024,
                    stream_callback=cb,
                )
                self.state, self.error, self.started = "listening", "", time.monotonic()
                threading.Thread(target=self._limit, args=(self.started,), daemon=True).start()
                return True
            except Exception as e:
                self.error = f"Can't use the microphone: {e}"
                self._close()
                return False

    def _limit(self, mine):
        """Never leave the microphone open, even if the release was missed."""
        time.sleep(LONGEST + 1)
        if self.state == "listening" and self.started == mine:
            self.stop()

    def _close(self):
        """Close the microphone."""
        for f in (lambda: self.stream.close(), lambda: self.pa.terminate()):
            try:
                f()
            except Exception:
                pass
        self.stream = self.pa = None
        self.level = 0.0

    def stop(self):
        with self.lock:
            if self.state != "listening":
                return
            self._close()
            x = np.concatenate(self.parts) if self.parts else np.zeros(0, np.float32)
            self.parts, self.state = [], "thinking"
        threading.Thread(target=self._understand, args=(x,), daemon=True).start()

    def _understand(self, x):
        try:
            if len(x) < self.rate * 0.3 or np.abs(x).max() < 0.004:
                self.heard, self.answer = "", "I didn't hear anything. Hold the keys while you speak."
                return
            if self.model is None:
                self.model = Recogniser(self.folder)
            x = to_rate(x, self.rate)
            x = np.concatenate([x / max(np.abs(x).max(), 0.05) * 0.7, np.zeros(4000)])
            self.heard = self.model(x)
            self.answer = self.on_text(self.heard) if self.heard else "I didn't catch that."
        except Exception as e:
            self.error = f"Voice: {e}"
        finally:
            self.state = "ready"

    def info(self):
        return {
            "state": self.state,
            "progress": round(self.progress, 2),
            "heard": self.heard,
            "answer": self.answer,
            "error": self.error,
            "level": round(min(1, self.level * 8), 2),
        }
