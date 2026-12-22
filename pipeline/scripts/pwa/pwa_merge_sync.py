#!/usr/bin/env python3
"""
PWA Merge Sync v4 — 3-Blöcke, PWA_History EXAKTE Reihenfolge:
  1. PWA_Classic_Export (top) — PWA Classic aus MotW (vor PWA_History), chronologisch; seit 21.12.2026
                               statt NAWA_Extract (records.dat/NAWA-Cards werden nicht mehr gelesen)
  2. PWA_History (Mitte)    — IMMUTABLE CORE, EXAKTE Original-Reihenfolge (nicht nach Datum sortiert!)
  3. PWA_Export (bottom)    — Spiel-Export, chronologisch sortiert

PWA_History wird 1:1 (gleiche Reihenfolge, gleiche Event-Namen) in den Sync überführt.
Dedup-Priorität: PWA_History > PWA Classic > PWA_Export (immutable core gewinnt immer).

Part 1 schreibt nach PWA_Export.xlsx. Merge kombiniert alle drei in PWA_Sync.xlsx.
Part 2 liest PWA_Sync.xlsx und generiert Obsidian Notes.
"""

import pandas as pd
import os
import subprocess
import re
from datetime import datetime

BASE_DIR = "/data/nextcloud"
PWA_DIR = os.path.join(BASE_DIR, "Obsidian/PWA")

PFAD_HISTORY = os.path.join(PWA_DIR, "PWA_History.xlsx")
PFAD_CLASSIC_EXPORT = os.path.join(PWA_DIR, "PWA_Classic_Export.xlsx")
PFAD_PWA_EXPORT = os.path.join(PWA_DIR, "PWA_Export.xlsx")
PFAD_PWA_SYNC = os.path.join(PWA_DIR, "PWA_Sync.xlsx")

TARGET_COLS = [
    'Show', 'Datum', 'Venue', 'Location', 'Match', 'Stipulation',
    'Championship', 'Teilnehmer', 'Winner', 'Loser', 'Draw', 'Finish',
    'Dauer', 'Bewertung (Numerisch)', 'Bewertung (Sterne)',
    'Anmerkungen', 'IsChampionship'
]


def normalize_match_key(row):
    dt = str(row.get('Datum', '')).strip()[:10]
    mn = str(row.get('Match', '')).strip().lower()
    mn = re.sub(r'\s+', ' ', mn)
    return (dt, mn)


def load_df(path, label, add_pos=False):
    """Lädt Excel, optional mit Positions-Spalte für Reihenfolge-Erhalt."""
    if not os.path.exists(path):
        print(f"  ⚠️  {label}: nicht gefunden")
        return None
    df = pd.read_excel(path)
    for col in TARGET_COLS:
        if col not in df.columns:
            df[col] = ''
    df = df[TARGET_COLS].copy()
    if add_pos:
        df['_pos'] = range(len(df))
    print(f"  ✅ {label}: {len(df)} Zeilen")
    return df


