# KI-Sidebar für LibreOffice

Ein KI-Assistent in der Seitenleiste von **LibreOffice Writer und Calc** – ähnlich wie
Gemini in Google Docs oder Harvey, aber mit frei wählbarem Anbieter.

![KI-Sidebar in Writer](docs/screenshot-writer.png)

## Was die Erweiterung kann

- **Chat mit dem Dokument**: Fragen stellen; mitgeschickt wird die Markierung oder
  (wenn nichts markiert ist) das ganze Dokument bzw. der benutzte Bereich der Tabelle.
- **Schnellaktionen**: Zusammenfassen, Umformulieren, Klausel prüfen, Antwort entwerfen,
  Korrektur lesen, Übersetzen; in Calc zusätzlich Daten erklären, Formel vorschlagen,
  Daten bereinigen.
- **Ergebnis übernehmen** – erst nach Durchsicht, per Knopf „Übernehmen“:
  - Auswahl ersetzen
  - nach der Auswahl einfügen
  - als Kommentar (am markierten Text bzw. an der Zelle)
  - als **nachverfolgte Änderung** (Bearbeiten › Änderungen › Annehmen/Ablehnen)

  Jede Übernahme lässt sich mit ⌘Z in einem Schritt rückgängig machen. Fettdruck,
  Überschriften und Aufzählungen aus der KI-Antwort werden in Writer übernommen.
- **Anbieter umschaltbar** direkt in der Seitenleiste: Langdock, OpenRouter,
  Anthropic (Claude), OpenAI, Google Gemini, Mistral, Ollama und LM Studio (lokal) sowie
  beliebig viele eigene OpenAI-kompatible Anbieter.
- **Eigene Prompt-Vorlagen** anlegen, ändern, sortieren (Einstellungen › Vorlagen).
- **API-Schlüssel im macOS-Schlüsselbund**, nicht in einer Datei.

## Installation (macOS)

1. **Erweiterung bauen** (oder die fertige Datei `KI-Sidebar-0.1.0.oxt` verwenden):

   ```bash
   git clone https://github.com/riefenstahllegal/libreoffice-ki-sidebar.git
   cd libreoffice-ki-sidebar
   python3 build.py
   ```

   Das erzeugt `dist/KI-Sidebar-0.1.0.oxt`. Falls `python3` fehlt, fragt macOS beim
   ersten Aufruf, ob die Entwicklerwerkzeuge installiert werden sollen. Alternativ das
   Python von LibreOffice nehmen:
   `/Applications/LibreOffice.app/Contents/Resources/python build.py`

2. **In LibreOffice installieren**: *Extras › Extension Manager … › Hinzufügen …*,
   die `.oxt`-Datei wählen, bestätigen. Oder im Terminal:

   ```bash
   /Applications/LibreOffice.app/Contents/MacOS/unopkg add dist/KI-Sidebar-0.1.0.oxt
   ```

3. **LibreOffice vollständig beenden (⌘Q) und neu starten.**

4. In Writer oder Calc erscheint rechts in der Seitenleiste ein blaues **„KI“-Symbol**.
   Falls die Seitenleiste nicht sichtbar ist: *Ansicht › Seitenleiste*. Alternativ:
   *Extras › Add-Ons › KI-Assistent › KI-Sidebar anzeigen*.

**Aktualisieren**: neue `.oxt` genauso hinzufügen; der Extension Manager ersetzt die alte
Version. Einstellungen, Vorlagen und Schlüssel bleiben erhalten.

## Einrichtung: Anbieter und Schlüssel

Die Erweiterung wird ohne Schlüssel ausgeliefert. Unter **Einstellungen …** (Knopf unten
in der Seitenleiste oder *Extras › Add-Ons › KI-Assistent › Einstellungen …*):

1. Anbieter wählen, API-Schlüssel einfügen, **Speichern** – der Schlüssel landet im
   macOS-Schlüsselbund (Eintrag „LibreOffice KI-Sidebar“, sichtbar in der App
   *Schlüsselbundverwaltung*).
2. **Modelle abrufen** lädt die aktuelle Modellliste des Anbieters. Nicht benötigte
   Zeilen einfach löschen; die Liste erscheint später in der Seitenleiste.
3. **Verbindung testen** schickt eine Mini-Anfrage und zeigt die Antwort.
4. **Speichern** schließt den Dialog.

| Anbieter | Basis-URL (voreingestellt) | Schlüssel von |
|---|---|---|
| Langdock | `https://api.langdock.com/openai/eu/v1` | Langdock › Workspace-Einstellungen › API |
| OpenRouter | `https://openrouter.ai/api/v1` | openrouter.ai › Keys |
| Anthropic (Claude) | `https://api.anthropic.com/v1` | console.anthropic.com › API Keys |
| OpenAI | `https://api.openai.com/v1` | platform.openai.com › API keys |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | aistudio.google.com › API-Schlüssel |
| Mistral | `https://api.mistral.ai/v1` | console.mistral.ai › API Keys |
| Ollama (lokal) | `http://localhost:11434/v1` | kein Schlüssel nötig |
| LM Studio (lokal) | `http://localhost:1234/v1` | kein Schlüssel nötig (Server in LM Studio starten) |

