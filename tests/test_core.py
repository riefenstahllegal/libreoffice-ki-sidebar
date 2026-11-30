"""Tests für die Teile ohne UNO. Aufruf:  python3 -m unittest discover tests"""

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "extension", "pythonpath"))

from kisidebar import config, keystore, markdown, providers, templates  # noqa: E402


class FakeHandler(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *args):
        pass

    def _json(self, status, obj):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _sse(self, events):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for ev in events:
            self.wfile.write(ev.encode())
            self.wfile.flush()

    def do_GET(self):
        FakeHandler.requests.append(("GET", self.path, self.headers, None))
        if self.path.startswith("/v1/models") or self.path.startswith("/anth/v1/models"):
            self._json(200, {"data": [{"id": "zeta"}, {"id": "alpha"}, {"id": "models/gemini-x"}]})
        else:
            self._json(404, {"error": {"message": "nope"}})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        FakeHandler.requests.append(("POST", self.path, self.headers, body))
        if self.path == "/v1/chat/completions":
            if self.headers.get("Authorization") != "Bearer sk-test":
                return self._json(401, {"error": {"message": "Invalid API key"}})
            if body.get("model") == "long":
                chunks = [{"choices": [{"delta": {"content": "Teil"}, "finish_reason": "length"}]}]
            else:
                chunks = [{"choices": [{"delta": {"role": "assistant"}}]},
                          {"choices": [{"delta": {"content": "Hal"}}]},
                          {"choices": [{"delta": {"content": "lo"}, "finish_reason": "stop"}]}]
            self._sse(["data: %s\n\n" % json.dumps(c) for c in chunks] + ["data: [DONE]\n\n"])
        elif self.path == "/anth/v1/messages":
            if self.headers.get("x-api-key") != "sk-ant":
                return self._json(401, {"type": "error", "error": {"message": "invalid x-api-key"}})
            if body.get("model") == "old" and "fallbacks" in body:
                return self._json(400, {"type": "error", "error": {"message": "fallbacks: not supported"}})
            stop = "refusal" if body.get("model") == "refuse" else "end_turn"
            events = [
                ("message_start", {"type": "message_start", "message": {}}),
                ("content_block_start", {"type": "content_block_start", "index": 0,
                                         "content_block": {"type": "thinking", "thinking": ""}}),
                ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                         "delta": {"type": "thinking_delta", "thinking": "hmm"}}),
                ("content_block_delta", {"type": "content_block_delta", "index": 1,
                                         "delta": {"type": "text_delta", "text": "Guten "}}),
                ("ping", {"type": "ping"}),
                ("content_block_delta", {"type": "content_block_delta", "index": 1,
                                         "delta": {"type": "text_delta", "text": "Tag"}}),
                ("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop}}),
                ("message_stop", {"type": "message_stop"}),
            ]
            self._sse(["event: %s\ndata: %s\n\n" % (n, json.dumps(d)) for n, d in events])
        else:
            self._json(404, {"error": {"message": "not found"}})


class ProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeHandler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        FakeHandler.requests.clear()

    def prov(self, ptype="openai", path="/v1", needs_key=True):
        return {"id": "x", "name": "Test", "type": ptype, "needs_key": needs_key,
                "base_url": "http://127.0.0.1:%d%s" % (self.port, path)}

    def test_openai_stream(self):
        deltas = []
        out = providers.chat(self.prov(), "sk-test", "m", [{"role": "user", "content": "Hi"}],
                             system="Sys", on_delta=deltas.append)
        self.assertEqual(out, "Hallo")
        self.assertEqual(deltas, ["Hal", "lo"])
        body = FakeHandler.requests[-1][3]
        self.assertEqual(body["messages"][0], {"role": "system", "content": "Sys"})
        self.assertTrue(body["stream"])
        self.assertNotIn("temperature", body)

    def test_openai_length_notice(self):
        out = providers.chat(self.prov(), "sk-test", "long", [{"role": "user", "content": "Hi"}])
        self.assertIn("abgeschnitten", out)

    def test_openai_bad_key(self):
        with self.assertRaises(providers.HttpError) as cm:
            providers.chat(self.prov(), "falsch", "m", [{"role": "user", "content": "Hi"}])
        self.assertEqual(cm.exception.status, 401)
        self.assertIn("Invalid API key", str(cm.exception))
        self.assertIn("Schlüssel", str(cm.exception))

    def test_missing_key(self):
        prov = self.prov()
        prov["base_url"] = "https://example.invalid/v1"
        with self.assertRaises(providers.ProviderError):
            providers.chat(prov, "", "m", [{"role": "user", "content": "Hi"}])

    def test_local_needs_no_key(self):
        prov = self.prov()
        prov["base_url"] = "http://localhost:1/v1"
        providers.check_ready(prov, "", "m")  # keine Ausnahme

    def test_anthropic_stream(self):
        out = providers.chat(self.prov("anthropic", "/anth/v1"), "sk-ant", "claude-opus-5-5",
                             [{"role": "user", "content": "Hi"}], system="Sys",
                             settings={"max_output_tokens": 1234, "anthropic_fallbacks": True})
        self.assertEqual(out, "Guten Tag")
        _m, _p, headers, body = FakeHandler.requests[-1]
        self.assertEqual(headers.get("anthropic-version"), providers.ANTHROPIC_VERSION)
        self.assertEqual(headers.get("anthropic-beta"), providers.ANTHROPIC_FALLBACK_BETA)
        self.assertEqual(body["system"], "Sys")
        self.assertEqual(body["max_tokens"], 1234)
        self.assertEqual(body["fallbacks"], "default")
        self.assertNotIn("temperature", body)
        self.assertNotIn("thinking", body)

    def test_anthropic_fallback_retry(self):
        out = providers.chat(self.prov("anthropic", "/anth/v1"), "sk-ant", "old",
                             [{"role": "user", "content": "Hi"}])
        self.assertEqual(out, "Guten Tag")
        self.assertNotIn("fallbacks", FakeHandler.requests[-1][3])
        self.assertNotIn("anthropic-beta", FakeHandler.requests[-1][2])

    def test_anthropic_refusal(self):
        out = providers.chat(self.prov("anthropic", "/anth/v1"), "sk-ant", "refuse",
                             [{"role": "user", "content": "Hi"}])
        self.assertIn("abgelehnt", out)

    def test_cancel(self):
        ev = threading.Event()
        ev.set()
        with self.assertRaises(providers.Cancelled):
            providers.chat(self.prov(), "sk-test", "m", [{"role": "user", "content": "Hi"}],
                           cancel_event=ev)

    def test_list_models(self):
        self.assertEqual(providers.list_models(self.prov(), "sk-test"), ["alpha", "gemini-x", "zeta"])
        self.assertEqual(providers.list_models(self.prov("anthropic", "/anth/v1"), "sk-ant"),
                         ["alpha", "gemini-x", "zeta"])

    def test_connection_refused(self):
        prov = self.prov()
        prov["base_url"] = "http://127.0.0.1:1/v1"
        with self.assertRaises(providers.HttpError) as cm:
            providers.chat(prov, "sk-test", "m", [{"role": "user", "content": "Hi"}])
        self.assertIn("Verbindung", str(cm.exception))


