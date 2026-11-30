"""Anbindung der KI-Anbieter.

Zwei Adapter decken alle Anbieter ab:

* ``openai``    OpenAI-kompatible Chat-Completions-API (Langdock, OpenRouter,
                OpenAI, Gemini, Mistral, Ollama, LM Studio, eigene)
* ``anthropic`` native Anthropic Messages API (Claude)

Beide streamen die Antwort; ``on_delta`` wird mit jedem Textstück aufgerufen.
Die Bibliotheken der Anbieter lassen sich im Python von LibreOffice nicht
installieren, deshalb wird die HTTP-Schnittstelle direkt angesprochen.
"""

import json

from . import httpclient
from .httpclient import Cancelled, HttpError  # noqa: F401  (Re-Export)

ANTHROPIC_VERSION = "2026-10-21"
ANTHROPIC_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ProviderError(Exception):
    pass


def _base(provider):
    return (provider.get("base_url") or "").rstrip("/")


def _openai_headers(provider, api_key):
    headers = {}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    if "openrouter.ai" in _base(provider):
        headers["X-Title"] = "KI-Sidebar fuer LibreOffice"
    return headers


def _anthropic_headers(api_key, fallbacks):
    headers = {"anthropic-version": ANTHROPIC_VERSION}
    if api_key:
        headers["x-api-key"] = api_key
    if fallbacks:
        headers["anthropic-beta"] = ANTHROPIC_FALLBACK_BETA
    return headers


def is_local(provider):
    return any(h in _base(provider) for h in ("://localhost", "://127.0.0.1", "://[::1]"))


def requires_key(provider):
    """Lokale Dienste (Ollama, LM Studio, localhost) brauchen keinen Schlüssel."""
    return bool(provider.get("needs_key", True)) and not is_local(provider)


def check_ready(provider, api_key, model):
    if not _base(provider):
        raise ProviderError("Für %s ist keine Basis-URL eingetragen." % provider.get("name"))
    if requires_key(provider) and not api_key:
        raise ProviderError(
            "Für %s ist noch kein API-Schlüssel hinterlegt. Bitte unter "
            "‚Einstellungen‘ eintragen." % provider.get("name"))
    if not model:
        raise ProviderError("Bitte ein Modell auswählen oder eintragen.")


def chat(provider, api_key, model, messages, system="", on_delta=None,
         cancel_event=None, settings=None):
    """Führt eine Chat-Anfrage aus und gibt den vollständigen Text zurück.

    ``messages``: Liste von {"role": "user"|"assistant", "content": str}
    """
    settings = settings or {}
    check_ready(provider, api_key, model)
    ptype = provider.get("type", "openai")
    if ptype == "anthropic":
        return _chat_anthropic(provider, api_key, model, messages, system,
                               on_delta, cancel_event, settings)
    return _chat_openai(provider, api_key, model, messages, system,
                        on_delta, cancel_event, settings)


def _emit(on_delta, parts, text):
    if text:
        parts.append(text)
        if on_delta:
            on_delta(text)


# --- OpenAI-kompatibel ---------------------------------------------------

def _chat_openai(provider, api_key, model, messages, system, on_delta, cancel_event, settings):
    url = _base(provider) + "/chat/completions"
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.extend(messages)
    payload = {"model": model, "messages": msgs, "stream": True}
    if provider.get("temperature") not in (None, ""):
        payload["temperature"] = float(provider["temperature"])
    parts = []
    finish = None
    for _event, data in httpclient.post_sse(url, payload, _openai_headers(provider, api_key),
                                            cancel_event=cancel_event):
        if data.strip() == "[DONE]":
            break
        try:
            obj = json.loads(data)
        except ValueError:
            continue
        if "error" in obj and obj["error"]:
            err = obj["error"]
            raise ProviderError(err.get("message", str(err)) if isinstance(err, dict) else str(err))
        for choice in obj.get("choices") or []:
            delta = choice.get("delta") or choice.get("message") or {}
            content = delta.get("content")
            if isinstance(content, str):
                _emit(on_delta, parts, content)
            if choice.get("finish_reason"):
                finish = choice["finish_reason"]
    if finish == "length":
        _emit(on_delta, parts, "\n\n[Antwort wegen Längenbegrenzung abgeschnitten]")
    elif finish == "content_filter":
        _emit(on_delta, parts, "\n\n[Antwort vom Inhaltsfilter des Anbieters blockiert]")
    return "".join(parts)