Hinweise:

- **Claude-Pro-Abo ≠ API-Zugang.** Für Claude über die API braucht es einen eigenen
  Schlüssel aus der Anthropic Console (Abrechnung nach Verbrauch). Claude-Modelle sind
  auch über Langdock oder OpenRouter erreichbar.
- **Langdock** ist auf die EU-Region voreingestellt. Für die US-Region in der Basis-URL
  `/eu/` durch `/us/` ersetzen.
- Die voreingestellten Modellnamen sind Vorschläge. Maßgeblich ist, was „Modelle abrufen“
  liefert; im Modellfeld der Seitenleiste kann jeder Name auch direkt eingetippt werden.
- Bei Claude ist standardmäßig `claude-opus-5-5` eingestellt. Lehnt das Modell eine
  Anfrage aus Sicherheitsgründen ab, weicht die API automatisch auf ein anderes Modell
  aus (Beta-Funktion „server-side fallback“, abschaltbar unter *Allgemein*).
- **Eigener Anbieter** (z. B. ein Kanzlei-Proxy oder Azure-OpenAI-Gateway): *Eigener …*,
  Name, Basis-URL und Schlüssel eintragen. Für Adressen auf `localhost` ist kein
  Schlüssel nötig.

## Bedienung

1. Text markieren (oder Zellen auswählen).
2. Eine **Schnellaktion** anklicken – oder eine Frage ins Eingabefeld schreiben und
   **Senden** (⌘+Eingabe).
3. Die Antwort erscheint im Verlauf, während sie geschrieben wird. **Stopp** bricht ab.
4. Unten die Übernahmeart wählen (die Vorlage schlägt eine passende vor) und
   **Übernehmen** klicken.

**Kontext** (Auswahlliste „Kontext“):

| Einstellung | Was an die KI geht |
|---|---|
| Auswahl, sonst ganzes Dokument | Markierung; ohne Markierung das ganze Dokument bzw. der benutzte Tabellenbereich |
| Nur Auswahl | nur die Markierung (ohne Markierung: Hinweis statt Anfrage) |
| Ganzes Dokument | immer das ganze Dokument / der benutzte Bereich |
| Ohne Dokumentinhalt | nur die Frage |

Im Verlauf steht bei jeder Anfrage, welcher Kontext mitgeschickt wurde (z. B.
„Auswahl, 523 Zeichen“). Bei Folgefragen wird derselbe Kontext nicht erneut gesendet.
Sehr lange Dokumente werden auf „Max. Kontext“ gekürzt; das wird im Verlauf angezeigt.

**Calc**: „In die Auswahl schreiben“ füllt ab der ausgewählten Zelle; Tabellen in der
Antwort (tabulatorgetrennt oder als Markdown-Tabelle) werden auf Zellen verteilt, Zahlen
als Zahlen und Formeln (`=…`) als Formeln eingetragen. „Rechts neben die Auswahl
schreiben“ überschreibt nie: Sind die Zielzellen belegt, passiert nichts.

**Nachverfolgte Änderungen** tragen den LibreOffice-Benutzernamen
(*LibreOffice › Einstellungen › LibreOffice › Benutzerdaten*). Kommentare tragen den Autor
aus *Einstellungen › Allgemein* (Standard „KI-Assistent“).

### Vorlagen

Unter *Einstellungen › Vorlagen* lassen sich Vorlagen anlegen und ändern. Platzhalter:

- `{text}` – der Dokumentkontext (fehlt er, wird der Kontext ans Ende gehängt)
- `{eingabe}` – was im Eingabefeld steht (z. B. „Ton: verbindlich, Frist 14 Tage“)

Die ersten vier Vorlagen eines Programms liegen auf den Schnellknöpfen, alle weiteren in
der Liste darunter. Mit „Nach oben“ lässt sich die Reihenfolge ändern.

## Datenschutz und Berufsgeheimnis

Der markierte Text bzw. das Dokument wird an den gewählten Anbieter übertragen. Vor dem
Einsatz mit Mandatsdaten sollte geprüft werden, ob mit dem Anbieter die nötigen
Vereinbarungen bestehen (Auftragsverarbeitung, Verschwiegenheit nach § 43e BRAO / § 203
StGB) und wo die Daten verarbeitet werden. Langdock ist auf die EU-Region voreingestellt.
Mit **Ollama** oder **LM Studio** bleiben die Daten vollständig auf dem eigenen Rechner.
Die Erweiterung selbst speichert keine Dokumentinhalte; der Chatverlauf existiert nur,
solange das Dokument geöffnet ist.

