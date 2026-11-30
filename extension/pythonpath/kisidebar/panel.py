"""Das Sidebar-Panel: Chat, Eingabe, Anbieter/Modell, Schnellaktionen."""

import threading
import traceback

import uno
import unohelper
from com.sun.star.awt import (XActionListener, XCallback, XItemListener, XKeyListener,
                              XWindowListener)
from com.sun.star.awt.Key import RETURN
from com.sun.star.awt.KeyModifier import MOD1
from com.sun.star.lang import XComponent
from com.sun.star.ui import XSidebarPanel, XToolPanel, XUIElement
from com.sun.star.ui.UIElementType import TOOLPANEL

from . import app as _app
from . import config as _config
from . import document, log, providers, templates

# Offene Panels (für Diagnose und Tests)
INSTANCES = []

MARGIN = 6
ROW = 26
GAP = 4

OUTPUT_LABELS = {
    "writer": [
        ("replace", "Auswahl ersetzen"),
        ("insert", "Nach der Auswahl einfügen"),
        ("comment", "Als Kommentar"),
        ("track", "Ersetzen als nachverfolgte Änderung"),
    ],
    "calc": [
        ("replace", "In die Auswahl schreiben"),
        ("insert", "Rechts neben die Auswahl schreiben"),
        ("comment", "Als Kommentar an der Zelle"),
        ("track", "In die Auswahl schreiben (nachverfolgt)"),
    ],
}


class _Callback(unohelper.Base, XCallback):
    def __init__(self, fn):
        self.fn = fn

    def notify(self, _data):
        try:
            self.fn()
        except Exception:
            log.get().exception("Fehler im UI-Callback")


class _Listener(unohelper.Base, XActionListener, XItemListener, XKeyListener, XWindowListener):
    """Leitet UNO-Ereignisse an Python-Funktionen weiter."""

    def __init__(self, on_action=None, on_item=None, on_key=None, on_resize=None):
        self.on_action, self.on_item, self.on_key, self.on_resize = on_action, on_item, on_key, on_resize

    def _safe(self, fn, *args):
        if fn is None:
            return
        try:
            fn(*args)
        except Exception:
            log.get().exception("Fehler im Ereignis")

    # XActionListener
    def actionPerformed(self, ev):
        self._safe(self.on_action, ev.ActionCommand)

    # XItemListener
    def itemStateChanged(self, ev):
        self._safe(self.on_item, ev)

    # XKeyListener
    def keyPressed(self, ev):
        self._safe(self.on_key, ev)

    def keyReleased(self, ev):
        pass

    # XWindowListener
    def windowResized(self, ev):
        self._safe(self.on_resize)

    def windowMoved(self, ev):
        pass

    def windowShown(self, ev):
        self._safe(self.on_resize)

    def windowHidden(self, ev):
        pass

    def disposing(self, ev):
        pass


class KIPanel(unohelper.Base, XUIElement, XToolPanel, XSidebarPanel, XComponent):
    """UNO-Objekt, das die Sidebar anfordert."""

    def __init__(self, ctx, frame, parent_window, url):
        self.ctx = ctx
        self.Frame = frame
        self.ResourceURL = url
        self.Type = TOOLPANEL
        self.parent = parent_window
        self.ui = ChatUI(ctx, frame, parent_window)
        self.Window = self.ui.container

    # XUIElement
    def getRealInterface(self):
        return self

    # XToolPanel
    def createAccessible(self, parent_accessible):
        return self.Window.getAccessibleContext() if hasattr(self.Window, "getAccessibleContext") else None

    # XSidebarPanel
    def getHeightForWidth(self, width):
        size = uno.createUnoStruct("com.sun.star.ui.LayoutSize")
        size.Minimum = self.ui.min_height()
        size.Maximum = -1
        size.Preferred = max(size.Minimum, 640)
        return size

    def getMinimalWidth(self):
        return 240

    # XComponent
    def dispose(self):
        self.ui.dispose()

    def addEventListener(self, listener):
        pass

    def removeEventListener(self, listener):
        pass


