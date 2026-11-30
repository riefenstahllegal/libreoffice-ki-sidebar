"""Sehr einfache Markdown-Aufbereitung für das Einfügen in Writer.

KI-Modelle antworten gern mit Markdown. Übernommen werden Absätze,
**Fettdruck**, Überschriften (als fetter Absatz) und Aufzählungen
(als „•“). Alles Übrige wird als normaler Text eingefügt.
"""

import re

_BOLD = re.compile(r"(\*\*|__)(.+?)\1")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
_BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_ITALIC = re.compile(r"(?<![*\w])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![*\w])")
_CODE = re.compile(r"`([^`]+)`")


def _runs(line):
    runs = []
    pos = 0
    for m in _BOLD.finditer(line):
        if m.start() > pos:
            runs.append((line[pos:m.start()], False))
        runs.append((m.group(2), True))
        pos = m.end()
    if pos < len(line):
        runs.append((line[pos:], False))
    return [(_ITALIC.sub(r"\1", _CODE.sub(r"\1", t)), b) for t, b in runs]


def parse(content):
    """Gibt eine Liste von Absätzen zurück; jeder Absatz ist eine Liste
    von (Text, fett)-Tupeln."""
    content = (content or "").replace("\r\n", "\n").strip("\n")
    blocks = []
    in_code = False
    for line in content.split("\n"):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            blocks.append([(line, False)])
            continue
        h = _HEADING.match(line)
        if h:
            blocks.append([(t, True) for t, _b in _runs(h.group(1))])
            continue
        b = _BULLET.match(line)
        if b and not re.match(r"^\s*([-*_]\s*){3,}$", line):
            indent = "    " * (len(b.group(1).expandtabs(4)) // 2)
            runs = _runs(b.group(2))
            blocks.append([(indent + "• ", False)] + runs)
            continue
        if re.match(r"^\s*([-*_]\s*){3,}$", line):
            continue  # horizontale Linie
        blocks.append(_runs(line))
    return blocks


def to_plain(content):
    """Markdown in schlichten Text (für Kommentare und Tabellenzellen)."""
    return "\n".join("".join(t for t, _b in runs) for runs in parse(content))
