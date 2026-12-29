"""Effects from small Python files that you or friends write.

A plugin is a program and can do anything a program can, so none runs until you
turn it on. The permission belongs to the exact file: change one letter and it is
off again until you allow it.
"""

import hashlib
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np

EXAMPLES = Path(__file__).resolve().parent.parent / "plugins"


class Plugins:
    """Finds plugin files and runs only the ones you allowed."""

    def __init__(self, folder, allowed):
        """allowed: a function that returns {file name: checksum} for the files you turned on."""
        self.folder, self.allowed = Path(folder) / "plugins", allowed
        self.loaded, self.errors, self.slow, self.seen, self.looked = {}, {}, {}, [], 0.0
        try:
            if not self.folder.exists():
                self.folder.mkdir(parents=True)
                for f in EXAMPLES.glob("*.py"):
                    shutil.copy(f, self.folder)
        except OSError:
            pass

    @staticmethod
    def checksum(file):
        return hashlib.sha256(file.read_bytes()).hexdigest()

    def files(self):
        """Every plugin file and whether it may run. Only reads the files."""
        if time.monotonic() - self.looked > 2:
            self.looked, ok = time.monotonic(), self.allowed()
            try:
                self.seen = [
                    {
                        "file": f.name,
                        "on": ok.get(f.name) == self.checksum(f),
                        "changed": f.name in ok and ok[f.name] != self.checksum(f),
                        "error": self.errors.get(f.name, ""),
                    }
                    for f in sorted(self.folder.glob("*.py"))[:50]
                ]
            except OSError:
                self.seen = []
        return self.seen

    def path(self, name):
        if Path(name).name != name or not name.endswith(".py"):
            raise ValueError("unknown plugin")
        return self.folder / name

    def run(self, name, t, zones, info):
        """The plugin's colours, or None if it is off, broken or too slow."""
        code = self.allowed().get(name)
        if not code or name in self.errors:
            return None
        try:
            if name not in self.loaded or self.loaded[name][0] != code:
                source = self.path(name).read_bytes()
                if hashlib.sha256(source).hexdigest() != code:  # the file changed after you allowed it
                    return None
                space = {"__name__": "aurora_plugin_" + name[:-3], "__file__": str(self.path(name))}
                exec(compile(source, name, "exec"), space)
                if not callable(space.get("colors")):
                    raise ValueError("it has no colors(t, zones, info) function")
                self.loaded[name] = (code, space["colors"])
            start = time.perf_counter()
            out = np.array(self.loaded[name][1](t, [list(map(float, z)) for z in zones], info), float)
            took = time.perf_counter() - start
            self.slow[name] = self.slow.get(name, 0) * 0.95 + (took > 0.02)
            if self.slow[name] > 8:
                raise ValueError("it is too slow for 30 pictures a second")
            if out.shape != (4, 3) or not np.isfinite(out).all():
                raise ValueError("it must return four colours of three numbers")
            return np.clip(out, 0, 1)
        except BaseException as e:  # SystemExit too: a plugin must not stop the lights
            self.errors[name], self.looked = f"{type(e).__name__}: {e}"[:200], 0.0
            return None

    def forget(self, name):
        self.looked = 0.0
        for d in (self.loaded, self.errors, self.slow):
            d.pop(name, None)

    def open_folder(self):
        if sys.platform == "win32":
            os.startfile(self.folder)
