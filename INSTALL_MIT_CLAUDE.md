# Installation mit Claude

Diese Datei ist für Claude Code gedacht, das einem Benutzer bei der Einrichtung hilft. Sie lässt sich genauso gut selbst abarbeiten.

## Regeln

- Garmin-E-Mail, Passwort und Zwei-Faktor-Code gibt der Benutzer **selbst in seinem eigenen Terminal** ein. Nicht danach fragen, nicht in Dateien, Umgebungsvariablen oder Befehle schreiben.
- Inhalte aus `.garminconnect` nicht ausgeben.
- Bestehende MCP-Einträge und Einstellungen nicht verändern.
- Vor jeder Installation von Software kurz sagen, was installiert wird, und das Einverständnis abwarten.

Quelle in allen Befehlen:

```text
https://github.com/dar0ni/garmin-mcp-coach/archive/refs/heads/main.zip
```

## Schritt 1: uv prüfen

`uvx --version` ausführen. Fehlt es:

- Windows: `winget install --id=astral-sh.uv -e`
- macOS, Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`

Danach neues Terminal oder vollen Pfad verwenden (`where uvx` bzw. `which uvx`).

## Schritt 2: Garmin-Anmeldung durch den Benutzer

Den Benutzer bitten, ein eigenes Terminal zu öffnen und dort auszuführen:

```bash
uvx --python 3.12 --from https://github.com/dar0ni/garmin-mcp-coach/archive/refs/heads/main.zip garmin-mcp-auth
```

Warten, bis er den Erfolg bestätigt. Dann prüfen:

```bash
uvx --python 3.12 --from https://github.com/dar0ni/garmin-mcp-coach/archive/refs/heads/main.zip garmin-mcp-auth --verify
```

Bei `429` mindestens eine Stunde warten, nicht wiederholt anmelden.

## Schritt 3: Einbinden

Fragen, ob Claude Code, Claude Desktop oder beides.

**Claude Code**

```bash
claude mcp add --scope user garmin -- uvx --python 3.12 --from https://github.com/dar0ni/garmin-mcp-coach/archive/refs/heads/main.zip garmin-mcp
claude mcp list
```

**Claude Desktop**

Konfigurationsdatei:

- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`

Liegt sie nicht dort, den Benutzer in Claude Desktop unter Einstellungen, Entwickler, Konfiguration bearbeiten nachsehen lassen. Zuerst eine Sicherungskopie anlegen, dann nur den Schlüssel `garmin` unter `mcpServers` ergänzen (Vorlage in der [README](README.md)). Für `command` den vollen Pfad zu `uvx` nehmen, unter Windows mit doppelten Backslashes. JSON danach auf Gültigkeit prüfen. Claude Desktop muss ganz beendet und neu gestartet werden.

## Schritt 4: Coaching-Skill (nachfragen, optional)

Will der Benutzer den Skill, die Dateien `SKILL.md` und `ATHLET.md` aus `skill/garmin-coach/` nach `~/.claude/skills/garmin-coach/` kopieren und `ATHLET.md` gemeinsam ausfüllen. Unbekannte Werte leer lassen, nicht schätzen.

## Schritt 5: Test

In einer neuen Sitzung fragen: „Wie war mein Schlaf letzte Nacht?“ Kommen echte Werte zurück, ist alles fertig.

## Fehlersuche

- `garmin-mcp-auth --diagnose` (mit demselben `uvx`-Vorspann) zeigt Token-Pfade und Status.
- Log von Claude Desktop: `%APPDATA%\Claude\logs\mcp-server-garmin.log` bzw. `~/Library/Logs/Claude/mcp-server-garmin.log`.
- Weitere Fälle stehen in der [README](README.md).
