"""Sichere Ablage der API-Schlüssel.

* macOS: Schlüsselbund (Programm ``/usr/bin/security``). Der Schlüssel wird
  über die Standardeingabe übergeben und taucht nicht in der Prozessliste auf.
  Einträge heißen „LibreOffice KI-Sidebar“, Account = Provider-ID, und sind in
  der App „Schlüsselbundverwaltung“ sichtbar.
* Linux: Secret Service über ``secret-tool`` (GNOME-Schlüsselbund, KWallet).
* Sonst: Datei ``keys.json`` im Profilordner mit Rechten 0600 (Notlösung,
  in den Einstellungen deutlich gekennzeichnet).
"""

import json
import os
import shutil
import subprocess
import sys

SERVICE = "LibreOffice KI-Sidebar"
_SAFE = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.:+/=~@")


class KeyStoreError(Exception):
    pass


def validate_key(key):
    key = (key or "").strip()
    if not key:
        raise KeyStoreError("Der Schlüssel ist leer.")
    bad = sorted({c for c in key if c not in _SAFE})
    if bad:
        raise KeyStoreError("Der Schlüssel enthält unerwartete Zeichen: %s" % " ".join(repr(c) for c in bad))
    return key


class MacKeychain:
    name = "macOS-Schlüsselbund"
    secure = True
    tool = "/usr/bin/security"

    @classmethod
    def available(cls):
        return sys.platform == "darwin" and os.path.exists(cls.tool)

    def get(self, account):
        res = subprocess.run([self.tool, "find-generic-password", "-s", SERVICE, "-a", account, "-w"],
                             capture_output=True, text=True, timeout=20)
        if res.returncode != 0:
            return ""
        return res.stdout.strip()

    def set(self, account, key):
        key = validate_key(key)
        # Interaktiver Modus: Befehl kommt über stdin, nicht über argv.
        cmd = 'add-generic-password -U -s "%s" -a "%s" -l "%s (%s)" -w "%s"\n' % (
            SERVICE, account, SERVICE, account, key)
        res = subprocess.run([self.tool, "-i"], input=cmd, capture_output=True, text=True, timeout=20)
        if res.returncode != 0 or "error" in (res.stderr or "").lower():
            raise KeyStoreError("Schlüsselbund: %s" % (res.stderr.strip() or res.returncode))
        if self.get(account) != key:
            raise KeyStoreError("Der Schlüssel konnte nicht im Schlüsselbund gespeichert werden.")

    def delete(self, account):
        subprocess.run([self.tool, "delete-generic-password", "-s", SERVICE, "-a", account],
                       capture_output=True, text=True, timeout=20)


class SecretTool:
    name = "Secret Service (secret-tool)"
    secure = True

    @classmethod
    def available(cls):
        return sys.platform.startswith("linux") and shutil.which("secret-tool") is not None \
            and bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS"))

    def get(self, account):
        res = subprocess.run(["secret-tool", "lookup", "service", SERVICE, "account", account],
                             capture_output=True, text=True, timeout=20)
        return res.stdout.strip() if res.returncode == 0 else ""

    def set(self, account, key):
        key = validate_key(key)
        res = subprocess.run(["secret-tool", "store", "--label=%s (%s)" % (SERVICE, account),
                              "service", SERVICE, "account", account],
                             input=key, capture_output=True, text=True, timeout=20)
        if res.returncode != 0:
            raise KeyStoreError("secret-tool: %s" % res.stderr.strip())

    def delete(self, account):
        subprocess.run(["secret-tool", "clear", "service", SERVICE, "account", account],
                       capture_output=True, text=True, timeout=20)


class FileStore:
    name = "Datei im Profilordner (unverschlüsselt)"
    secure = False

    def __init__(self, directory):
        self.path = os.path.join(directory, "keys.json")

    @classmethod
    def available(cls):
        return True

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd = os.open(self.path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(self.path + ".tmp", self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def get(self, account):
        return self._load().get(account, "")

    def set(self, account, key):
        key = validate_key(key)
        data = self._load()
        data[account] = key
        self._save(data)

    def delete(self, account):
        data = self._load()
        if data.pop(account, None) is not None:
            self._save(data)


class KeyStore:
    """Wählt automatisch die beste verfügbare Ablage."""

    def __init__(self, directory, backend=None):
        if backend is not None:
            self.backend = backend
        elif MacKeychain.available():
            self.backend = MacKeychain()
        elif SecretTool.available():
            self.backend = SecretTool()
        else:
            self.backend = FileStore(directory)
        self._cache = {}

    @property
    def name(self):
        return self.backend.name

    @property
    def secure(self):
        return self.backend.secure

    def get(self, provider_id):
        if provider_id not in self._cache:
            try:
                self._cache[provider_id] = self.backend.get(provider_id) or ""
            except (OSError, subprocess.SubprocessError):
                self._cache[provider_id] = ""
        return self._cache[provider_id]

    def has(self, provider_id):
        return bool(self.get(provider_id))

    def set(self, provider_id, key):
        try:
            self.backend.set(provider_id, key)
        except (OSError, subprocess.SubprocessError) as exc:
            raise KeyStoreError(str(exc)) from None
        self._cache[provider_id] = key.strip()

    def delete(self, provider_id):
        try:
            self.backend.delete(provider_id)
        except (OSError, subprocess.SubprocessError):
            pass
        self._cache.pop(provider_id, None)
