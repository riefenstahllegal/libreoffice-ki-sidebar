"""Einstellungsdialog: Anbieter & Schlüssel, Vorlagen, Allgemein."""

import copy
import re

import unohelper
from com.sun.star.awt import XActionListener, XItemListener

from . import config as _config
from . import keystore, log, providers

TYPES = [("openai", "OpenAI-kompatibel"), ("anthropic", "Anthropic (Claude)")]
OUTPUTS = [
    ("insert", "Einfügen"),
    ("replace", "Ersetzen"),
    ("comment", "Kommentar"),
    ("track", "Nachverfolgte Änderung"),
]


class _L(unohelper.Base, XActionListener, XItemListener):
    def __init__(self, fn):
        self.fn = fn

    def actionPerformed(self, ev):
        self._run()

    def itemStateChanged(self, ev):
        self._run()

    def _run(self):
        try:
            self.fn()
        except Exception:
            log.get().exception("Fehler im Einstellungsdialog")

    def disposing(self, ev):
        pass


def show(ctx, state, parent_window=None):
    dlg = SettingsDialog(ctx, state, parent_window)
    return dlg.run()


class SettingsDialog:
    W, H = 320, 282

    def __init__(self, ctx, state, parent_window):
        self.ctx = ctx
        self.smgr = ctx.ServiceManager
        self.state = state
        self.cfg = state.config
        self.keys = state.keys
        self.parent = parent_window
        self.provs = self.cfg.providers()
        self.tpls = self.cfg.templates()
        self.cur_prov = None
        self.cur_tpl = None
        self._listeners = []
        self._build()

    # --- Aufbau ----------------------------------------------------------
    def _build(self):
        dm = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", self.ctx)
        dm.Width, dm.Height = self.W, self.H
        dm.Title = "KI-Sidebar – Einstellungen"
        dm.Step = 1
        self.dm = dm
        a = self._add

        # Reiter (Step 0 = immer sichtbar)
        a("Button", "tab1", 6, 4, 70, 14, 0, Label="Anbieter", on=lambda: self._page(1))
        a("Button", "tab2", 80, 4, 70, 14, 0, Label="Vorlagen", on=lambda: self._page(2))
        a("Button", "tab3", 154, 4, 70, 14, 0, Label="Allgemein", on=lambda: self._page(3))

        # Seite 1: Anbieter
        a("FixedText", "l_prov", 6, 24, 64, 10, 1, Label="Anbieter:")
        a("ListBox", "prov", 72, 22, 150, 12, 1, Dropdown=True, on_item=self._prov_changed)
        a("Button", "prov_new", 226, 21, 44, 13, 1, Label="Eigener …", on=self._prov_new)
        a("Button", "prov_del", 272, 21, 42, 13, 1, Label="Entfernen", on=self._prov_del)
        a("FixedText", "l_name", 6, 39, 64, 10, 1, Label="Name:")
        a("Edit", "name", 72, 37, 150, 12, 1)
        a("FixedText", "hint", 72, 52, 242, 18, 1, MultiLine=True)
        a("FixedText", "l_type", 6, 74, 64, 10, 1, Label="Schnittstelle:")
        a("ListBox", "type", 72, 72, 150, 12, 1, Dropdown=True,
          StringItemList=tuple(l for _k, l in TYPES))
        a("FixedText", "l_url", 6, 90, 64, 10, 1, Label="Basis-URL:")
        a("Edit", "url", 72, 88, 242, 12, 1)
        a("FixedText", "l_key", 6, 106, 64, 10, 1, Label="API-Schlüssel:")
        a("Edit", "key", 72, 104, 150, 12, 1, EchoChar=ord("*"))
        a("Button", "key_save", 226, 103, 44, 13, 1, Label="Speichern", on=self._key_save)
        a("Button", "key_del", 272, 103, 42, 13, 1, Label="Löschen", on=self._key_del)
        a("FixedText", "keyinfo", 72, 119, 242, 10, 1)
        a("FixedText", "l_model", 6, 134, 64, 10, 1, Label="Standardmodell:")
        a("ComboBox", "model", 72, 132, 150, 12, 1, Dropdown=True)
        a("Button", "fetch", 226, 131, 88, 13, 1, Label="Modelle abrufen", on=self._fetch)
        a("FixedText", "l_models", 6, 150, 64, 20, 1, Label="Modellliste\n(eine je Zeile):", MultiLine=True)
        a("Edit", "models", 72, 148, 242, 50, 1, MultiLine=True, VScroll=True)
        a("Button", "test", 72, 203, 90, 13, 1, Label="Verbindung testen", on=self._test)
        a("Button", "reset", 166, 203, 90, 13, 1, Label="Standard wiederherstellen", on=self._prov_reset)

        # Seite 2: Vorlagen
        a("ListBox", "tpl", 6, 24, 100, 186, 2, on_item=self._tpl_changed)
        a("FixedText", "l_tname", 112, 25, 36, 10, 2, Label="Name:")
        a("Edit", "tname", 150, 23, 164, 12, 2)
        a("FixedText", "l_tapps", 112, 41, 36, 10, 2, Label="Programme:")
        a("CheckBox", "t_writer", 150, 40, 50, 10, 2, Label="Writer")
        a("CheckBox", "t_calc", 205, 40, 50, 10, 2, Label="Calc")
        a("FixedText", "l_tout", 112, 57, 36, 10, 2, Label="Übernahme:")
        a("ListBox", "tout", 150, 55, 164, 12, 2, Dropdown=True,
          StringItemList=tuple(l for _k, l in OUTPUTS))
        a("FixedText", "l_tprompt", 112, 72, 100, 10, 2, Label="Prompt:")
        a("Edit", "tprompt", 112, 82, 202, 112, 2, MultiLine=True, VScroll=True)
        a("FixedText", "thint", 112, 197, 202, 14, 2, MultiLine=True,
          Label="Platzhalter: {text} = Dokumentkontext, {eingabe} = Text im Eingabefeld.")
        a("Button", "t_new", 6, 214, 48, 13, 2, Label="Neu", on=self._tpl_new)
        a("Button", "t_del", 58, 214, 48, 13, 2, Label="Löschen", on=self._tpl_del)
        a("Button", "t_up", 112, 214, 60, 13, 2, Label="Nach oben", on=self._tpl_up)
        a("Button", "t_reset", 176, 214, 138, 13, 2, Label="Standardvorlagen wiederherstellen",
          on=self._tpl_reset)

        # Seite 3: Allgemein
        a("FixedText", "l_sys", 6, 24, 200, 10, 3, Label="System-Prompt (gilt für alle Anfragen):")
        a("Edit", "sys", 6, 34, 308, 76, 3, MultiLine=True, VScroll=True)
        a("FixedText", "l_maxctx", 6, 120, 130, 10, 3, Label="Max. Kontext (Zeichen):")
        a("Edit", "maxctx", 140, 118, 60, 12, 3)
        a("FixedText", "l_maxout", 6, 136, 130, 10, 3, Label="Max. Antwortlänge (Tokens, Claude):")
        a("Edit", "maxout", 140, 134, 60, 12, 3)
        a("FixedText", "l_hist", 6, 152, 130, 10, 3, Label="Verlauf (Gesprächsrunden):")
        a("Edit", "hist", 140, 150, 60, 12, 3)
        a("FixedText", "l_author", 6, 168, 130, 10, 3, Label="Autor für Kommentare:")
        a("Edit", "author", 140, 166, 120, 12, 3)
        a("CheckBox", "fallback", 6, 184, 308, 10, 3,
          Label="Claude: bei Ablehnung automatisch auf ein anderes Modell ausweichen (Beta)")
        a("FixedText", "storeinfo", 6, 200, 308, 28, 3, MultiLine=True)

        # Immer sichtbar
        a("FixedText", "status", 6, 236, 308, 18, 0, MultiLine=True)
        a("Button", "ok", 206, 262, 52, 14, 0, Label="Speichern", PushButtonType=1, DefaultButton=True)
        a("Button", "cancel", 262, 262, 52, 14, 0, Label="Abbrechen", PushButtonType=2)

        self.dlg = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", self.ctx)
        self.dlg.setModel(dm)
        self.toolkit = self.smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        self.dlg.createPeer(self.toolkit, self.parent)
        for name, kind, fn in self._listeners:
            ctrl = self.dlg.getControl(name)
            if kind == "action":
                ctrl.addActionListener(_L(fn))
            else:
                ctrl.addItemListener(_L(fn))
        self._fill()

    def _add(self, kind, name, x, y, w, h, step, on=None, on_item=None, **props):
        m = self.dm.createInstance("com.sun.star.awt.UnoControl%sModel" % kind)
        m.PositionX, m.PositionY, m.Width, m.Height = x, y, w, h
        m.Step = step
        for k, v in props.items():
            setattr(m, k, v)
        self.dm.insertByName(name, m)
        if on:
            self._listeners.append((name, "action", on))
        if on_item:
            self._listeners.append((name, "item", on_item))

    def _m(self, name):
        return self.dm.getByName(name)

    def _page(self, n):
        self._commit_prov()
        self._commit_tpl()
        self.dm.Step = n

    def _status(self, text):
        self._m("status").Label = text
        try:
            self.toolkit.processEventsToIdle()
        except Exception:
            pass

    # --- Füllen ----------------------------------------------------------
    def _fill(self):
        self._fill_prov_list(self.cfg.get("active_provider"))
        self._fill_tpl_list(0)
        self._m("sys").Text = self.cfg.get("system_prompt") or ""
        self._m("maxctx").Text = str(self.cfg.get("max_context_chars"))
        self._m("maxout").Text = str(self.cfg.get("max_output_tokens"))
        self._m("hist").Text = str(self.cfg.get("history_turns"))
        self._m("author").Text = self.cfg.get("comment_author") or ""
        self._m("fallback").State = 1 if self.cfg.get("anthropic_fallbacks") else 0
        info = "Schlüsselablage: %s." % self.keys.name
        if not self.keys.secure:
            info += (" Achtung: Auf diesem System steht kein Schlüsselbund zur Verfügung; "
                     "die Schlüssel liegen unverschlüsselt im Profilordner.")
        self._m("storeinfo").Label = info

    def _fill_prov_list(self, select_id):
        ids = [p["id"] for p in self.provs]
        self._m("prov").StringItemList = tuple(p["name"] for p in self.provs)
        idx = ids.index(select_id) if select_id in ids else 0
        self._m("prov").SelectedItems = (idx,)
        self.cur_prov = None
        self._load_prov(idx)

    def _load_prov(self, idx):
        p = self.provs[idx]
        self.cur_prov = idx
        custom = bool(p.get("custom"))
        self._m("name").Text = p.get("name", "")
        self._m("name").Enabled = custom
        self._m("prov_del").Enabled = custom
        self._m("reset").Enabled = not custom
        self._m("hint").Label = p.get("hint", "")
        tkeys = [k for k, _l in TYPES]
        self._m("type").SelectedItems = (tkeys.index(p.get("type", "openai")),)
        self._m("url").Text = p.get("base_url", "")
        self._m("key").Text = ""
        models = list(p.get("models") or [])
        self._m("models").Text = "\n".join(models)
        self._m("model").StringItemList = tuple(models)
        self._m("model").Text = p.get("model", "")
        self._update_keyinfo()

    def _update_keyinfo(self):
        p = self.provs[self.cur_prov]
        if not providers.requires_key(p):
            text = "Kein Schlüssel nötig (lokaler Dienst)."
        elif self.keys.has(p["id"]):
            text = "✓ Schlüssel hinterlegt (%s)." % self.keys.name
        else:
            text = "Noch kein Schlüssel hinterlegt."
        self._m("keyinfo").Label = text

    def _commit_prov(self):
        if self.cur_prov is None:
            return
        p = self.provs[self.cur_prov]
        if p.get("custom"):
            p["name"] = (self._m("name").Text or "").strip() or p["name"]
        sel = self._m("type").SelectedItems
        p["type"] = TYPES[sel[0] if sel else 0][0]
        p["base_url"] = (self._m("url").Text or "").strip()
        models = [m.strip() for m in re.split(r"[\n,]", self._m("models").Text or "") if m.strip()]
        p["models"] = models
        p["model"] = (self._m("model").Text or "").strip()

    def _commit_tpl(self):
        if self.cur_tpl is None or self.cur_tpl >= len(self.tpls):
            return
        t = self.tpls[self.cur_tpl]
        t["name"] = (self._m("tname").Text or "").strip() or "Ohne Namen"
        apps = []
        if self._m("t_writer").State:
            apps.append("writer")
        if self._m("t_calc").State:
            apps.append("calc")
        t["apps"] = apps or ["writer"]
        sel = self._m("tout").SelectedItems
        t["output"] = OUTPUTS[sel[0] if sel else 0][0]
        t["prompt"] = self._m("tprompt").Text or ""

    def _fill_tpl_list(self, idx):
        self._m("tpl").StringItemList = tuple(t["name"] for t in self.tpls)
        self.cur_tpl = None
        if self.tpls:
            idx = max(0, min(idx, len(self.tpls) - 1))
            self._m("tpl").SelectedItems = (idx,)
            self._load_tpl(idx)

    def _load_tpl(self, idx):
        t = self.tpls[idx]
        self.cur_tpl = idx
        self._m("tname").Text = t.get("name", "")
        apps = t.get("apps") or []
        self._m("t_writer").State = 1 if "writer" in apps else 0
        self._m("t_calc").State = 1 if "calc" in apps else 0
        okeys = [k for k, _l in OUTPUTS]
        out = t.get("output", "insert")
        self._m("tout").SelectedItems = (okeys.index(out) if out in okeys else 0,)
        self._m("tprompt").Text = t.get("prompt", "")

    # --- Aktionen Anbieter ----------------------------------------------
    def _prov_changed(self):
        sel = self._m("prov").SelectedItems
        if not sel or sel[0] == self.cur_prov:
            return
        self._commit_prov()
        self._load_prov(sel[0])
        self._status("")

    def _prov_new(self):
        self._commit_prov()
        n = 1
        ids = {p["id"] for p in self.provs}
        while "eigener%d" % n in ids:
            n += 1
        self.provs.append({
            "id": "eigener%d" % n, "name": "Eigener Anbieter %d" % n, "type": "openai",
            "base_url": "https://", "needs_key": True, "models": [], "model": "",
            "hint": "Eigener OpenAI-kompatibler Anbieter. Name, URL und Schlüssel eintragen.",
            "custom": True,
        })
        self._fill_prov_list("eigener%d" % n)

    def _prov_del(self):
        p = self.provs[self.cur_prov]
        if not p.get("custom"):
            return
        self.keys.delete(p["id"])
        del self.provs[self.cur_prov]
        self.cur_prov = None
        self._fill_prov_list(self.provs[0]["id"])

    def _prov_reset(self):
        p = self.provs[self.cur_prov]
        base = next((d for d in _config.DEFAULT_PROVIDERS if d["id"] == p["id"]), None)
        if base:
            self.provs[self.cur_prov] = copy.deepcopy(base)
            self.cur_prov = None
            self._fill_prov_list(base["id"])
            self._status("Standardwerte für %s wiederhergestellt." % base["name"])

    def _key_for_request(self, p):
        typed = (self._m("key").Text or "").strip()
        return typed or self.keys.get(p["id"])

    def _key_save(self):
        p = self.provs[self.cur_prov]
        key = (self._m("key").Text or "").strip()
        try:
            self.keys.set(p["id"], key)
        except keystore.KeyStoreError as exc:
            self._status("Schlüssel nicht gespeichert: %s" % exc)
            return
        self._m("key").Text = ""
        self._update_keyinfo()
        self._status("Schlüssel für %s gespeichert (%s)." % (p["name"], self.keys.name))

    def _key_del(self):
        p = self.provs[self.cur_prov]
        self.keys.delete(p["id"])
        self._update_keyinfo()
        self._status("Schlüssel für %s gelöscht." % p["name"])

    def _fetch(self):
        self._commit_prov()
        p = self.provs[self.cur_prov]
        self._status("Modelle werden abgerufen …")
        try:
            ids = providers.list_models(p, self._key_for_request(p))
        except Exception as exc:
            self._status("Abruf fehlgeschlagen: %s" % exc)
            return
        if not ids:
            self._status("Der Anbieter hat keine Modelle gemeldet.")
            return
        p["models"] = ids
        if not p.get("model") or p["model"] not in ids:
            p["model"] = p.get("model") or ids[0]
        self._load_prov(self.cur_prov)
        self._status("%d Modelle geladen. Nicht benötigte Zeilen können gelöscht werden." % len(ids))

    def _test(self):
        self._commit_prov()
        p = self.provs[self.cur_prov]
        self._status("Verbindung wird getestet …")
        try:
            answer = providers.test_connection(p, self._key_for_request(p), p.get("model"),
                                               {"anthropic_fallbacks": False})
        except Exception as exc:
            self._status("Test fehlgeschlagen: %s" % exc)
            return
        self._status("✓ Verbindung in Ordnung. Antwort: %s" % (answer.strip()[:80] or "(leer)"))

    # --- Aktionen Vorlagen ----------------------------------------------
    def _tpl_changed(self):
        sel = self._m("tpl").SelectedItems
        if not sel or sel[0] == self.cur_tpl:
            return
        self._commit_tpl()
        self._load_tpl(sel[0])

    def _tpl_new(self):
        self._commit_tpl()
        n = len(self.tpls) + 1
        self.tpls.append({"id": "eigene%d" % n, "name": "Neue Vorlage", "apps": ["writer"],
                          "output": "insert", "prompt": "Anweisung …\n\n{text}"})
        self._fill_tpl_list(len(self.tpls) - 1)

    def _tpl_del(self):
        if self.cur_tpl is None:
            return
        del self.tpls[self.cur_tpl]
        idx = self.cur_tpl
        self.cur_tpl = None
        self._fill_tpl_list(idx)

    def _tpl_up(self):
        i = self.cur_tpl
        if not i:
            return
        self._commit_tpl()
        self.tpls[i - 1], self.tpls[i] = self.tpls[i], self.tpls[i - 1]
        self._fill_tpl_list(i - 1)

    def _tpl_reset(self):
        from . import templates
        self.tpls = copy.deepcopy(templates.DEFAULT_TEMPLATES)
        self._fill_tpl_list(0)
        self._status("Standardvorlagen wiederhergestellt (wird beim Speichern übernommen).")

    # --- Ausführen / Speichern ------------------------------------------
    def run(self):
        result = self.dlg.execute()
        if result == 1:
            self._commit_prov()
            self._commit_tpl()
            self.save()
        self.dlg.dispose()
        return result == 1

    def save(self):
        # Ein noch nicht gespeicherter Schlüssel im Feld wird mit übernommen.
        if self.cur_prov is not None and (self._m("key").Text or "").strip():
            try:
                self.keys.set(self.provs[self.cur_prov]["id"], self._m("key").Text)
            except keystore.KeyStoreError as exc:
                log.get().warning("Schlüssel nicht gespeichert: %s", exc)
        custom = []
        for p in self.provs:
            if p.get("custom"):
                custom.append(p)
            else:
                self.cfg.set_provider_overrides(p["id"], _config.provider_overrides(p))
        self.cfg.set_custom_providers(custom)
        from . import templates
        if self.tpls == templates.DEFAULT_TEMPLATES:
            self.cfg.reset_templates()
        else:
            self.cfg.set_templates(self.tpls)
        self.cfg.set("system_prompt", self._m("sys").Text or "")
        for field, key, default in (("maxctx", "max_context_chars", 200000),
                                    ("maxout", "max_output_tokens", 16000),
                                    ("hist", "history_turns", 10)):
            try:
                self.cfg.set(key, max(0, int((self._m(field).Text or "").strip())))
            except ValueError:
                self.cfg.set(key, default)
        self.cfg.set("comment_author", (self._m("author").Text or "").strip() or "KI-Assistent")
        self.cfg.set("anthropic_fallbacks", bool(self._m("fallback").State))
        ids = [p["id"] for p in self.provs]
        if self.cfg.get("active_provider") not in ids:
            self.cfg.set("active_provider", ids[0])
        self.cfg.save()
        self.state.notify_changed()
