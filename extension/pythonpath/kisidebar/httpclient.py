"""Kleiner HTTP-Client auf Basis der Standardbibliothek.

LibreOffice bringt auf macOS ein eigenes Python mit. Dort fehlt oft ein
CA-Zertifikatsbündel, weshalb HTTPS-Aufrufe mit CERTIFICATE_VERIFY_FAILED
scheitern. ``ssl_context()`` sucht deshalb nacheinander nach einem
nutzbaren Bündel und exportiert notfalls die Stammzertifikate aus dem
macOS-Schlüsselbund.
"""

import json
import os
import ssl
import subprocess
import sys
import urllib.error
import urllib.request

USER_AGENT = "KI-Sidebar-LibreOffice/0.1"

_ctx = None
_cache_dir = None


class HttpError(Exception):
    def __init__(self, status, message, body=""):
        super().__init__(message)
        self.status = status
        self.body = body


class Cancelled(Exception):
    pass


def set_cache_dir(path):
    global _cache_dir
    _cache_dir = path


def _candidate_cafiles():
    env = os.environ.get("SSL_CERT_FILE")
    if env:
        yield env
    try:
        import certifi  # noqa: F401  (optional)
        yield certifi.where()
    except Exception:
        pass
    for path in ("/etc/ssl/cert.pem", "/private/etc/ssl/cert.pem",
                 "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt",
                 "/usr/local/etc/openssl/cert.pem", "/opt/homebrew/etc/openssl@3/cert.pem"):
        yield path


def _export_macos_roots():
    """Exportiert die Stammzertifikate des Systems in eine PEM-Datei."""
    if sys.platform != "darwin" or not _cache_dir:
        return None
    target = os.path.join(_cache_dir, "ca-bundle.pem")
    if os.path.exists(target) and os.path.getsize(target) > 1000:
        return target
    pem = b""
    for keychain in ("/System/Library/Keychains/SystemRootCertificates.keychain",
                     "/Library/Keychains/System.keychain"):
        try:
            pem += subprocess.run(
                ["/usr/bin/security", "find-certificate", "-a", "-p", keychain],
                capture_output=True, timeout=20, check=False).stdout
        except (OSError, subprocess.SubprocessError):
            continue
    if not pem:
        return None
    os.makedirs(_cache_dir, exist_ok=True)
    with open(target, "wb") as fh:
        fh.write(pem)
    return target


def ssl_context():
    global _ctx
    if _ctx is not None:
        return _ctx
    ctx = ssl.create_default_context()
    loaded = ctx.cert_store_stats().get("x509_ca", 0) > 0
    if not loaded:
        for path in _candidate_cafiles():
            if path and os.path.isfile(path):
                try:
                    ctx.load_verify_locations(cafile=path)
                    loaded = True
                    break
                except (OSError, ssl.SSLError):
                    continue
    if not loaded:
        exported = _export_macos_roots()
        if exported:
            try:
                ctx.load_verify_locations(cafile=exported)
            except (OSError, ssl.SSLError):
                pass
    _ctx = ctx
    return ctx


def _error_message(status, body):
    try:
        data = json.loads(body)
        err = data.get("error", data)
        if isinstance(err, dict):
            msg = err.get("message") or err.get("type") or body
        else:
            msg = str(err)
    except (ValueError, AttributeError):
        msg = body.strip()[:500] or "HTTP %s" % status
    hints = {
        401: "Schlüssel ungültig oder fehlt.",
        403: "Zugriff verweigert (Schlüssel/Berechtigung prüfen).",
        404: "Adresse oder Modell nicht gefunden.",
        429: "Ratenlimit oder Guthaben erschöpft.",
    }
    hint = hints.get(status)
    return "HTTP %s: %s%s" % (status, msg, (" – " + hint) if hint else "")


def _open(method, url, headers, payload, timeout):
    data = None
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    hdrs.update(headers or {})
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    ctx = ssl_context() if url.lower().startswith("https") else None
    try:
        return urllib.request.urlopen(req, timeout=timeout, context=ctx)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:
            pass
        raise HttpError(exc.code, _error_message(exc.code, body), body) from None
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise HttpError(0, "Zertifikatsprüfung fehlgeschlagen (%s). "
                               "Siehe README, Abschnitt Fehlerbehebung." % reason) from None
        raise HttpError(0, "Verbindung fehlgeschlagen: %s" % reason) from None
    except OSError as exc:
        raise HttpError(0, "Verbindung fehlgeschlagen: %s" % exc) from None


def get_json(url, headers=None, timeout=30):
    with _open("GET", url, headers, None, timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def post_json(url, payload, headers=None, timeout=120):
    with _open("POST", url, headers, payload, timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def post_sse(url, payload, headers=None, timeout=300, cancel_event=None):
    """Sendet eine POST-Anfrage und liefert Server-Sent-Events als
    (event, data)-Tupel. ``data`` ist der rohe String."""
    hdrs = {"Accept": "text/event-stream"}
    hdrs.update(headers or {})
    resp = _open("POST", url, hdrs, payload, timeout)
    try:
        event = None
        data_lines = []
        for raw in resp:
            if cancel_event is not None and cancel_event.is_set():
                raise Cancelled()
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if not line:
                if data_lines:
                    yield event, "\n".join(data_lines)
                event, data_lines = None, []
                continue
            if line.startswith(":"):
                continue
            field, _, value = line.partition(":")
            if value.startswith(" "):
                value = value[1:]
            if field == "event":
                event = value
            elif field == "data":
                data_lines.append(value)
        if data_lines:
            yield event, "\n".join(data_lines)
    finally:
        try:
            resp.close()
        except Exception:
            pass
