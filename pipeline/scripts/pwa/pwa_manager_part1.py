import pandas as pd
import xml.etree.ElementTree as ET
import re
import os
import gc
from datetime import datetime

# =============================================================================
# KONFIGURATION
# =============================================================================
BASE_DIR = "/data/nextcloud/"
PFAD_XML_SOURCE = os.environ.get("PWA_XML") or os.path.join(BASE_DIR, "Fire Prowrestling World/MotW_Data/SaveGames/MainSave/Professional_Wrestling_Association.xml")
PFAD_EXCEL_OUTPUT = os.path.join(BASE_DIR, "Obsidian/PWA/PWA_Export.xlsx")

# Titel-Mapping
CHAMP_MAP = {
    "PWA World Heavyweight Champion": "PWA World Heavyweight Championship",
    "PWA World Tag Team Champions": "PWA World Tag Team Championship",
    "PWA Junior Heavyweight Champion": "PWA Junior Heavyweight Championship",
    "PWA International Champion": "PWA International Championship",
    # PWA Classic (Org 24, 1980er): dieselbe Titellinie, beginnt mit Dory Funk Jr. (1982)
    "PWA World Heavyweight Champion (Classic)": "PWA World Heavyweight Championship",
}

# Star Ratings Mapping — built-in, no external file needed
STAR_MAP = {}

def load_star_ratings():
    global STAR_MAP
    # 0-49 = DUD
    for i in range(0, 50): STAR_MAP[i] = "DUD"
    # 50-55 = ★
    for i in range(50, 56): STAR_MAP[i] = "★"
    # 56-59 = ★½
    for i in range(56, 60): STAR_MAP[i] = "★½"
    # 60-63 = ★★
    for i in range(60, 64): STAR_MAP[i] = "★★"
    # 64-67 = ★★½
    for i in range(64, 68): STAR_MAP[i] = "★★½"
    # 68-71 = ★★★
    for i in range(68, 72): STAR_MAP[i] = "★★★"
    # 72-75 = ★★★¼
    for i in range(72, 76): STAR_MAP[i] = "★★★¼"
    # 76-79 = ★★★½
    for i in range(76, 80): STAR_MAP[i] = "★★★½"
    # 80-83 = ★★★¾
    for i in range(80, 84): STAR_MAP[i] = "★★★¾"
    # 84-87 = ★★★★
    for i in range(84, 88): STAR_MAP[i] = "★★★★"
    # 88-91 = ★★★★¼
    for i in range(88, 92): STAR_MAP[i] = "★★★★¼"
    # 92-95 = ★★★★½
    for i in range(92, 96): STAR_MAP[i] = "★★★★½"
    # 96-99 = ★★★★¾
    for i in range(96, 100): STAR_MAP[i] = "★★★★¾"
    # 100-103 = ★★★★★
    for i in range(100, 104): STAR_MAP[i] = "★★★★★"
    STAR_MAP[104] = "★★★★★¼"
    STAR_MAP[105] = "★★★★★½"
    STAR_MAP[106] = "★★★★★¾"
    STAR_MAP[107] = "★★★★★★"
    print(f"✅ {len(STAR_MAP)} Ratings geladen (built-in).")

def get_star_rating(val):
    try:
        ival = int(round(float(val)))
        if ival in STAR_MAP: return STAR_MAP[ival]
        if ival < 50: return "DUD"
        return f"{ival}★"
    except: return "?"

def extract_stipulation(match_name):
    keywords = ["Submission", "Last Man Standing", "No Holds Barred", "Street Fight", 
                "Steel Cage", "Tornado", "Elimination Chamber", "Money in the Bank", 
                "Royal Rumble", "Battle Royal", "Triple Threat", "Tag Team", 
                "2 out of 3 Falls", "Beat the Clock", "Three Way", "No Disqualification", 
                "No Count Out", "SWA Rules", "Extreme Rules", "Exploding Landmine Death", 
                "Tables", "Ladder", "Hell in a Cell", "Iron Man", "Mask vs. Mask", 
                "Hair vs. Hair", "Shoot Style", "Gauntlet Match", "Gauntlet", "Texas Death Match", "Texas Death", "Eliminator", "Empty Arena", "Falls Count Anywhere", "Fatal 4 Way", "Fatal Four Way", "TLC", "First Blood", "Ironman", "Lumberjack", "Casket", "Buried Alive", "Handicap", "I Quit"]
    found = [k for k in keywords if re.search(rf"\b{re.escape(k)}\b", match_name, re.IGNORECASE)]
    return ", ".join(sorted(set(found)))

def vacant_to_title(name, title=""):
    """MotW hängt „(vacant)“ ans Ende des Matchnamens, also an den letzten Wrestler. Gemeint ist der Titel:
    „X Championship: A vs. B (vacant)“ -> „X Championship (vacant): A vs. B“.
    Erst nach dem Merge anwenden: PWA_History und Merge erkennen Duplikate am unveränderten Matchnamen."""
    hit = re.search(r"\s*\((?:vacant|vakant)\)\s*$", name, re.IGNORECASE)
    if not hit:
        return name
    card = name[:hit.start()]
    prefix, sep, pairing = card.rpartition(": ")
    if not sep:
        return f"{title} (vacant): {card}" if title else name
    spots = list(re.finditer(r"\b(?:Championships?|Titles?)\b", prefix, re.IGNORECASE))
    end = spots[-1].end() if spots else len(prefix)
    return f"{prefix[:end]} (vacant){prefix[end:]}: {pairing}"

def format_duration(min_val, sec_val):
    try:
        m = int(min_val)
        s = int(sec_val)
        return f"{m}:{s:02d}"
    except: return "0:00"

