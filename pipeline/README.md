# PWA-Pipeline (Sicherung)

Kopie der Skripte aus `~/Projekte/cswpwa-pipeline` auf PC-HS, Stand 22.12.2026. Ausgeführt wird das
Original dort, nicht diese Kopie; Änderungen am Original müssen hier von Hand nachgezogen werden.

- `cswpwa.py`: Runner für alle Jobs. PWA: `pwa-data` (Spielstand → Excel → Obsidian) und `pwa-site`
  (Website-Build → Push). Die CSW-Jobs brauchen zusätzlich `scripts/csw/`, das hier nicht enthalten ist.
- `scripts/pwa/`: Skripte der PWA-Datenpipeline und `leagues.json`; Einstieg ist `pwa_pipeline_full.py`.

## Nicht enthalten

Dieses Repo ist öffentlich. Zugangsdaten (`data/twitch_config.json`, `data/google-key.json`,
`scripts/.env`) gehören nie hierher. Ebenfalls weggelassen: Zustandsdateien, Logs, Cache und `venv/`.

## Wiederherstellen

1. Inhalt dieses Ordners nach `~/Projekte/cswpwa-pipeline/` kopieren (die Pfade sind fest eingetragen).
2. `venv/` anlegen und die von den Skripten importierten Pakete installieren.
3. `data/twitch_config.json` mit `github_token` neu anlegen; der Runner braucht es für jeden Job.
4. Den Ordner `state/` anlegen. Ohne `state/state.json` gelten alle fertigen Cards als neu.
