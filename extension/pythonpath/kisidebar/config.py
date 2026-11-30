"""Einstellungen der KI-Sidebar (Provider, Modelle, Vorlagen).

Die Einstellungen liegen als JSON-Datei im LibreOffice-Benutzerprofil
(``<Benutzerprofil>/ki-sidebar/config.json``). API-Schlüssel stehen
**nicht** in dieser Datei, sondern im Schlüsselbund (siehe ``keystore``).
"""

import copy
import json
import os
import threading

from . import templates as _templates

CONFIG_VERSION = 1

# Typen: "openai" = OpenAI-kompatible Chat-Completions-API,
#        "anthropic" = native Anthropic Messages API.
DEFAULT_PROVIDERS = [
    {
        "id": "langdock",
        "name": "Langdock",
        "type": "openai",
        "base_url": "https://api.langdock.com/openai/eu/v1",
        "needs_key": True,
        "models": ["gpt-4.1", "gpt-4.1-mini", "gpt-4o"],
        "model": "gpt-4.1",
        "hint": "EU-Region. Für die US-Region ‚/eu/‘ durch ‚/us/‘ ersetzen. "
                "Modellnamen ggf. über ‚Modelle abrufen‘ aktualisieren.",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "type": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "needs_key": True,
        "models": ["openrouter/auto"],
        "model": "openrouter/auto",
        "hint": "‚openrouter/auto‘ wählt automatisch ein Modell. Die vollständige "
                "Liste liefert ‚Modelle abrufen‘ (auch ohne Schlüssel).",
    },
    {
        "id": "anthropic",
        "name": "Anthropic (Claude)",
        "type": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "needs_key": True,
        "models": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
        "model": "claude-opus-5-5",
        "hint": "Benötigt einen API-Schlüssel aus console.anthropic.com. "
                "Ein Claude-Pro-Abo enthält keinen API-Zugang.",
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "type": "openai",
        "base_url": "https://api.openai.com/v1",
        "needs_key": True,
        "models": ["gpt-4.1", "gpt-4.1-mini"],
        "model": "gpt-4.1",
        "hint": "Modellnamen ggf. über ‚Modelle abrufen‘ aktualisieren.",
    },
    {
        "id": "gemini",
        "name": "Google Gemini",
        "type": "openai",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "needs_key": True,
        "models": ["gemini-2.5-pro", "gemini-2.5-flash"],
        "model": "gemini-2.5-flash",
        "hint": "Nutzt die OpenAI-kompatible Schnittstelle von Gemini "
                "(Schlüssel aus Google AI Studio).",
    },
    {
        "id": "mistral",
        "name": "Mistral",
        "type": "openai",
        "base_url": "https://api.mistral.ai/v1",
        "needs_key": True,
        "models": ["mistral-large-latest", "mistral-medium-latest", "mistral-small-latest"],
        "model": "mistral-large-latest",
        "hint": "Schlüssel aus console.mistral.ai.",
    },
    {
        "id": "ollama",
        "name": "Ollama (lokal)",
        "type": "openai",
        "base_url": "http://localhost:11434/v1",
        "needs_key": False,
        "models": [],
        "model": "",
        "hint": "Läuft lokal ohne Schlüssel. Installierte Modelle über "
                "‚Modelle abrufen‘ laden.",
    },
    {
        "id": "lmstudio",
        "name": "LM Studio (lokal)",
        "type": "openai",
        "base_url": "http://localhost:1234/v1",
        "needs_key": False,
        "models": [],
        "model": "",
        "hint": "In LM Studio den lokalen Server starten, dann ‚Modelle abrufen‘.",
    },
]

DEFAULT_SYSTEM_PROMPT = (
    "Du bist ein sorgfältiger Assistent für juristische und geschäftliche Texte "
    "in einer Anwaltskanzlei. Antworte in der Sprache des Dokuments, sofern "
    "nichts anderes verlangt ist. Erfinde keine Fundstellen, Urteile oder "
    "Normen; kennzeichne Unsicherheiten ausdrücklich. Wenn du einen Text "
    "überarbeiten sollst, gib nur den überarbeiteten Text ohne Vorrede aus."
)

# Kontext-Modi für die Sidebar
CONTEXT_MODES = [
    ("auto", "Auswahl, sonst ganzes Dokument"),
    ("selection", "Nur Auswahl"),
    ("document", "Ganzes Dokument"),
    ("none", "Ohne Dokumentinhalt"),
]

# Wie eine Antwort ins Dokument übernommen wird
OUTPUT_MODES = [
    ("replace", "Auswahl ersetzen"),
    ("insert", "Nach der Auswahl einfügen"),
    ("comment", "Als Kommentar"),
    ("track", "Als nachverfolgte Änderung"),
]

EDITABLE_PROVIDER_FIELDS = ("name", "type", "base_url", "models", "model", "temperature")


def provider_overrides(provider):
    """Ermittelt, worin ``provider`` vom Standard abweicht."""
    base = next((p for p in DEFAULT_PROVIDERS if p["id"] == provider["id"]), None)
    if base is None:
        return {}
    return {k: copy.deepcopy(provider[k]) for k in EDITABLE_PROVIDER_FIELDS
            if k in provider and provider.get(k) != base.get(k)}


