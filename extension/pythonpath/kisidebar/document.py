"""Zugriff auf Writer- und Calc-Dokumente über UNO.

``capture(model, mode, max_chars)`` liest den Kontext (Auswahl oder ganzes
Dokument) und merkt sich, worauf er sich bezieht. ``apply(ctx_obj, text,
output_mode, author)`` schreibt eine Antwort zurück: ersetzen, einfügen,
als Kommentar oder als nachverfolgte Änderung.
"""

import re

import uno
from com.sun.star.awt.FontWeight import BOLD, NORMAL
from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK

from . import markdown


class DocError(Exception):
    pass


def detect_app(model):
    try:
        if model.supportsService("com.sun.star.text.TextDocument"):
            return "writer"
        if model.supportsService("com.sun.star.sheet.SpreadsheetDocument"):
            return "calc"
    except Exception:
        pass
    return None


class Context:
    """Ergebnis von ``capture``: Text + Bezug im Dokument."""

    def __init__(self, app, model):
        self.app = app
        self.model = model
        self.text = ""
        self.source = "none"     # selection | document | none
        self.truncated = False
        self.total_chars = 0
        self.ranges = []          # Writer: XTextRange; Calc: Zellbereich (Kontext)
        self.target = None        # Calc: ausgewählte Zelle(n) = Ziel beim Übernehmen
        self.label = "kein Dokumentinhalt"

    def describe(self):
        if self.source == "none":
            return "ohne Dokumentinhalt"
        what = "Auswahl" if self.source == "selection" else (
            "ganzes Dokument" if self.app == "writer" else "benutzter Bereich der Tabelle")
        info = "%s, %s Zeichen" % (what, _fmt(len(self.text)))
        if self.app == "calc" and self.ranges:
            info = "%s %s, %s Zeichen" % (what, _range_name(self.ranges[0]), _fmt(len(self.text)))
        if self.truncated:
            info += " – GEKÜRZT von %s Zeichen" % _fmt(self.total_chars)
        return info


def _fmt(n):
    return "{:,}".format(n).replace(",", ".")


def capture(model, mode="auto", max_chars=200000):
    app = detect_app(model)
    ctx = Context(app, model)
    if mode == "none" or app is None:
        return ctx
    if app == "writer":
        _capture_writer(ctx, mode)
    else:
        _capture_calc(ctx, mode)
    ctx.total_chars = len(ctx.text)
    if max_chars and len(ctx.text) > max_chars:
        ctx.text = ctx.text[:max_chars]
        ctx.truncated = True
    return ctx


# --- Writer --------------------------------------------------------------

def _writer_selection(model):
    """Liefert die Markierung als Textcursor (Liste mit 0 oder 1 Eintrag).

    Bewusst wird der View-Cursor verwendet und nicht ``getCurrentSelection()``:
    Die dort gelieferten SwXTextRange-Objekte setzen intern eine Marke, an der
    das Einfügen eines Bereichskommentars anschließend scheitert
    („no SwTextAttr inserted“). Bei Mehrfachauswahl zählt nur der aktive
    Bereich."""
    try:
        vc = model.getCurrentController().getViewCursor()
        if not vc.getString():
            return []
        return [vc.getText().createTextCursorByRange(vc)]
    except Exception:
        return []


def _capture_writer(ctx, mode):
    model = ctx.model
    if mode in ("auto", "selection"):
        ranges = _writer_selection(model)
        if ranges:
            ctx.ranges = ranges
            ctx.source = "selection"
            ctx.text = "\n\n".join(r.getString() for r in ranges)
            return
        if mode == "selection":
            raise DocError("Es ist kein Text markiert.")
    ctx.source = "document"
    ctx.text = model.getText().getString()
    ctx.ranges = []


def _view_cursor(model):
    return model.getCurrentController().getViewCursor()


def _write_markdown(text_obj, cursor, content):
    """Fügt ``content`` an ``cursor`` ein; Absätze, Fettdruck und
    Aufzählungen aus Markdown werden übernommen."""
    blocks = markdown.parse(content)
    for i, runs in enumerate(blocks):
        if i:
            text_obj.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
        for run_text, bold in runs:
            if not run_text:
                continue
            text_obj.insertString(cursor, run_text, True)  # Cursor umfasst neuen Text
            try:
                cursor.setPropertyValue("CharWeight", BOLD if bold else NORMAL)
            except Exception:
                pass
            cursor.collapseToEnd()


