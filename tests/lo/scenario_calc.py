import time
from kisidebar import panel


def wait(ui, t=20):
    end = time.time() + t
    while ui.busy and time.time() < end:
        time.sleep(0.1)
    time.sleep(0.3)


ui = [i for i in panel.INSTANCES if i.app_name == "calc"][-1]
doc = ui._model()
sheet = doc.getSheets().getByIndex(0)
ctrl = doc.getCurrentController()
out = []

ctrl.select(sheet.getCellRangeByName("A1:B3"))
ui.on_action("quick2"); wait(ui)       # Daten erklären -> Kommentar
ui.apply_answer()
assert sheet.getAnnotations().getCount() == 1
out.append("comment ok")

ctrl.select(sheet.getCellRangeByName("B4"))
ui.controls["input"].getModel().Text = "Summe der Beträge"
ui.on_action("quick3"); wait(ui)       # Formel vorschlagen -> in Auswahl
assert "[Tabellenbereich" in open(__import__("os").environ.get("FAKE_LOG", "/tmp/fake_requests.jsonl")).read().splitlines()[-1]
ui.apply_answer()
assert sheet.getCellRangeByName("B4").getFormula() == "=SUM(A1:A3)", sheet.getCellRangeByName("B4").getFormula()
ui._set_output_mode("insert"); ui.apply_answer()
assert sheet.getCellRangeByName("C4").getFormula() == "=SUM(A1:A3)"
ui.apply_answer()
assert "nicht leer" in ui.controls["status"].getModel().Label
out.append("formula ok")

ctrl.select(sheet.getCellRangeByName("A1:B3"))
names = [t["name"] for t in ui.more]
ui.controls["template"].getModel().SelectedItems = (names.index("Daten bereinigen"),)
ui.on_action("runtpl"); wait(ui)
ui._set_output_mode("track"); ui.apply_answer()
assert sheet.getCellRangeByName("A2").getString() == "Müller"
assert sheet.getCellRangeByName("B3").getValue() == 20.0
assert not doc.RecordChanges
out.append("replace ok")
RESULT = "\n".join(out)