# --- Anthropic -------------------------------------------------------------

def _chat_anthropic(provider, api_key, model, messages, system, on_delta, cancel_event, settings):
    url = _base(provider) + "/messages"
    fallbacks = bool(settings.get("anthropic_fallbacks", True))
    payload = {
        "model": model,
        "max_tokens": int(settings.get("max_output_tokens") or 16000),
        "messages": messages,
        "stream": True,
    }
    if system:
        payload["system"] = system
    if fallbacks:
        payload["fallbacks"] = "default"
    try:
        return _anthropic_stream(url, payload, _anthropic_headers(api_key, fallbacks),
                                 on_delta, cancel_event)
    except HttpError as exc:
        # Ältere Modelle oder Proxys kennen den Fallback-Parameter nicht.
        if fallbacks and exc.status == 400 and "fallback" in (exc.body or "").lower():
            payload.pop("fallbacks", None)
            return _anthropic_stream(url, payload, _anthropic_headers(api_key, False),
                                     on_delta, cancel_event)
        raise


def _anthropic_stream(url, payload, headers, on_delta, cancel_event):
    parts = []
    stop_reason = None
    for event, data in httpclient.post_sse(url, payload, headers, cancel_event=cancel_event):
        try:
            obj = json.loads(data)
        except ValueError:
            continue
        etype = obj.get("type") or event
        if etype == "content_block_delta":
            delta = obj.get("delta") or {}
            if delta.get("type") == "text_delta":
                _emit(on_delta, parts, delta.get("text", ""))
        elif etype == "message_delta":
            stop_reason = (obj.get("delta") or {}).get("stop_reason") or stop_reason
        elif etype == "error":
            err = obj.get("error") or {}
            raise ProviderError("Anthropic: %s" % (err.get("message") or err))
    if stop_reason == "refusal":
        _emit(on_delta, parts, "\n\n[Das Modell hat die Anfrage abgelehnt.]")
    elif stop_reason == "max_tokens":
        _emit(on_delta, parts, "\n\n[Antwort wegen Längenbegrenzung abgeschnitten]")
    return "".join(parts)


# --- Modelle abrufen ------------------------------------------------------

def list_models(provider, api_key):
    base = _base(provider)
    if not base:
        raise ProviderError("Keine Basis-URL eingetragen.")
    if provider.get("type") == "anthropic":
        data = httpclient.get_json(base + "/models?limit=100",
                                   _anthropic_headers(api_key, False))
    else:
        data = httpclient.get_json(base + "/models", _openai_headers(provider, api_key))
    items = data.get("data") if isinstance(data, dict) else data
    if items is None and isinstance(data, dict):
        items = data.get("models", [])
    ids = []
    for item in items or []:
        if isinstance(item, dict):
            mid = item.get("id") or item.get("name")
        else:
            mid = str(item)
        if mid:
            if mid.startswith("models/"):
                mid = mid[len("models/"):]
            ids.append(mid)
    return sorted(set(ids), key=str.lower)


def test_connection(provider, api_key, model, settings=None):
    """Kurzer Test: sendet eine Mini-Anfrage und gibt die Antwort zurück."""
    return chat(provider, api_key, model,
                [{"role": "user", "content": "Antworte nur mit: OK"}],
                settings=dict(settings or {}, max_output_tokens=1024))
