#!/usr/bin/env python3
"""PWA Classic (MotW) -> PWA_Classic_Export.xlsx  (ersetzt records.dat / NAWA_Extract seit 21.12.2026)

Quelle sind die MotW-Liga-XMLs im MainSave:
  * PWA Classic (Professional_Wrestling_Association_Classic.xml, Org 24): alle fertigen Cards,
  * alle anderen Ligen außer der PWA 2019: nur Cards, deren Name mit „Professional Wrestling“ beginnt.
    Das sind Titelmatches fremder Ligen, die auf einer PWA-Show liefen (MotW führt jeden Titel in seiner Liga,
    deshalb liegt z. B. der CWC-Titel von „Professional Wrestling 1“ als gleichnamige Card in der CWC-Liga).
Diese Matches werden der PWA-Show gleichen Namens und Datums zugeschlagen und stehen am Ende der Show.

Gleiches Spaltenformat wie PWA_Export (Part 1); der Merge stellt den Block vor PWA_History.
"""
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pwa_manager_part1 as part1  # noqa: E402

BASE_DIR = "/data/nextcloud"
PWA_XML = os.environ.get("PWA_XML") or os.path.join(BASE_DIR, "Fire Prowrestling World/MotW_Data/SaveGames/MainSave/Professional_Wrestling_Association.xml")
MOTW_DIR = Path(os.environ.get("PWA_MOTW_DIR") or os.path.dirname(PWA_XML))
CLASSIC_XML = MOTW_DIR / "Professional_Wrestling_Association_Classic.xml"
ZIEL = os.path.join(BASE_DIR, "Obsidian/PWA/PWA_Classic_Export.xlsx")
PWA_SHOW = "Professional Wrestling"


def main():
    print("🚀 PWA Classic Export (MotW → PWA_Classic_Export.xlsx)")
    part1.load_star_ratings()
    if not CLASSIC_XML.is_file():
        print(f"❌ PWA-Classic-XML nicht gefunden: {CLASSIC_XML}")
        return 1
    zeilen = part1.parse_xml(str(CLASSIC_XML), skip_seconds=True)
    for z in zeilen:
        z["_quelle"] = 0
    print(f"  ✅ PWA Classic: {len(zeilen)} Matches")
    for xml in sorted(MOTW_DIR.glob("*.xml")):
        if xml.name in (CLASSIC_XML.name, os.path.basename(PWA_XML)):
            continue
        fremd = part1.parse_xml(str(xml), card_filter=lambda n: n.startswith(PWA_SHOW), skip_seconds=True)
        if fremd:
            print(f"  ✅ {xml.name}: {len(fremd)} Matches auf PWA-Shows")
        for z in fremd:
            z["_quelle"] = 1
        zeilen += fremd
    if not zeilen:
        print("⚠️  keine fertigen PWA-Classic-Matches")
        return 0
    df = pd.DataFrame(zeilen)
    df["_dt"] = pd.to_datetime(df["Datum"], errors="coerce")
    df["_pos"] = range(len(df))
    # chronologisch; je Show erst die Classic-Matches in Card-Reihenfolge, dann die Fremdliga-Titelmatches
    df = df.sort_values(["_dt", "Show", "_quelle", "_pos"], kind="mergesort")
    zeilen = df.drop(columns=["_dt", "_pos", "_quelle"]).to_dict("records")
    part1.write_excel(zeilen, ZIEL)
    print(f"✅ {len(zeilen)} Matches, {df.groupby(['Datum', 'Show']).ngroups} Shows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
