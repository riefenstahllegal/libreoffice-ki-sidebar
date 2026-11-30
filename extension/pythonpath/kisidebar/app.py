"""Gemeinsamer Zustand der Erweiterung (Konfiguration, Schlüsselablage)."""

import os
import threading

import uno

from . import config as _config
from . import httpclient, keystore, log

_state = None
_lock = threading.Lock()


class State:
    def __init__(self, ctx):
        self.ctx = ctx
        self.directory = _profile_dir(ctx)
        log.setup(self.directory)
        httpclient.set_cache_dir(self.directory)
        self.config = _config.Config(self.directory)
        self.keys = keystore.KeyStore(self.directory)
        self.listeners = []  # Panels, die bei Änderungen neu laden

    def notify_changed(self):
        for cb in list(self.listeners):
            try:
                cb()
            except Exception:  # pragma: no cover - Panel evtl. schon zerstört
                log.get().exception("Listener-Fehler")


def _profile_dir(ctx):
    try:
        subst = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.util.PathSubstitution", ctx)
        url = subst.substituteVariables("$(user)", True)
        path = uno.fileUrlToSystemPath(url)
    except Exception:
        path = os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(path, "ki-sidebar")


def get(ctx):
    global _state
    with _lock:
        if _state is None:
            _state = State(ctx)
        return _state