def extract_time_from_finish(finish_str):
    if not finish_str: return "0:00"
    match = re.search(r'(\d+)\s*Min\s*(\d+)\s*Sec', finish_str, re.IGNORECASE)
    if match:
        m = int(match.group(1))
        s = int(match.group(2))
        return f"{m}:{s:02d}"
    return "0:00"

def main():
    print("🚀 Starte PWA Excel Update (Part 1 - FPWW Sync Only)...")
    load_star_ratings()

    if not os.path.exists(PFAD_XML_SOURCE):
        print(f"❌ XML nicht gefunden: {PFAD_XML_SOURCE}")
        return

    # XML Parsen
    print("Parse XML...")
    try:
        matches = parse_xml(PFAD_XML_SOURCE)
    except Exception as e:
        print(f"❌ Fehler beim XML Parsen: {e}")
        return
    write_excel(matches, PFAD_EXCEL_OUTPUT)


def parse_xml(pfad, card_filter=None, skip_seconds=False):
    """Alle Matches der fertigen Cards (Status Finished) einer MotW-Liga-XML als Zeilen.
    card_filter(name) -> bool wählt Cards zusätzlich nach Namen aus (z. B. nur PWA-Shows aus Fremdligen).
    skip_seconds: Manager/Begleiter (Second=true) nicht als Teilnehmer zählen (für die MotW-Historie)."""
    matches = []
    context = ET.iterparse(pfad, events=("end",))
    for event, elem in context:
        if elem.tag == "Card":
            # Nur abgeschlossene Shows: eine laufende Card (Status Running) bleibt draußen.
            if (elem.findtext("Status") or "").strip() != "Finished" or (
                    card_filter and not card_filter((elem.findtext("Name") or "").strip())):
                elem.clear()
                continue
            show = (elem.findtext("Name") or "").replace("#", "")
            raw_date = elem.findtext("Date") or ""
            date_match = re.search(r'(\d{4}[-/]\d{1,2}[-/]\d{1,2})|(\d{1,2}[-/]\d{1,2}[-/]\d{4})', raw_date)
            date = date_match.group(0) if date_match else ""
            
            full_loc = elem.findtext("Location") or ""
            venue, location = "", ""
            if " - " in full_loc:
                parts = full_loc.split(" - ", 1)
                venue = parts[0].strip()
                location = parts[1].strip()
            else:
                venue = full_loc.strip()

            for m in elem.findall(".//Match"):
                name = m.findtext("Name") or ""
                finish = (m.findtext("FinishString") or "").strip(". ")
                rating = int(m.findtext("Rating") or 0)
                title = m.findtext("TitleName") or ""
                is_champ = title.lower() not in ["", "none"]
                
                t_min = int(m.findtext("TimeMin") or 0)
                t_sec = int(m.findtext("TimeSec") or 0)
                
                if t_min == 0 and t_sec == 0:
                    duration = extract_time_from_finish(finish)
                else:
                    duration = format_duration(t_min, t_sec)

                slots = {int(w.findtext("Slot")): w.findtext("Name").strip() for w in m.findall(".//WrestlerInfo") 
                         if w.findtext("Name") and "(w/" not in w.findtext("Name") and str(w.findtext("Name")).strip().lower() != "none"
                     and not (skip_seconds and (w.findtext("Second") or "").strip() == "true")}
                
                is_draw = any(x in finish.lower() for x in ["draw", "time limit", "no contest"])
                winners = [slots[int(x.text)] for x in m.findall(".//Winners/int") if int(x.text) in slots]
                losers = [slots[int(x.text)] for x in m.findall(".//Losers/int") if int(x.text) in slots]
                
                matches.append({
                    "Show": show, "Datum": date, "Venue": venue, "Location": location,
                    "Match": name, "Stipulation": extract_stipulation(name),
                    "Championship": title, "Teilnehmer": ", ".join(slots.values()),
                    "Winner": ", ".join(winners) if not is_draw else "",
                    "Loser": ", ".join(losers) if not is_draw else "",
                    "Draw": ", ".join(slots.values()) if is_draw else "",
                    "Finish": finish, "Dauer": duration,
                    "Bewertung (Numerisch)": rating, 
                    "Bewertung (Sterne)": get_star_rating(rating),
                    "Anmerkungen": m.findtext("Notes") or "", "IsChampionship": is_champ
                })
            elem.clear()
    return matches


def write_excel(matches, ziel):
    # Speichern
    new_df = pd.DataFrame(matches)
    if not new_df.empty:
        new_df["Championship"] = new_df["Championship"].map(CHAMP_MAP).fillna(new_df["Championship"])
        new_df['Datum'] = pd.to_datetime(new_df['Datum'], errors='coerce').dt.strftime("%Y-%m-%d")
        
        cols = ["Show", "Datum", "Venue", "Location", "Match", "Stipulation", "Championship", 
                "Teilnehmer", "Winner", "Loser", "Draw", "Finish", "Dauer", 
                "Bewertung (Numerisch)", "Bewertung (Sterne)", "Anmerkungen", "IsChampionship"]
        
        for c in cols:
            if c not in new_df.columns: new_df[c] = ""
        
        new_df = new_df[cols]
        
        print(f"Speichere Excel ({len(new_df)} Zeilen) unter {ziel} ...")
        with pd.ExcelWriter(ziel, engine="openpyxl", mode="w") as writer:
            new_df.to_excel(writer, sheet_name="Matches", index=False)
        print("✅ Excel PWA_Sync erfolgreich aktualisiert.")
    
    del matches, new_df
    gc.collect()

if __name__ == "__main__":
    main()
