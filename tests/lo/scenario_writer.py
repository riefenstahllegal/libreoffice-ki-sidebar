import time
from kisidebar import panel


def wait(ui, t=20):
    end = time.time() + t
    while ui.busy and time.time() < end:
        time.sleep(0.1)
    time.sleep(0.3)


ui = [i for i in panel.INSTANCES if i.app_name == "writer"][-1]
doc = ui._model()
text = doc.getText()
out = []
assert "Willkommen" in ui.controls["chat"].getModel().Text

# 1. Umformulieren -> nachverfolgte Änderung
cur = text.createTextCursor(); cur.gotoStart(False); cur.gotoEndOfParagraph(True)
doc.getCurrentController().select(cur)
ui.on_action("quick1"); wait(ui)
assert ui.last_answer.startswith("Der Mieter"), ui.last_answer
assert ui._output_mode() == "track"
ui.apply_answer()
assert doc.getRedlines().getCount() >= 2, "keine nachverfolgten Änderungen"
assert not doc.RecordChanges, "Änderungsverfolgung wurde nicht zurückgesetzt"
out.append("track ok")

# 2. Klausel prüfen -> Kommentar über der Auswahl
doc.getText().setString("Klausel: Der Vermieter haftet nicht.")
cur = text.createTextCursor(); cur.gotoStart(False); cur.gotoEndOfParagraph(True)
doc.getCurrentController().select(cur)
ui.on_action("quick2"); wait(ui)
ui.apply_answer()
anns = []
enum = doc.getTextFields().createEnumeration()
while enum.hasMoreElements():
    f = enum.nextElement()
    if f.supportsService("com.sun.star.text.textfield.Annotation"):
        anns.append((f.Author, f.getAnchor().getString(), f.Content))
assert anns and anns[0][0] == "KI-Assistent", anns
assert anns[0][1].startswith("Klausel"), anns
assert "**" not in anns[0][2]
assert text.getString().startswith("Klausel: Der Vermieter haftet nicht.")
out.append("comment ok")

# 3. Freie Frage ohne Auswahl -> ganzes Dokument, Einfügen mit Fettdruck
vc = doc.getCurrentController().getViewCursor(); vc.gotoEnd(False)
ui.controls["input"].getModel().Text = "Worum geht es?"
ui.on_action("send"); wait(ui)
assert "ganzes Dokument" in ui.transcript
ui._set_output_mode("insert"); ui.apply_answer()
assert "• Punkt zwei" in text.getString()
bold = []
enum = text.createEnumeration()
while enum.hasMoreElements():
    par = enum.nextElement()
    if par.supportsService("com.sun.star.text.Paragraph"):
        pe = par.createEnumeration()
        while pe.hasMoreElements():
            portion = pe.nextElement()
            if portion.CharWeight > 100 and portion.getString().strip():
                bold.append(portion.getString())
assert "Mietzahlung" in bold, bold
out.append("insert ok")

# 4. Ersetzen ohne Auswahl wird verweigert
ui._set_output_mode("replace"); ui.apply_answer()
assert "nur möglich" in ui.controls["status"].getModel().Label
# 5. Rückgängig macht die letzte Übernahme in einem Schritt rückgängig
doc.getUndoManager().undo()
assert "• Punkt zwei" not in text.getString(), "Undo hat nicht gegriffen"
out.append("undo ok")

RESULT = "\n".join(out)
