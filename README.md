# Garmin MCP Coach

Verbindet Claude mit deinem Garmin-Connect-Konto. Danach kannst du Claude direkt nach Schlaf, HRV, Trainingslast oder einer einzelnen Fahrt fragen, dir Workouts auf die Uhr legen lassen und deine Ernährung auswerten.

Das Projekt baut auf [Taxuspt/garmin_mcp](https://github.com/Taxuspt/garmin_mcp) auf (MIT-Lizenz, Stand Commit `8358db9`) und ergänzt es um eigene Auswertungen, einen Coaching-Skill und eine Anleitung für den Raspberry Pi.

> Hobby-Projekt, keine Verbindung zu Garmin, keine medizinische Beratung. Es nutzt keine offizielle Garmin-Schnittstelle. Ändert Garmin etwas, kann es zeitweise ausfallen.

## Schnellster Weg: Claude installieren lassen

Du brauchst [Claude Code](https://claude.com/claude-code) auf deinem Rechner (Windows, macOS oder Linux). Öffne es und schicke diesen Text:

```text
Installiere mir den Garmin-MCP-Connector aus https://github.com/dar0ni/garmin-mcp-coach
Lies dafür zuerst https://raw.githubusercontent.com/dar0ni/garmin-mcp-coach/main/INSTALL_MIT_CLAUDE.md
und geh die Schritte mit mir durch.
```

Claude prüft dein System, richtet alles ein und sagt dir, wann du dich bei Garmin anmelden musst. **Dein Garmin-Passwort gibst du nur selbst im Terminal ein, nie im Chat.**

## Von Hand installieren

### 1. uv installieren

uv holt das passende Python und alle Pakete von selbst.

| System | Befehl |
|---|---|
| Windows (PowerShell) | `winget install --id=astral-sh.uv -e` |
| macOS, Linux | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

Danach das Terminal neu öffnen. `uvx --version` muss eine Versionsnummer zeigen.

### 2. Einmal bei Garmin anmelden

```bash
uvx --python 3.12 --from https://github.com/dar0ni/garmin-mcp-coach/archive/refs/heads/main.zip garmin-mcp-auth
```

Es fragt nach E-Mail, Passwort und, falls aktiv, dem Zwei-Faktor-Code. Gespeichert werden nur die Anmelde-Tokens, im Ordner `.garminconnect` in deinem Benutzerverzeichnis. Dieser Ordner ist wie ein Schlüssel zu deinem Konto: nicht weitergeben, nicht in die Cloud legen.

### 3. Mit Claude verbinden

**Claude Code** (ein Befehl):

```bash
claude mcp add --scope user garmin -- uvx --python 3.12 --from https://github.com/dar0ni/garmin-mcp-coach/archive/refs/heads/main.zip garmin-mcp
```

**Claude Desktop:** Einstellungen, Entwickler, Konfiguration bearbeiten. Den Eintrag `garmin` in `claude_desktop_config.json` ergänzen, vorhandene Einträge stehen lassen:

```json
{
  "mcpServers": {
    "garmin": {
      "command": "uvx",
      "args": [
        "--python", "3.12",
        "--from", "https://github.com/dar0ni/garmin-mcp-coach/archive/refs/heads/main.zip",
        "garmin-mcp"
      ],
      "env": { "GARMIN_TZ": "Europe/Vienna" }
    }
  }
}
```

Claude Desktop danach ganz beenden und neu starten. Beim ersten Start lädt uv die Pakete, das kann etwas dauern. Alternativ gibt es [`garmin-mcp.dxt`](garmin-mcp.dxt) als Erweiterung für Claude Desktop. Schritt 1 und 2 sind auch dafür nötig.

### 4. Ausprobieren

- „Wie war mein Schlaf letzte Nacht?“
- „Zeig mir meine Trainingslast der letzten vier Wochen.“
- „Analysiere meine letzte Radfahrt.“

## Was diese Fassung zusätzlich kann

| Erweiterung | Was sie bringt |
|---|---|
| `get_sleep_debt` | Schlafschuld gegen dein eigenes Schlafziel mit Ampel, statt gegen fixe 8 h |
| `get_activity_fit_streams` | Sekundendaten einer Aktivität in kompakter Form |
| `get_activity_wind_analysis` | Gegen-, Rücken- und Seitenwind sowie CdA. Braucht ein Connect-IQ-Datenfeld, das `wind_relative_ms` und verwandte Werte in die FIT-Datei schreibt |
| `get_activity_workout_execution` | Geplantes Workout gegen tatsächliche Runden, Ausführungswert, Gefühl, RPE |
| `GARMIN_MCP_PUBLIC_HOST` | Betrieb hinter Tailscale oder Reverse Proxy, nur mit Zugriffstoken |

## Coaching-Skill (optional)

Der Ordner [`skill/garmin-coach`](skill/garmin-coach/SKILL.md) enthält Regeln, nach denen Claude Tagesreports schreibt, Einheiten auswertet und Workouts anlegt. Deine eigenen Werte wie FTP, Schwelle und Ziele trägst du in `ATHLET.md` ein.

- **Claude Code:** Ordner `garmin-coach` nach `~/.claude/skills/` kopieren.
- **Claude App:** [`garmin-coach.skill`](skill/garmin-coach.skill) herunterladen und in den Einstellungen als Skill hochladen. `ATHLET.md` am besten vorher ausfüllen und neu packen, oder Claude deine Werte im Chat nennen.

## Einstellungen

Alles optional, einzutragen unter `env`:

| Variable | Wirkung |
|---|---|
| `GARMIN_TZ` | Zeitzone, zum Beispiel `Europe/Vienna` |
| `SLEEP_TARGET_H` | Schlafziel in Stunden, Standard `7.0` |
| `GARMIN_TOOL_PROFILE` | Nur einen Teil der 163 Tools laden, zum Beispiel `health,training,activities`. Hält Claude schlanker |
| `GARMIN_DISABLED_TOOLS` | Einzelne Tools sperren, zum Beispiel `delete_activity,delete_workout` |
| `GARMIN_MCP_CACHE_TTL` | Zwischenspeicher für Lesezugriffe in Sekunden, Standard aus. Mit `300` weniger Anfragen, dafür kann ein Wert kurz nach einer Änderung veraltet sein |
| `GARMIN_NUTRITION_PHANTOM_CLEANUP` | Mit `1` werden Gewichtseinträge gelöscht, die Garmin beim Setzen von Ernährungszielen selbst anlegt. Standard aus, weil es Daten löscht |

Alle weiteren Tools und Variablen stehen in [UPSTREAM_README.md](UPSTREAM_README.md).

## Auch am Handy nutzen

Die Einrichtung oben läuft nur auf dem Rechner, auf dem sie installiert ist. Für die Nutzung von überall muss der Server dauerhaft laufen, etwa auf einem Raspberry Pi: [RASPBERRY_PI.md](RASPBERRY_PI.md).

## Aktualisieren und entfernen

| Zweck | Befehl |
|---|---|
| Neue Version holen | den `uvx`-Befehl aus Schritt 2 mit `--refresh` und am Ende `garmin-mcp-auth --verify` ausführen, danach Claude neu starten |
| Aus Claude Code entfernen | `claude mcp remove --scope user garmin` |
| Anmeldung löschen | Ordner `.garminconnect` im Benutzerverzeichnis löschen |

## Wenn etwas nicht geht

| Problem | Lösung |
|---|---|
| Claude findet `uvx` nicht | Vollen Pfad eintragen. Ihn zeigt `where uvx` (Windows) oder `which uvx` |
| Anmeldung abgelaufen | Schritt 2 wiederholen, am Ende `--force-reauth` anhängen |
| Angemeldet, Server findet Tokens nicht | Schritt 2 mit `--diagnose` am Ende zeigt die verwendeten Pfade |
| `429` oder Hinweis auf zu viele Anfragen | Eine Stunde warten, nicht mehrfach neu anmelden |
| Windows blockiert `uvx` | Smart App Control, siehe [UPSTREAM_README.md](UPSTREAM_README.md) |

## Sicherheit

Claude kann mit diesem Connector in deinem Garmin-Konto nicht nur lesen, sondern auch schreiben und löschen. Schau dir Schreibvorgänge an, bevor du sie freigibst. Zugangsdaten und Tokens gehören nie in dieses Repo, in einen Chat oder in ein Issue.

## Lizenz

MIT, siehe [LICENSE](LICENSE). Originalprojekt: Copyright (c) 2025 Alexandre Domingues.