DEFAULTS = {
    "version": CONFIG_VERSION,
    "active_provider": "langdock",
    "system_prompt": DEFAULT_SYSTEM_PROMPT,
    "context_mode": "auto",
    "output_mode": "insert",
    "max_context_chars": 200000,
    "max_output_tokens": 16000,
    "history_turns": 10,
    "comment_author": "KI-Assistent",
    "anthropic_fallbacks": True,
    "providers": {},      # Überschreibungen je Provider-ID
    "custom_providers": [],  # zusätzliche, vom Nutzer angelegte Provider
    "templates": None,    # None = Standardvorlagen
}


class Config:
    """Lädt und speichert die Einstellungen. Thread-sicher."""

    def __init__(self, directory):
        self.directory = directory
        self.path = os.path.join(directory, "config.json")
        self._lock = threading.RLock()
        self.data = copy.deepcopy(DEFAULTS)
        self.load()

    # -- Laden / Speichern -------------------------------------------------
    def load(self):
        with self._lock:
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    stored = json.load(fh)
                if isinstance(stored, dict):
                    for key, value in stored.items():
                        self.data[key] = value
            except FileNotFoundError:
                pass
            except (OSError, ValueError):
                # Kaputte Datei nicht überschreiben, sondern sichern.
                try:
                    os.replace(self.path, self.path + ".defekt")
                except OSError:
                    pass
            if not isinstance(self.data.get("providers"), dict):
                self.data["providers"] = {}
            if not isinstance(self.data.get("custom_providers"), list):
                self.data["custom_providers"] = []

    def save(self):
        with self._lock:
            os.makedirs(self.directory, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)

    # -- Allgemein -------------------------------------------------------
    def get(self, key):
        with self._lock:
            return copy.deepcopy(self.data.get(key, DEFAULTS.get(key)))

    def set(self, key, value):
        with self._lock:
            self.data[key] = copy.deepcopy(value)

    # -- Provider ----------------------------------------------------------
    def providers(self):
        """Alle Provider (Standard + eigene) mit Nutzer-Überschreibungen."""
        with self._lock:
            result = []
            overrides = self.data.get("providers", {})
            for base in DEFAULT_PROVIDERS + list(self.data.get("custom_providers", [])):
                prov = copy.deepcopy(base)
                prov.update(copy.deepcopy(overrides.get(prov["id"], {})))
                result.append(prov)
            return result

    def provider(self, provider_id):
        for prov in self.providers():
            if prov["id"] == provider_id:
                return prov
        return None

    def active_provider(self):
        prov = self.provider(self.get("active_provider"))
        if prov is None:
            prov = self.providers()[0]
        return prov

    def update_provider(self, provider_id, **fields):
        """Speichert Änderungen an einem Provider (nur die Abweichungen)."""
        with self._lock:
            for custom in self.data.get("custom_providers", []):
                if custom.get("id") == provider_id:
                    custom.update(fields)
                    return
            overrides = self.data.setdefault("providers", {})
            entry = overrides.setdefault(provider_id, {})
            entry.update(copy.deepcopy(fields))

    def set_provider_overrides(self, provider_id, overrides):
        """Ersetzt die gespeicherten Abweichungen eines Standard-Providers."""
        with self._lock:
            store = self.data.setdefault("providers", {})
            if overrides:
                store[provider_id] = copy.deepcopy(overrides)
            else:
                store.pop(provider_id, None)

    def set_custom_providers(self, items):
        with self._lock:
            self.data["custom_providers"] = copy.deepcopy(items)

    def reset_provider(self, provider_id):
        with self._lock:
            self.data.get("providers", {}).pop(provider_id, None)

    def add_custom_provider(self, name, base_url, ptype="openai", needs_key=True):
        with self._lock:
            ids = {p["id"] for p in self.providers()}
            base = "eigener"
            n = 1
            while "%s%d" % (base, n) in ids:
                n += 1
            prov = {
                "id": "%s%d" % (base, n),
                "name": name,
                "type": ptype,
                "base_url": base_url,
                "needs_key": needs_key,
                "models": [],
                "model": "",
                "hint": "Eigener Provider.",
                "custom": True,
            }
            self.data.setdefault("custom_providers", []).append(prov)
            return prov["id"]

    def remove_custom_provider(self, provider_id):
        with self._lock:
            self.data["custom_providers"] = [
                p for p in self.data.get("custom_providers", []) if p.get("id") != provider_id
            ]

    # -- Vorlagen ----------------------------------------------------------
    def templates(self):
        with self._lock:
            stored = self.data.get("templates")
            if not stored:
                return copy.deepcopy(_templates.DEFAULT_TEMPLATES)
            return copy.deepcopy(stored)

    def set_templates(self, items):
        with self._lock:
            self.data["templates"] = copy.deepcopy(items)

    def reset_templates(self):
        with self._lock:
            self.data["templates"] = None
