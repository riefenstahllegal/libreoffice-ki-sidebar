from kisidebar import settings_dialog, app, panel
st = app.get(CTX)
d = settings_dialog.SettingsDialog(CTX, st, None)
out = []
ids = [p["id"] for p in d.provs]
d._m("prov").SelectedItems = (ids.index("eigener1"),); d._prov_changed()
d._fetch(); out.append("fetch: " + d._m("status").Label + " models=" + repr(d._m("models").Text))
d._test(); out.append("test: " + d._m("status").Label)
d._m("prov").SelectedItems = (ids.index("openrouter"),); d._prov_changed()
d._m("key").Text = "sk-or-v1-abc"; d._key_save(); out.append("key: " + d._m("status").Label + " | " + d._m("keyinfo").Label)
d._m("key").Text = 'bad"key'; d._key_save(); out.append("badkey: " + d._m("status").Label)
d._m("url").Text = "https://openrouter.ai/api/v1/"
d._page(2); d._tpl_new(); d._m("tname").Text = "Meine Vorlage"; d._m("tprompt").Text = "Mach was mit {text}"; d._commit_tpl()
d._page(3); d._m("hist").Text = "abc"
d._commit_prov(); d._commit_tpl(); d.save(); d.dlg.dispose()
cfg = st.config
out.append("overrides=%r" % cfg.get("providers"))
out.append("templates=%r" % [t["name"] for t in cfg.templates()][-2:])
out.append("hist=%r" % cfg.get("history_turns"))
ui = panel.INSTANCES[-1]
out.append("panel providers=%r" % list(ui.controls["provider"].getModel().StringItemList))
out.append("panel templates=%r" % list(ui.controls["template"].getModel().StringItemList)[-2:])
out.append("CHAT0=" + repr(ui.controls["chat"].getModel().Text[:60]))
assert d is not None
assert "2 Modelle" in out[0], out[0]
assert out[1].startswith("test: ✓"), out[1]
assert "gespeichert" in out[2], out[2]
assert "nicht gespeichert" in out[3], out[3]
assert cfg.get("providers")["openrouter"] == {"base_url": "https://openrouter.ai/api/v1/"}
assert cfg.get("history_turns") == 10
assert "Meine Vorlage" in ui.controls["template"].getModel().StringItemList
assert "OpenRouter" in ui.controls["provider"].getModel().StringItemList
RESULT = "\n".join(out)
