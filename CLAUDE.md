# Hinweise für Claude

- Will der Benutzer den Connector **installieren**, `INSTALL_MIT_CLAUDE.md` abarbeiten.
- Für den Dauerbetrieb am Raspberry Pi gilt `RASPBERRY_PI.md`.
- Nie nach Garmin-Passwort oder Zwei-Faktor-Code fragen. Tokens nicht ausgeben oder einchecken.
- Code: `src/garmin_mcp/`, ein Modul pro Bereich mit `configure()` und `register_tools()`.
- Neues Tool: in `__init__.py` registrieren, in `tool_annotations.py` einordnen, Modul in `scripts/generate_dxt_tools.py` ergänzen, dann `scripts/build_dxt.sh`.
- Tests: `uv run pytest`. Die Garmin-API ist dabei simuliert.