## Wo liegt was?

| Was | Ort (macOS) |
|---|---|
| Einstellungen und Vorlagen | `~/Library/Application Support/LibreOffice/4/user/ki-sidebar/config.json` |
| Protokoll (Fehlersuche) | `~/Library/Application Support/LibreOffice/4/user/ki-sidebar/ki-sidebar.log` |
| API-Schlüssel | macOS-Schlüsselbund, Einträge „LibreOffice KI-Sidebar (…)“ |

Auf Linux nutzt die Erweiterung den Secret Service (`secret-tool`), sonst – mit Warnung
im Einstellungsdialog – eine Datei `keys.json` mit Zugriffsrechten nur für den Benutzer.

## Fehlerbehebung

- **Kein „KI“-Symbol in der Seitenleiste**: LibreOffice komplett beenden (⌘Q) und neu
  starten. Im Extension Manager prüfen, ob „KI-Sidebar“ aktiviert ist.
- **„HTTP 401 … Schlüssel ungültig“**: Schlüssel neu eintragen und *Speichern*.
- **„HTTP 404“**: Basis-URL oder Modellname prüfen („Modelle abrufen“).
- **„HTTP 429“**: Ratenlimit oder Guthaben beim Anbieter erschöpft.
- **„Zertifikatsprüfung fehlgeschlagen“**: Das Python von LibreOffice findet keine
  Stammzertifikate. Die Erweiterung exportiert sie dann automatisch aus dem
  macOS-Schlüsselbund nach `…/ki-sidebar/ca-bundle.pem`. Hilft das nicht (z. B. hinter
  einem Firmen-Proxy mit eigenem Zertifikat), die Umgebungsvariable `SSL_CERT_FILE` auf
  eine PEM-Datei mit dem Proxy-Zertifikat setzen.
- Alles Weitere steht im Protokoll `ki-sidebar.log`.

## Bekannte Grenzen (Prototyp 0.1)

- Beim Ersetzen bleibt nur einfache Formatierung erhalten (Absätze, Fett, Aufzählungen);
  Absatzvorlagen und Zeichenformate des Originals gehen im ersetzten Bereich verloren.
  Für heikle Stellen „als nachverfolgte Änderung“ wählen.
- Bei Mehrfachauswahl in Writer zählt nur der zuletzt markierte Bereich.
- In Calc werden höchstens 20.000 Zellen als Kontext gelesen.
- „Modelle abrufen“ und „Verbindung testen“ blockieren den Dialog bis zur Antwort
  (in der Regel wenige Sekunden).
- Getestet automatisiert mit LibreOffice 24.2 unter Linux; auf macOS mit LibreOffice
  26.8 noch nicht von Hand erprobt.

## Entwicklung

```
extension/                 Inhalt der .oxt
  ki_sidebar.py            UNO-Einstieg: Sidebar-Fabrik, Menübefehle
  pythonpath/kisidebar/
    panel.py               Seitenleiste (Steuerelemente, Chat, Anfragen im Hintergrund)
    settings_dialog.py     Einstellungsdialog (Anbieter, Vorlagen, Allgemein)
    document.py            Lesen/Schreiben in Writer und Calc
    providers.py           OpenAI-kompatible API und Anthropic Messages API (Streaming)
    httpclient.py          HTTP/SSE mit der Standardbibliothek, macOS-Zertifikate
    keystore.py            Schlüsselbund / Secret Service / Datei
    config.py, templates.py, markdown.py
  registry/                Sidebar.xcu, Factories.xcu, Addons.xcu
tests/test_core.py         Unit-Tests ohne LibreOffice (inkl. Schein-API-Server)
tests/lo/                  Integrationstests in echtem LibreOffice (Linux, Xvfb)
build.py                   baut dist/KI-Sidebar-<version>.oxt
```

Tests:

```bash
python3 -m unittest discover tests      # schnell, ohne LibreOffice
tests/lo/run_all.sh                     # echtes LibreOffice unter Xvfb (Linux, nicht als root)
```

Die Integrationstests installieren die Erweiterung in ein frisches Profil, starten einen
lokalen Schein-KI-Server und spielen Writer- und Calc-Abläufe durch (Umformulieren als
nachverfolgte Änderung, Kommentar, Einfügen mit Fettdruck, Rückgängig, Formel in Zelle,
Überschreibschutz, Einstellungsdialog mit Modellabruf und Schlüsselspeicherung).

Die Anbieter werden direkt über HTTP angesprochen, weil sich in das Python von
LibreOffice keine Zusatzpakete (z. B. die offiziellen SDKs) installieren lassen.