def _apply_writer(ctx, answer, mode, author):
    model = ctx.model
    has_sel = ctx.source == "selection" and ctx.ranges
    if mode in ("replace", "track"):
        if not has_sel:
            raise DocError("Ersetzen ist nur möglich, wenn die Anfrage mit markiertem "
                           "Text gestellt wurde. Bitte Text markieren und neu anfragen "
                           "oder ‚Nach der Auswahl einfügen‘ wählen.")
        rng = ctx.ranges[0]
        text_obj = rng.getText()
        old = model.RecordChanges
        if mode == "track":
            model.RecordChanges = True
        try:
            cursor = text_obj.createTextCursorByRange(rng)
            # Formatierung des ersten Zeichens als Basis übernehmen
            text_obj.insertString(cursor, "", True)
            _write_markdown(text_obj, cursor, answer)
        finally:
            if mode == "track":
                model.RecordChanges = old
        return
    if mode == "insert":
        if has_sel:
            anchor = ctx.ranges[-1].getEnd()
        else:
            anchor = _view_cursor(model).getEnd()
        text_obj = anchor.getText()
        cursor = text_obj.createTextCursorByRange(anchor)
        text_obj.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
        _write_markdown(text_obj, cursor, answer)
        return
    if mode == "comment":
        ann = model.createInstance("com.sun.star.text.textfield.Annotation")
        ann.Author = author or "KI-Assistent"
        ann.Content = markdown.to_plain(answer)
        try:
            ann.DateTimeValue = _now()
        except Exception:
            pass
        if has_sel:
            rng = ctx.ranges[0]
            before = _count_annotations(model)
            try:
                # Bereichskommentar: der markierte Text bleibt erhalten
                rng.getText().insertTextContent(rng, ann, True)
            except Exception:
                # z. B. Auswahl in nachverfolgter Löschung: Kommentar am Anfang setzen
                if _count_annotations(model) == before:
                    ann2 = model.createInstance("com.sun.star.text.textfield.Annotation")
                    ann2.Author, ann2.Content = ann.Author, ann.Content
                    rng.getText().insertTextContent(rng.getStart(), ann2, False)
        else:
            vc = _view_cursor(model)
            vc.getText().insertTextContent(vc.getStart(), ann, False)
        return
    raise DocError("Unbekannte Übernahmeart: %s" % mode)


def _count_annotations(model):
    n = 0
    enum = model.getTextFields().createEnumeration()
    while enum.hasMoreElements():
        if enum.nextElement().supportsService("com.sun.star.text.textfield.Annotation"):
            n += 1
    return n


def _now():
    import datetime
    now = datetime.datetime.now()
    dt = uno.createUnoStruct("com.sun.star.util.DateTime")
    dt.Year, dt.Month, dt.Day = now.year, now.month, now.day
    dt.Hours, dt.Minutes, dt.Seconds = now.hour, now.minute, now.second
    return dt


# --- Calc ----------------------------------------------------------------

MAX_CELLS = 20000


def _calc_selection(model):
    try:
        sel = model.getCurrentSelection()
    except Exception:
        return None
    if sel is None:
        return None
    try:
        if sel.supportsService("com.sun.star.sheet.SheetCellRanges"):
            return sel.getByIndex(0) if sel.getCount() else None
        if sel.supportsService("com.sun.star.sheet.SheetCellRange") or \
                sel.supportsService("com.sun.star.sheet.SheetCell"):
            return sel
    except Exception:
        pass
    return None


def _range_name(rng):
    try:
        return rng.AbsoluteName.replace("$", "")
    except Exception:
        return ""


def _range_text(rng):
    addr = rng.getRangeAddress()
    rows = addr.EndRow - addr.StartRow + 1
    cols = addr.EndColumn - addr.StartColumn + 1
    if rows * cols > MAX_CELLS:
        raise DocError("Der Bereich ist zu groß (%s Zellen, maximal %s)." % (
            _fmt(rows * cols), _fmt(MAX_CELLS)))
    lines = []
    for r in range(rows):
        vals = []
        for c in range(cols):
            vals.append(rng.getCellByPosition(c, r).getString().replace("\t", " ").replace("\n", " "))
        lines.append("\t".join(vals).rstrip("\t"))
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def _used_area(sheet):
    cur = sheet.createCursor()
    cur.gotoStartOfUsedArea(False)
    cur.gotoEndOfUsedArea(True)
    a = cur.getRangeAddress()
    return sheet.getCellRangeByPosition(a.StartColumn, a.StartRow, a.EndColumn, a.EndRow)


def _capture_calc(ctx, mode):
    model = ctx.model
    rng = _calc_selection(model)
    ctx.target = rng
    if mode in ("auto", "selection") and rng is not None:
        addr = rng.getRangeAddress()
        single = addr.StartRow == addr.EndRow and addr.StartColumn == addr.EndColumn
        text = _range_text(rng)
        if mode == "selection" or not single or text.strip():
            ctx.ranges = [rng]
            ctx.source = "selection"
            ctx.text = _with_address(rng, text)
            return
    if mode == "selection":
        raise DocError("Es sind keine Zellen markiert.")
    sheet = model.getCurrentController().getActiveSheet()
    area = _used_area(sheet)
    ctx.ranges = [area]
    ctx.source = "document"
    ctx.text = _with_address(area, _range_text(area))