class ConfigTests(unittest.TestCase):
    def test_roundtrip_and_overrides(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = config.Config(d)
            self.assertEqual(cfg.active_provider()["id"], "langdock")
            prov = cfg.provider("langdock")
            prov["base_url"] = "https://api.langdock.com/openai/us/v1"
            cfg.set_provider_overrides("langdock", config.provider_overrides(prov))
            cfg.set("active_provider", "anthropic")
            cfg.save()
            cfg2 = config.Config(d)
            self.assertEqual(cfg2.provider("langdock")["base_url"], "https://api.langdock.com/openai/us/v1")
            self.assertEqual(cfg2.get("providers"), {"langdock": {"base_url": "https://api.langdock.com/openai/us/v1"}})
            self.assertEqual(cfg2.active_provider()["id"], "anthropic")
            # Schlüssel stehen nie in der Konfigurationsdatei
            with open(os.path.join(d, "config.json"), encoding="utf-8") as fh:
                self.assertNotIn("key", json.load(fh).get("providers", {}).get("langdock", {}))

    def test_custom_provider(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = config.Config(d)
            pid = cfg.add_custom_provider("Kanzlei-Proxy", "https://ki.example/v1")
            cfg.save()
            self.assertEqual(config.Config(d).provider(pid)["name"], "Kanzlei-Proxy")

    def test_broken_file(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "config.json"), "w") as fh:
                fh.write("{kaputt")
            cfg = config.Config(d)
            self.assertEqual(cfg.get("active_provider"), "langdock")
            self.assertTrue(os.path.exists(os.path.join(d, "config.json.defekt")))

    def test_default_templates(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = config.Config(d)
            names = [t["name"] for t in templates.for_app(cfg.templates(), "writer")[:4]]
            self.assertEqual(names, ["Zusammenfassen", "Umformulieren", "Klausel prüfen", "Antwort entwerfen"])
            self.assertTrue(templates.for_app(cfg.templates(), "calc"))


class TemplateTests(unittest.TestCase):
    def test_render(self):
        out = templates.render("Prüfe {text}. Hinweis: {eingabe}", "Klausel", "eilig")
        self.assertIn("<dokument>\nKlausel\n</dokument>", out)
        self.assertIn("eilig", out)

    def test_render_appends_context(self):
        out = templates.render("Fasse zusammen.", "Inhalt")
        self.assertTrue(out.endswith("<dokument>\nInhalt\n</dokument>"))


class MarkdownTests(unittest.TestCase):
    def test_parse(self):
        blocks = markdown.parse("# Titel\nDas ist **wichtig** hier.\n- Punkt *eins*\n  - Unterpunkt\n---\n`code`")
        self.assertEqual(blocks[0], [("Titel", True)])
        self.assertEqual(blocks[1], [("Das ist ", False), ("wichtig", True), (" hier.", False)])
        self.assertEqual(blocks[2], [("• ", False), ("Punkt eins", False)])
        self.assertEqual(blocks[3][0], ("    • ", False))
        self.assertEqual(blocks[4], [("code", False)])

    def test_plain(self):
        self.assertEqual(markdown.to_plain("**A** und __B__"), "A und B")


class KeyStoreTests(unittest.TestCase):
    def test_filestore(self):
        with tempfile.TemporaryDirectory() as d:
            ks = keystore.KeyStore(d, backend=keystore.FileStore(d))
            self.assertFalse(ks.has("langdock"))
            ks.set("langdock", "sk-abc123")
            self.assertEqual(keystore.KeyStore(d, backend=keystore.FileStore(d)).get("langdock"), "sk-abc123")
            self.assertEqual(os.stat(os.path.join(d, "keys.json")).st_mode & 0o777, 0o600)
            ks.delete("langdock")
            self.assertFalse(keystore.KeyStore(d, backend=keystore.FileStore(d)).has("langdock"))

    def test_validate(self):
        with self.assertRaises(keystore.KeyStoreError):
            keystore.validate_key('abc" ; rm -rf /')
        self.assertEqual(keystore.validate_key("  sk-ant-api03-AbC_x  "), "sk-ant-api03-AbC_x")


if __name__ == "__main__":
    unittest.main()
