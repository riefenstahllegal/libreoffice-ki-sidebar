#!/usr/bin/env python3
"""Baut die Erweiterung ``dist/KI-Sidebar-<version>.oxt``.

Aufruf:  python3 build.py
Benötigt nur Python 3 (keine weiteren Pakete).
"""

import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "extension")
DIST = os.path.join(ROOT, "dist")


def version():
    with open(os.path.join(SRC, "pythonpath", "kisidebar", "__init__.py"), encoding="utf-8") as fh:
        return re.search(r'VERSION = "([^"]+)"', fh.read()).group(1)


def build():
    ver = version()
    os.makedirs(DIST, exist_ok=True)
    target = os.path.join(DIST, "KI-Sidebar-%s.oxt" % ver)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for folder, dirs, files in os.walk(SRC):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for name in sorted(files):
                if name.endswith((".pyc", ".pyo")) or name == ".DS_Store":
                    continue
                path = os.path.join(folder, name)
                arc = os.path.relpath(path, SRC).replace(os.sep, "/")
                if arc == "description.xml":
                    with open(path, encoding="utf-8") as fh:
                        zf.writestr(arc, fh.read().replace("@VERSION@", ver))
                else:
                    zf.write(path, arc)
    print(target)
    return target


if __name__ == "__main__":
    sys.exit(0 if build() else 1)