def _with_address(rng, text):
    return "[Tabellenbereich %s]\n%s" % (_range_name(rng), text)


_MD_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def parse_grid(answer):
    """Wandelt eine Antwort in eine Zeilen/Spalten-Liste um.
    Erkennt Tabulator-Tabellen und Markdown-Tabellen; sonst eine Zelle."""
    text = answer.strip("\n")
    # Codeblöcke entfernen
    if text.startswith("```"):
        text = "\n".join(l for l in text.splitlines() if not l.strip().startswith("```"))
    lines = [l for l in text.splitlines() if not l.startswith("[Tabellenbereich")]
    if any("\t" in l for l in lines):
        return [l.split("\t") for l in lines]
    if len(lines) >= 2 and all(l.strip().startswith("|") for l in lines if l.strip()):
        grid = []
        for l in lines:
            if not l.strip() or _MD_TABLE_SEP.match(l):
                continue
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            grid.append(cells)
        return grid
    return [[markdown.to_plain(text)]]


_NUM = re.compile(r"^-?\d+([.,]\d+)?$")


def _set_cell(cell, value):
    value = value.strip()
    if value.startswith("="):
        cell.setFormula(value)
        try:
            if cell.getError():
                # Evtl. deutsche Funktionsnamen (SUMME statt SUM)
                cell.setPropertyValue("FormulaLocal", value)
        except Exception:
            pass
    elif _NUM.match(value):
        cell.setValue(float(value.replace(",", ".")))
    else:
        cell.setString(value)


def _write_grid(sheet, start_col, start_row, grid, check_empty=False):
    if check_empty:
        for r, row in enumerate(grid):
            for c, _v in enumerate(row):
                cell = sheet.getCellByPosition(start_col + c, start_row + r)
                if cell.getString() or cell.getFormula():
                    raise DocError("Zielzellen sind nicht leer (z. B. %s). Es wurde nichts "
                                   "überschrieben." % cell.AbsoluteName.replace("$", "").split(".")[-1])
    for r, row in enumerate(grid):
        for c, val in enumerate(row):
            _set_cell(sheet.getCellByPosition(start_col + c, start_row + r), val)


def _apply_calc(ctx, answer, mode, author):
    model = ctx.model
    rng = ctx.target or (ctx.ranges[0] if ctx.ranges else None) or _calc_selection(model)
    if rng is None:
        raise DocError("Bitte eine Zelle auswählen.")
    addr = rng.getRangeAddress()
    sheet = model.getSheets().getByIndex(addr.Sheet)
    if mode == "comment":
        cell = sheet.getCellByPosition(addr.StartColumn, addr.StartRow)
        cell_addr = cell.getCellAddress()
        annotations = sheet.getAnnotations()
        if cell.getAnnotation().getString():
            raise DocError("Die Zelle hat bereits einen Kommentar. Bitte eine andere Zelle wählen.")
        prefix = (author + ": ") if author else ""
        annotations.insertNew(cell_addr, prefix + markdown.to_plain(answer))
        return
    grid = parse_grid(answer)
    if mode in ("replace", "track"):
        old = model.RecordChanges
        if mode == "track":
            model.RecordChanges = True
        try:
            _write_grid(sheet, addr.StartColumn, addr.StartRow, grid)
        finally:
            if mode == "track":
                model.RecordChanges = old
        return
    if mode == "insert":
        _write_grid(sheet, addr.EndColumn + 1, addr.StartRow, grid, check_empty=True)
        return
    raise DocError("Unbekannte Übernahmeart: %s" % mode)


# --- gemeinsam -------------------------------------------------------------

def apply(ctx, answer, mode, author="KI-Assistent"):
    if not answer or not answer.strip():
        raise DocError("Es gibt keine Antwort zum Übernehmen.")
    model = ctx.model
    undo = None
    try:
        undo = model.getUndoManager()
        undo.enterUndoContext("KI-Assistent")
    except Exception:
        undo = None
    try:
        if ctx.app == "writer":
            _apply_writer(ctx, answer, mode, author)
        elif ctx.app == "calc":
            _apply_calc(ctx, answer, mode, author)
        else:
            raise DocError("Dieser Dokumenttyp wird nicht unterstützt.")
    finally:
        if undo is not None:
            try:
                undo.leaveUndoContext()
            except Exception:
                pass
