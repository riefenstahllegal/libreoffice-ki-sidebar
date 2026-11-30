"""Prompt-Vorlagen (Schnellaktionen).

Platzhalter in Vorlagen:
  {text}      der Dokumentkontext (Auswahl oder ganzes Dokument)
  {eingabe}   der Text aus dem Eingabefeld der Sidebar (optional)

Fehlt ``{text}`` in einer Vorlage, wird der Kontext automatisch angehängt.

Felder einer Vorlage:
  id       eindeutige Kennung
  name     Beschriftung in der Sidebar
  apps     Liste aus "writer" und/oder "calc"
  output   vorgeschlagene Übernahmeart (replace, insert, comment, track)
  prompt   der eigentliche Prompt
"""

DEFAULT_TEMPLATES = [
    {
        "id": "zusammenfassen",
        "name": "Zusammenfassen",
        "apps": ["writer", "calc"],
        "output": "insert",
        "prompt": (
            "Fasse den folgenden Text prägnant zusammen. Nenne zuerst in einem Satz "
            "den Kern, dann die wichtigsten Punkte als kurze Aufzählung. Hebe Fristen, "
            "Beträge, Parteien und Pflichten hervor.\n\n{text}"
        ),
    },
    {
        "id": "umformulieren",
        "name": "Umformulieren",
        "apps": ["writer"],
        "output": "track",
        "prompt": (
            "Formuliere den folgenden Text klarer, präziser und stilistisch sauber, "
            "ohne den rechtlichen Gehalt zu verändern. Behalte die Sprache, "
            "Fachbegriffe und die Absatzstruktur bei. Gib nur den überarbeiteten "
            "Text aus.\n\n{text}"
        ),
    },
    {
        "id": "klausel_pruefen",
        "name": "Klausel prüfen",
        "apps": ["writer"],
        "output": "comment",
        "prompt": (
            "Prüfe die folgende Vertragsklausel aus anwaltlicher Sicht nach deutschem "
            "Recht. Gehe insbesondere ein auf: (1) Wirksamkeitsrisiken, auch nach "
            "AGB-Recht (§§ 305 ff. BGB), (2) Unklarheiten und Auslegungsspielräume, "
            "(3) einseitige Risikoverteilung, (4) fehlende Regelungen. Schließe mit "
            "einem konkreten Formulierungsvorschlag. Kennzeichne Unsicherheiten und "
            "erfinde keine Fundstellen.\n\n{text}"
        ),
    },
    {
        "id": "antwort_entwerfen",
        "name": "Antwort entwerfen",
        "apps": ["writer"],
        "output": "insert",
        "prompt": (
            "Entwirf eine sachliche, höfliche und präzise Antwort auf das folgende "
            "Schreiben. Gehe auf jeden Punkt ein, vermeide Zugeständnisse, die nicht "
            "ausdrücklich verlangt sind, und markiere offene Punkte mit [eckigen "
            "Klammern]. Zusätzliche Hinweise: {eingabe}\n\n{text}"
        ),
    },
    {
        "id": "korrektur",
        "name": "Korrektur lesen",
        "apps": ["writer"],
        "output": "track",
        "prompt": (
            "Korrigiere Rechtschreibung, Grammatik und Zeichensetzung im folgenden "
            "Text. Ändere sonst nichts an Inhalt und Stil. Gib nur den korrigierten "
            "Text aus.\n\n{text}"
        ),
    },
    {
        "id": "uebersetzen_en",
        "name": "Übersetzen (EN)",
        "apps": ["writer", "calc"],
        "output": "insert",
        "prompt": (
            "Übersetze den folgenden Text in juristisch präzises britisches Englisch. "
            "Gib nur die Übersetzung aus.\n\n{text}"
        ),
    },
    {
        "id": "tabelle_erklaeren",
        "name": "Daten erklären",
        "apps": ["calc"],
        "output": "comment",
        "prompt": (
            "Die folgenden Daten stammen aus einer Tabelle (tabulatorgetrennt, erste "
            "Zeile ggf. Überschriften). Erkläre kurz, was sie zeigen, und nenne "
            "Auffälligkeiten, Summen oder Ausreißer.\n\n{text}"
        ),
    },
    {
        "id": "formel_vorschlagen",
        "name": "Formel vorschlagen",
        "apps": ["calc"],
        "output": "replace",
        "prompt": (
            "Schlage eine LibreOffice-Calc-Formel vor für folgende Aufgabe: {eingabe}\n"
            "Nutze die Daten unten als Orientierung (tabulatorgetrennt; die erste "
            "Zeile nennt den Zellbereich). Verwende englische Funktionsnamen (z. B. SUM, IF, "
            "VLOOKUP) und Semikolons als Trennzeichen. Antworte ausschließlich mit der "
            "Formel, beginnend mit =, ohne Erklärung.\n\n{text}"
        ),
    },
    {
        "id": "tabelle_bereinigen",
        "name": "Daten bereinigen",
        "apps": ["calc"],
        "output": "replace",
        "prompt": (
            "Bereinige die folgenden Tabellendaten (einheitliche Schreibweisen, "
            "Leerzeichen, Datumsformate TT.MM.JJJJ). Gib ausschließlich die Tabelle "
            "zurück, tabulatorgetrennt, mit genau so vielen Zeilen und Spalten wie "
            "die Eingabe, ohne die Zeile mit der Bereichsangabe und ohne Erklärung.\n\n{text}"
        ),
    },
]


def for_app(templates, app):
    """Filtert Vorlagen für ``app`` ("writer" oder "calc")."""
    return [t for t in templates if not t.get("apps") or app in t.get("apps", [])]


def render(template_prompt, text, user_input=""):
    """Setzt Kontext und Eingabe in eine Vorlage ein."""
    prompt = template_prompt or ""
    user_input = (user_input or "").strip()
    has_text = "{text}" in prompt
    prompt = prompt.replace("{eingabe}", user_input or "(keine)")
    if has_text:
        prompt = prompt.replace("{text}", _wrap(text))
    elif text:
        prompt = prompt.rstrip() + "\n\n" + _wrap(text)
    return prompt


def _wrap(text):
    if not text:
        return "(kein Dokumenttext übergeben)"
    return "<dokument>\n%s\n</dokument>" % text
