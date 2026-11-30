"""Öffnet ein Writer- oder Calc-Dokument mit Testinhalt und zeigt die KI-Sidebar."""
import sys
import time

from lo_common import connect

ctx = connect()
desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
kind = sys.argv[1]
if kind == "writer":
    doc = desktop.loadComponentFromURL("private:factory/swriter", "_default", 0, ())
    doc.getText().setString("Der Mieter zahlt die Miete monatlich. Die Zahlung erfolgt bis "
                            "zum dritten Werktag.\nZweiter Absatz zum Testen.")
else:
    doc = desktop.loadComponentFromURL("private:factory/scalc", "_default", 0, ())
    sheet = doc.getSheets().getByIndex(0)
    for r, row in enumerate([("Name", "Betrag"), ("müller ", 10), ("SCHMIDT", 20)]):
        for c, v in enumerate(row):
            cell = sheet.getCellByPosition(c, r)
            cell.setValue(v) if isinstance(v, int) else cell.setString(v)
sb = doc.getCurrentController().getSidebar()
sb.setVisible(True)
deck = sb.getDecks().getByName("KISidebarDeck")
deck.activate(True)
time.sleep(3)
assert deck.isActive(), "Deck nicht aktiv"
print("ok", kind)