def main():
    print("=" * 60)
    print("🔄 PWA Merge Sync v2 — Original-Reihenfolge erhalten")
    print(f"   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # ------------------------------------------------------------------
    # 1. Quellen laden
    # ------------------------------------------------------------------
    print("\n📂 Quellen laden:")

    # PWA Classic (MotW) — kommt chronologisch vor PWA_History
    df_nawa = load_df(PFAD_CLASSIC_EXPORT, "PWA_Classic_Export.xlsx (MotW)")
    if df_nawa is not None:
        df_nawa['_pos'] = -1

    # PWA_History — IMMUTABLE CORE (Original-Reihenfolge!)
    df_sync = load_df(PFAD_HISTORY, "PWA_History (Mittelblock, immutable)", add_pos=True)

    # PWA_Export (Part 1 / Cron) — Spiel-Export, unterhalb PWA_History
    df_xml = load_df(PFAD_PWA_EXPORT, "PWA_Export (Part 1 / Cron)", add_pos=False)
    if df_xml is not None and not df_xml.empty:
        df_xml['_pos'] = 999999  # PWA_Export kommt nach PWA_History
        print(f"  ✅ PWA_Export (Part 1): {len(df_xml)} Zeilen")
    else:
        print(f"  ⚠️  PWA_Export.xlsx nicht vorhanden oder leer — wird übersprungen")

    # ------------------------------------------------------------------
    # 2. Merge (Priority: FPWW > NAWA > XML)
    # ------------------------------------------------------------------
    print("\n🔀 Merge (Priorität: PWA_History > PWA Classic > PWA_Export):")

    sources = [df_sync, df_nawa, df_xml]
    labels = ["PWA_History (immutable)", "PWA Classic (MotW)", "PWA_Export (Part 1)"]
    valid = [(s, l) for s, l in zip(sources, labels) if s is not None and not s.empty]

    seen = set()
    merged_rows = []
    stats = {}

    for df_src, label in valid:
        added, skipped = 0, 0
        for _, row in df_src.iterrows():
            key = normalize_match_key(row)
            if key[0] == '' or key[1] in ('', 'nan', 'none'):
                skipped += 1
                continue
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            merged_rows.append(row)
            added += 1
        stats[label] = (added, skipped)
        print(f"  {label}: +{added} neu / −{skipped} Duplikate")

    # ------------------------------------------------------------------
    # 3. Sortierung: 3-Blöcke — PWA_History EXAKTE Reihenfolge, NAWA+Export chronologisch
    # ------------------------------------------------------------------
    merged = pd.DataFrame(merged_rows)
    merged['_sort_date'] = pd.to_datetime(merged['Datum'], errors='coerce')

    # Block-Trennung
    mask_nawa = merged['_pos'] == -1
    mask_hist = (merged['_pos'] >= 0) & (merged['_pos'] < 999999)
    mask_export = merged['_pos'] == 999999

    # NAWA: chronologisch sortieren (stabiler Sort für gleiche Daten)
    df_nawa_block = merged[mask_nawa].sort_values('_sort_date', kind='mergesort').reset_index(drop=True)
    # PWA_History: EXAKTE Original-Reihenfolge (nach _pos, nicht nach Datum!)
    df_hist_block = merged[mask_hist].sort_values('_pos', kind='mergesort').reset_index(drop=True)
    # PWA_Export: chronologisch sortieren (stabil = XML-Reihenfolge innerhalb eines Events bleibt erhalten)
    df_export_block = merged[mask_export].sort_values('_sort_date', kind='mergesort').reset_index(drop=True)

    merged = pd.concat([df_nawa_block, df_hist_block, df_export_block], ignore_index=True)
    merged = merged.drop(columns=['_sort_date', '_pos'])

    # Datum formatieren
    merged['Datum'] = pd.to_datetime(merged['Datum'], errors='coerce')
    merged['Datum'] = merged['Datum'].apply(lambda x: x.strftime('%Y-%m-%d') if pd.notna(x) else '')

    # ------------------------------------------------------------------
    # 4. Statistik
    # ------------------------------------------------------------------
    last_valid = [d for d in merged['Datum'] if d]
    last_date_str = last_valid[-1] if last_valid else "N/A"
    first_date_str = last_valid[0] if last_valid else "N/A"

    pwhist_last = "N/A"
    if df_sync is not None and not df_sync.empty:
        pwhist_dates = pd.to_datetime(df_sync['Datum'], errors='coerce').dropna()
        pwhist_last = pwhist_dates.max().strftime('%Y-%m-%d') if len(pwhist_dates) > 0 else "N/A"

    print(f"\n📊 Merge-Ergebnis:")
    print(f"   Gesamt: {len(merged)} Matches")
    print(f"   Zeitraum: {first_date_str} → {last_date_str}")
    print(f"   PWA_History-Block endet: {pwhist_last}")
    print(f"   Sortierung: 3-Blöcke (PWA Classic chrono → PWA_History 1:1 → Export chrono)")

    # ------------------------------------------------------------------
    # 5. Speichern
    # ------------------------------------------------------------------
    print(f"\n💾 Speichere {PFAD_PWA_SYNC} ...")
    merged.to_excel(PFAD_PWA_SYNC, sheet_name="Matches", index=False)
    print(f"   ✅ {len(merged)} Matches in PWA_Sync.xlsx")

    result = subprocess.run(
        'docker exec -u www-data nextcloud-app php occ files:scan hendrik --path="/hendrik/files/Obsidian/PWA" 2>&1 | tail -3',
        shell=True, capture_output=True, text=True
    )
    print(result.stdout.strip())
    print("\n✅ Merge Sync v3 abgeschlossen (PWA_History als immutable core).")
    print("=" * 60)


if __name__ == "__main__":
    main()
