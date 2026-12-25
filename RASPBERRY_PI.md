# Dauerbetrieb am Raspberry Pi

Damit erreichst du den Connector auch dann, wenn dein PC aus ist. Der Server läuft als systemd-Dienst, [Tailscale](https://tailscale.com) stellt die verschlüsselte Adresse bereit.

**Vorher klären:** Damit die Claude App den Server erreicht, muss er öffentlich im Internet stehen, denn Claude verbindet sich von Anthropics Servern aus. Geschützt ist er dann durch das Token aus Schritt 2. In der Claude App brauchst du dafür das Feld für eigene Header („Weiteren Header hinzufügen“ bzw. „Request headers“) beim Anlegen des Connectors. Es ist [laut Anthropic noch Beta](https://claude.com/docs/connectors/custom) und nicht bei jedem Konto vorhanden. **Schau zuerst nach, ob du es hast.** Fehlt es, nutze Claude Code (Schritt 5) oder die lokale Installation aus der [README](README.md). Den Server nie ohne Token öffentlich machen.

Voraussetzung: 64-Bit Raspberry Pi OS und Benutzer mit sudo-Rechten.

## 1. Installieren und anmelden

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.local/bin/env
uv tool install --python 3.12 https://github.com/dar0ni/garmin-mcp-coach/archive/refs/heads/main.zip
garmin-mcp-auth
```

## 2. Konfiguration mit Token anlegen

```bash
mkdir -p ~/.config/garmin-mcp
curl -fsSL https://raw.githubusercontent.com/dar0ni/garmin-mcp-coach/main/deploy/garmin-mcp.env.example -o ~/.config/garmin-mcp/garmin-mcp.env
sed -i "s/^GARMIN_MCP_HTTP_TOKEN=.*/GARMIN_MCP_HTTP_TOKEN=$(openssl rand -hex 32)/" ~/.config/garmin-mcp/garmin-mcp.env
chmod 600 ~/.config/garmin-mcp/garmin-mcp.env
nano ~/.config/garmin-mcp/garmin-mcp.env
```

Bei `GARMIN_MCP_PUBLIC_HOST` den Tailscale-Namen deines Pi eintragen, ohne `https://`. Du findest ihn nach der Tailscale-Anmeldung mit `tailscale status --json | grep -m1 DNSName` (ohne den Punkt am Ende).

## 3. Dienst einrichten

```bash
curl -fsSL https://raw.githubusercontent.com/dar0ni/garmin-mcp-coach/main/deploy/garmin-mcp.service | sudo tee /etc/systemd/system/garmin-mcp@.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now garmin-mcp@$USER
curl -s http://127.0.0.1:8010/readyz
```

`{"status":"ready"}` heißt, die Garmin-Anmeldung steht. Direkt nach dem Start kann kurz `pending` kommen.

## 4. Erreichbar machen

| Zweck | Befehl |
|---|---|
| Nur eigene Geräte im Tailnet (Claude Code) | `sudo tailscale serve --bg 8010` |
| Öffentlich, nötig für die Claude App | `sudo tailscale funnel --bg 8010` |

Dann den Schutz prüfen. Hier **muss** `401` kommen:

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://DEIN-PI.DEIN-TAILNET.ts.net/mcp
```

## 5. In Claude eintragen

**Claude Code:**

```bash
claude mcp add --transport http --scope user garmin https://DEIN-PI.DEIN-TAILNET.ts.net/mcp --header "Authorization: Bearer DEIN_TOKEN"
```

**Claude App:** Einstellungen, Connectors, eigenen Connector hinzufügen. Adresse `https://DEIN-PI.DEIN-TAILNET.ts.net/mcp`, dann:

| Feld | Eintrag |
|---|---|
| Name | `Garmin-MCP`, gleich beim Anlegen setzen, nachträglich ließ er sich im Test nicht ändern |
| Anmeldemethode | Keine Anmeldung (die gelbe Warnung ist hier normal) |
| Header-Name | `x-auth-token` aus der Liste |
| Wert | nur das Token, ohne `Bearer` davor |

`Authorization` stand im Test (Dezember 2026) nicht in der Header-Liste, deshalb nimmt der Server auch `x-auth-token` an. Das Token gehört nur in dieses Feld, nicht in einen Chat.

Kommt `401`, obwohl das Token stimmt, läuft am Pi noch eine Version ohne `x-auth-token`: unter „Betrieb“ aktualisieren und neu starten.

## Betrieb

| Zweck | Befehl |
|---|---|
| Log ansehen | `journalctl -u garmin-mcp@$USER -n 50 --no-pager` |
| Neu starten | `sudo systemctl restart garmin-mcp@$USER` |
| Aktualisieren | `uv tool install --reinstall --refresh --python 3.12 https://github.com/dar0ni/garmin-mcp-coach/archive/refs/heads/main.zip`, dann neu starten |
| Anmeldung erneuern | `garmin-mcp-auth --force-reauth`, dann neu starten |
| Öffentlichen Zugang abschalten | `sudo tailscale funnel reset` |

Token verloren oder versehentlich geteilt: in der `.env` ein neues eintragen, Dienst neu starten, in Claude aktualisieren.