class ChatUI:
    def __init__(self, ctx, frame, parent_window):
        self.ctx = ctx
        self.smgr = ctx.ServiceManager
        self.frame = frame
        self.parent = parent_window
        self.state = _app.get(ctx)
        self.cfg = self.state.config
        self.history = []
        self.last_context_sent = None
        self.last_answer = ""
        self.last_ctx = None
        self.transcript = ""
        self.current = ""
        self.busy = False
        self.cancel_event = None
        self._lock = threading.Lock()
        self._pending = []
        self._flush_scheduled = False
        self.quick = []           # Vorlagen auf den Schnellknöpfen
        self.more = []            # Vorlagen in der Liste
        self.provider_ids = []
        self.async_cb = self.smgr.createInstanceWithContext("com.sun.star.awt.AsyncCallback", ctx)
        self.app_name = document.detect_app(self._model()) or "writer"
        self.controls = {}
        self.listener = _Listener(on_action=self.on_action, on_key=self.on_key,
                                  on_resize=self.layout)
        self._build()
        self.reload()
        self.state.listeners.append(self.reload)
        INSTANCES.append(self)
        self.parent.addWindowListener(self.listener)
        self.layout()
        self._append_info("Willkommen! Text markieren, dann eine Schnellaktion wählen oder "
                          "eine Frage eingeben. Senden mit ⌘/Strg+Eingabe.")

    # --- Aufbau ----------------------------------------------------------
    def _model(self):
        try:
            return self.frame.getController().getModel()
        except Exception:
            return None

    def _build(self):
        toolkit = self.smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        cmodel = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControlContainerModel", self.ctx)
        self.container = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControlContainer", self.ctx)
        self.container.setModel(cmodel)
        self.container.createPeer(toolkit, self.parent)
        self.container.setVisible(True)

        add = self._add
        add("ListBox", "provider", Dropdown=True, HelpText="KI-Anbieter")
        add("ComboBox", "model", Dropdown=True, HelpText="Modell (auswählen oder eintippen)")
        for i in range(4):
            add("Button", "quick%d" % i, Label="", action="quick%d" % i)
        add("ListBox", "template", Dropdown=True, HelpText="Weitere Vorlagen")
        add("Button", "runtpl", Label="Ausführen", action="runtpl")
        add("FixedText", "ctxlabel", Label="Kontext:", VerticalAlign=_valign())
        add("ListBox", "ctxmode", Dropdown=True, HelpText="Welcher Dokumentinhalt mitgeschickt wird")
        add("Edit", "chat", MultiLine=True, ReadOnly=True, VScroll=True, HelpText="Verlauf")
        add("Edit", "input", MultiLine=True, VScroll=True,
            HelpText="Frage oder Anweisung. Senden mit ⌘/Strg+Eingabe")
        add("Button", "send", Label="Senden", action="send", DefaultButton=True)
        add("Button", "stop", Label="Stopp", action="stop", Enabled=False)
        add("Button", "clear", Label="Neuer Chat", action="clear")
        add("ListBox", "outmode", Dropdown=True, HelpText="Wie die Antwort übernommen wird")
        add("Button", "apply", Label="Übernehmen", action="apply", Enabled=False)
        add("FixedText", "status", Label="", MultiLine=True)
        add("Button", "settings", Label="Einstellungen …", action="settings")

        self._prov_listener = _Listener(on_item=lambda ev: self.on_provider_changed())
        self._model_listener = _Listener(on_item=lambda ev: self._remember_model())
        self.controls["provider"].addItemListener(self._prov_listener)
        self.controls["model"].addItemListener(self._model_listener)
        self.controls["input"].addKeyListener(self.listener)

        ctx_labels = [label for _k, label in _config.CONTEXT_MODES]
        self.controls["ctxmode"].getModel().StringItemList = tuple(ctx_labels)
        keys = [k for k, _l in _config.CONTEXT_MODES]
        mode = self.cfg.get("context_mode")
        self.controls["ctxmode"].getModel().SelectedItems = (keys.index(mode) if mode in keys else 0,)
        out = OUTPUT_LABELS[self.app_name]
        self.controls["outmode"].getModel().StringItemList = tuple(l for _k, l in out)
        self._set_output_mode(self.cfg.get("output_mode"))

    def _add(self, kind, name, action=None, **props):
        model = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControl%sModel" % kind, self.ctx)
        for key, value in props.items():
            setattr(model, key, value)
        ctrl = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControl%s" % kind, self.ctx)
        ctrl.setModel(model)
        self.container.addControl(name, ctrl)
        if action:
            ctrl.setActionCommand(action)
            ctrl.addActionListener(self.listener)
        self.controls[name] = ctrl
        return ctrl

    def min_height(self):
        return MARGIN * 2 + ROW * 8 + GAP * 8 + 120 + 56

    def layout(self):
        try:
            size = self.parent.getPosSize()
        except Exception:
            return
        w, h = size.Width, size.Height
        if w <= 0 or h <= 0:
            return
        self.container.setPosSize(0, 0, w, h, 15)
        inner = w - 2 * MARGIN
        half = (inner - GAP) // 2
        y = MARGIN
        pos = lambda name, x, yy, ww, hh: self.controls[name].setPosSize(x, yy, max(ww, 10), max(hh, 10), 15)
        pos("provider", MARGIN, y, half, ROW)
        pos("model", MARGIN + half + GAP, y, inner - half - GAP, ROW)
        y += ROW + GAP
        for i in range(4):
            col, row = i % 2, i // 2
            pos("quick%d" % i, MARGIN + col * (half + GAP), y + row * (ROW + GAP),
                half if col == 0 else inner - half - GAP, ROW)
        y += 2 * (ROW + GAP)
        btn = 90
        pos("template", MARGIN, y, inner - btn - GAP, ROW)
        pos("runtpl", MARGIN + inner - btn, y, btn, ROW)
        y += ROW + GAP
        lab = 60
        pos("ctxlabel", MARGIN, y, lab, ROW)
        pos("ctxmode", MARGIN + lab, y, inner - lab, ROW)
        y += ROW + GAP
        bottom = MARGIN + (ROW + 14) + GAP + ROW + GAP + ROW + GAP + ROW + GAP + 64
        chat_h = max(h - y - bottom, 80)
        pos("chat", MARGIN, y, inner, chat_h)
        y += chat_h + GAP
        pos("input", MARGIN, y, inner, 64)
        y += 64 + GAP
        third = (inner - 2 * GAP) // 3
        pos("send", MARGIN, y, third, ROW)
        pos("stop", MARGIN + third + GAP, y, third, ROW)
        pos("clear", MARGIN + 2 * (third + GAP), y, inner - 2 * (third + GAP), ROW)
        y += ROW + GAP
        btn = 100
        pos("outmode", MARGIN, y, inner - btn - GAP, ROW)
        pos("apply", MARGIN + inner - btn, y, btn, ROW)
        y += ROW + GAP
        btn = 120
        pos("status", MARGIN, y, inner - btn - GAP, ROW + 14)
        pos("settings", MARGIN + inner - btn, y, btn, ROW)
        # Nach Größenänderung ans Ende des Verlaufs scrollen
        if self.transcript or self.current:
            self._render()

    # --- Daten laden -----------------------------------------------------
    def reload(self):
        provs = self.cfg.providers()
        self.provider_ids = [p["id"] for p in provs]
        names = []
        for p in provs:
            mark = "" if (not providers.requires_key(p) or self.state.keys.has(p["id"])) else "  (kein Schlüssel)"
            names.append(p["name"] + mark)
        pmodel = self.controls["provider"].getModel()
        pmodel.StringItemList = tuple(names)
        active = self.cfg.get("active_provider")
        idx = self.provider_ids.index(active) if active in self.provider_ids else 0
        pmodel.SelectedItems = (idx,)
        self._load_models(provs[idx])

        tpls = templates.for_app(self.cfg.templates(), self.app_name)
        self.quick = tpls[:4]
        self.more = tpls
        for i in range(4):
            m = self.controls["quick%d" % i].getModel()
            if i < len(self.quick):
                m.Label = self.quick[i]["name"]
                m.Enabled = True
                m.HelpText = self.quick[i]["prompt"][:300]
            else:
                m.Label = "–"
                m.Enabled = False
        tm = self.controls["template"].getModel()
        tm.StringItemList = tuple(t["name"] for t in self.more)
        if self.more:
            tm.SelectedItems = (0,)

    def _load_models(self, prov):
        cm = self.controls["model"].getModel()
        models = list(prov.get("models") or [])
        if prov.get("model") and prov["model"] not in models:
            models.insert(0, prov["model"])
        cm.StringItemList = tuple(models)
        cm.Text = prov.get("model") or (models[0] if models else "")

    def _current_provider(self):
        sel = self.controls["provider"].getModel().SelectedItems
        idx = sel[0] if sel else 0
        return self.cfg.provider(self.provider_ids[idx])

    def _current_model(self):
        return (self.controls["model"].getModel().Text or "").strip()

    def _context_mode(self):
        sel = self.controls["ctxmode"].getModel().SelectedItems
        return _config.CONTEXT_MODES[sel[0] if sel else 0][0]

    def _output_mode(self):
        sel = self.controls["outmode"].getModel().SelectedItems
        return OUTPUT_LABELS[self.app_name][sel[0] if sel else 0][0]

    def _set_output_mode(self, mode):
        keys = [k for k, _l in OUTPUT_LABELS[self.app_name]]
        if mode in keys:
            self.controls["outmode"].getModel().SelectedItems = (keys.index(mode),)

    # --- Ereignisse ------------------------------------------------------
    def on_provider_changed(self):
        prov = self._current_provider()
        self.cfg.set("active_provider", prov["id"])
        self._load_models(prov)
        self._save_quietly()
        if providers.requires_key(prov) and not self.state.keys.has(prov["id"]):
            self._status("Für %s ist noch kein Schlüssel hinterlegt (Einstellungen)." % prov["name"])
        else:
            self._status("")

    def _remember_model(self):
        prov = self._current_provider()
        model = self._current_model()
        if model and model != prov.get("model"):
            self.cfg.update_provider(prov["id"], model=model)
            self._save_quietly()

    def _save_quietly(self):
        try:
            self.cfg.save()
        except OSError:
            log.get().exception("Konfiguration nicht gespeichert")

    def on_key(self, ev):
        if ev.KeyCode == RETURN and (ev.Modifiers & MOD1):
            self.on_action("send")

    def on_action(self, cmd):
        if cmd == "send":
            text = (self.controls["input"].getModel().Text or "").strip()
            if not text:
                self._status("Bitte eine Frage oder Anweisung eingeben.")
                return
            self.start_request(text, None)
        elif cmd.startswith("quick"):
            i = int(cmd[5:])
            if i < len(self.quick):
                self.start_request((self.controls["input"].getModel().Text or "").strip(), self.quick[i])
        elif cmd == "runtpl":
            sel = self.controls["template"].getModel().SelectedItems
            if sel and sel[0] < len(self.more):
                self.start_request((self.controls["input"].getModel().Text or "").strip(), self.more[sel[0]])
        elif cmd == "stop":
            if self.cancel_event:
                self.cancel_event.set()
                self._status("Wird abgebrochen …")
        elif cmd == "clear":
            if self.busy:
                return
            self.history = []
            self.last_context_sent = None
            self.transcript = ""
            self.current = ""
            self.last_answer = ""
            self.last_ctx = None
            self._render()
            self._enable_apply(False)
            self._status("Neuer Chat.")
        elif cmd == "apply":
            self.apply_answer()
        elif cmd == "settings":
            from . import settings_dialog
            settings_dialog.show(self.ctx, self.state, self.frame.getContainerWindow())

    # --- Anfrage ---------------------------------------------------------
    def start_request(self, user_text, template):
        if self.busy:
            self._status("Bitte warten, eine Anfrage läuft noch.")
            return
        prov = self._current_provider()
        model_name = self._current_model()
        self._remember_model()
        api_key = self.state.keys.get(prov["id"])
        try:
            providers.check_ready(prov, api_key, model_name)
        except providers.ProviderError as exc:
            self._status(str(exc))
            self._append_info("⚠ " + str(exc))
            return
        mode = self._context_mode()
        try:
            ctx_obj = document.capture(self._model(), mode, int(self.cfg.get("max_context_chars") or 0))
        except document.DocError as exc:
            self._status(str(exc))
            return
        except Exception as exc:
            log.get().exception("Kontext lesen")
            self._status("Dokument konnte nicht gelesen werden: %s" % exc)
            return

        if template is not None:
            content = templates.render(template["prompt"], ctx_obj.text, user_text)
            shown = "▶ %s%s" % (template["name"], (" – " + user_text) if user_text else "")
            self._set_output_mode(template.get("output"))
        else:
            content = user_text
            shown = user_text
            if ctx_obj.text and ctx_obj.text != self.last_context_sent:
                content = "%s\n\n<dokument>\n%s\n</dokument>" % (user_text, ctx_obj.text)
        if ctx_obj.text:
            self.last_context_sent = ctx_obj.text
        if ctx_obj.truncated:
            self._append_info("⚠ Der Kontext wurde auf %s Zeichen gekürzt (Einstellung "
                              "‚Max. Kontext‘)." % document._fmt(len(ctx_obj.text)))

        turns = int(self.cfg.get("history_turns") or 0)
        hist = self.history[-2 * turns:] if turns > 0 else []
        messages = hist + [{"role": "user", "content": content}]
        system = self.cfg.get("system_prompt") or ""
        settings = {
            "max_output_tokens": self.cfg.get("max_output_tokens"),
            "anthropic_fallbacks": self.cfg.get("anthropic_fallbacks"),
        }

        self.transcript += "Sie: %s\n[Kontext: %s]\n\n%s · %s:\n" % (
            shown, ctx_obj.describe(), prov["name"], model_name)
        self.current = ""
        self._render()
        self.controls["input"].getModel().Text = ""
        self._set_busy(True)
        self._status("Anfrage an %s läuft …" % prov["name"])
        self.cancel_event = threading.Event()
        cancel = self.cancel_event

        def worker():
            error = None
            answer = ""
            try:
                answer = providers.chat(prov, api_key, model_name, messages, system,
                                        on_delta=self._on_delta, cancel_event=cancel,
                                        settings=settings)
            except providers.Cancelled:
                error = "abgebrochen"
            except Exception as exc:  # Netzwerk, HTTP, Anbieter
                error = str(exc) or exc.__class__.__name__
                log.get().error("Anfrage fehlgeschlagen: %s\n%s", error, traceback.format_exc())
            self._post(lambda: self._finish(content, answer, error, ctx_obj))

        threading.Thread(target=worker, name="ki-sidebar-request", daemon=True).start()

    def _on_delta(self, text):
        with self._lock:
            self._pending.append(text)
            if self._flush_scheduled:
                return
            self._flush_scheduled = True
        self._post(self._flush)

    def _flush(self):
        with self._lock:
            chunk = "".join(self._pending)
            self._pending = []
            self._flush_scheduled = False
        if chunk:
            self.current += chunk
            self._render()

    def _finish(self, content, answer, error, ctx_obj):
        self._flush()
        if error:
            if self.current:
                self.current += "\n"
            self.current += "⚠ %s" % (error if error != "abgebrochen" else "Abgebrochen.")
            self._status("Abgebrochen." if error == "abgebrochen" else "Fehler – Details im Verlauf.")
            if answer:
                self.last_answer = answer
        else:
            self.current = answer or self.current
            self.history.append({"role": "user", "content": content})
            self.history.append({"role": "assistant", "content": answer})
            self.last_answer = answer
            self.last_ctx = ctx_obj
            self._status("Fertig. Mit ‚Übernehmen‘ ins Dokument schreiben.")
        self.transcript += self.current + "\n\n────────\n\n"
        self.current = ""
        self._render()
        self._set_busy(False)
        self._enable_apply(bool(self.last_answer and self.last_ctx is not None and not error))

    def apply_answer(self):
        if not self.last_answer or self.last_ctx is None:
            return
        mode = self._output_mode()
        try:
            document.apply(self.last_ctx, self.last_answer, mode, self.cfg.get("comment_author"))
            self._status("Übernommen: %s." % dict(OUTPUT_LABELS[self.app_name])[mode])
        except document.DocError as exc:
            self._status(str(exc))
        except Exception as exc:
            log.get().exception("Übernehmen")
            self._status("Übernehmen fehlgeschlagen: %s" % exc)

    # --- Anzeige ---------------------------------------------------------
    def _post(self, fn):
        try:
            self.async_cb.addCallback(_Callback(fn), None)
        except Exception:
            log.get().exception("AsyncCallback")

    def _render(self):
        text = self.transcript + self.current
        chat = self.controls["chat"]
        chat.getModel().Text = text
        sel = uno.createUnoStruct("com.sun.star.awt.Selection")
        sel.Min = sel.Max = len(text)
        try:
            chat.setSelection(sel)
        except Exception:
            pass

    def _append_info(self, text):
        self.transcript += "ℹ %s\n\n" % text
        self._render()

    def _status(self, text):
        self.controls["status"].getModel().Label = text

    def _set_busy(self, busy):
        self.busy = busy
        for name in ("send", "runtpl", "clear") + tuple("quick%d" % i for i in range(len(self.quick))):
            self.controls[name].getModel().Enabled = not busy
        self.controls["stop"].getModel().Enabled = busy
        if busy:
            self._enable_apply(False)

    def _enable_apply(self, on):
        self.controls["apply"].getModel().Enabled = bool(on)

    def dispose(self):
        try:
            if self.cancel_event:
                self.cancel_event.set()
            if self in INSTANCES:
                INSTANCES.remove(self)
            if self.reload in self.state.listeners:
                self.state.listeners.remove(self.reload)
            self.parent.removeWindowListener(self.listener)
        except Exception:
            pass
        try:
            self.container.dispose()
        except Exception:
            pass


def _valign():
    from com.sun.star.style.VerticalAlignment import MIDDLE
    return MIDDLE
