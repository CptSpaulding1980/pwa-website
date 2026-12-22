import pandas as pd

FACTION_MAP = {
    "Masked Lucha Alliance": ["Cobra III", "Macho Especial", "Blue Spider"],
    "Brutes": ["Mike Hool", "Rampage Rage", "Jack Fury", "Blade", "Skullface Killah"],
    "Ringkampf": ["Timothy Thatcher", "WALTER", "Alexander Wolfe"],
    "Santana Family": ["Felix Santana", "Felix Santana Jr.", "Felix Santana III"],
    "Mysterious Fantasticos": ["Fantasio Fantastico", "Mystery Panther", "Misterio Guerrero", "Theobold Lovecraft", "El Canek", "Grizzlor"],
    "The Young Bucks": ["Matt Jackson", "Nick Jackson"],
    "Blake Twins": ["Elias Blake", "Sammy Blake"],
    "British Strong Style": ["Pete Dunne", "Tyler Bate", "Trent Seven"],
    "The Wolves": ["Davey Richards", "Eddie Edwards"],
}

# Stables, deren Titel nicht allen Mitgliedern gehört: nur diese Wrestler sind Champions.
# Die übrigen bleiben Mitglied (FACTION_MAP/TEAMS_MAP), bekommen aber keine Regentschaft.
# Hendrik, 22.12.2026: Blue Spider gehört zum Stable, Tag Champions sind nur Cobra III und Macho Especial.
TITLE_HOLDERS = {
    "Masked Lucha Alliance": ["Cobra III", "Macho Especial"],
    "Brutes": ["Mike Hool", "Rampage Rage"],
    "Ringkampf": ["Timothy Thatcher", "WALTER"],
    "Mysterious Fantasticos": ["El Canek", "Grizzlor"],
}

# Build reverse mapping: any wrestler → team name (prioritizes longest team name per wrestler)
WRESTLER_TEAM = {}
for team, members in FACTION_MAP.items():
    for m in members:
        if m not in WRESTLER_TEAM or len(team) > len(WRESTLER_TEAM.get(m, '')):
            WRESTLER_TEAM[m] = team

def resolve_team(name):
    """Wrestler, denen eine Regentschaft von `name` gutgeschrieben wird."""
    if name in TITLE_HOLDERS:
        return TITLE_HOLDERS[name]
    if name in FACTION_MAP:
        return FACTION_MAP[name]
    if " & " in name or "," in name:
        return [x.strip() for x in name.replace(" & ", ",").split(",") if x.strip()]
    return [name]

def resolve_champion_for_tag_title(winner_parts):
    """Map tag team winners to their team name. If Winner column already contains team name + members, extract team name."""
    if not winner_parts or len(winner_parts) < 2:
        return " & ".join(sorted(winner_parts)) if winner_parts else None
    # If any part is already a known team name (e.g. "Masked Lucha Alliance"), use it directly
    known_team = next((p for p in winner_parts if p in FACTION_MAP), None)
    if known_team:
        return known_team
    # Otherwise, check if all parts belong to the same known team
    teams = set()
    for p in winner_parts:
        t = WRESTLER_TEAM.get(p)
        if t:
            teams.add(t)
        else:
            teams.add(None)
    if len(teams) == 1 and None not in teams:
        return list(teams)[0]
    return " & ".join(sorted(winner_parts))

import re
import os
import gc
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from pwa_manager_part1 import vacant_to_title

# =============================================================================
# KONFIGURATION
# =============================================================================
BASE_DIR = "/data/nextcloud/"
PFAD_EXCEL_HISTORY = os.path.join(BASE_DIR, "Obsidian/PWA/PWA_History.xlsx")
PFAD_EXCEL_SYNC = os.path.join(BASE_DIR, "Obsidian/PWA/PWA_Sync.xlsx")
PFAD_EDITS_CSV = os.path.join(BASE_DIR, "Obsidian/PWA/Edits.csv")

OBSIDIAN_BASE = os.path.join(BASE_DIR, "Obsidian/PWA")
DIRS = {
    "events": os.path.join(OBSIDIAN_BASE, "Events"),
    "wrestler": os.path.join(OBSIDIAN_BASE, "Wrestler"),
    "teams": os.path.join(OBSIDIAN_BASE, "Teams"),
    "stats": os.path.join(OBSIDIAN_BASE, "Statistiken"),
    "championships": os.path.join(OBSIDIAN_BASE, "Championships"),
    "charts": os.path.join(OBSIDIAN_BASE, "z_Images", "charts"),
    "stipulation_notes": os.path.join(OBSIDIAN_BASE, "Statistiken", "Matcharten"),
    "poster": os.path.join(OBSIDIAN_BASE, "z_Images", "Poster"),
    "00_index": os.path.join(OBSIDIAN_BASE, "00_Index")
}
for d in DIRS.values(): os.makedirs(d, exist_ok=True)

COLOR_RED, COLOR_BLUE, COLOR_GREY, COLOR_WHITE = '#E74C3C', '#3498DB', '#95A5A6', '#ECF0F1'
STAR_MAP = {}
# Built-in star ratings
for _i in range(0, 50): STAR_MAP[_i] = "DUD"
for _i in range(50, 56): STAR_MAP[_i] = "★"
for _i in range(56, 60): STAR_MAP[_i] = "★½"
for _i in range(60, 64): STAR_MAP[_i] = "★★"
for _i in range(64, 68): STAR_MAP[_i] = "★★½"
for _i in range(68, 72): STAR_MAP[_i] = "★★★"
for _i in range(72, 76): STAR_MAP[_i] = "★★★¼"
for _i in range(76, 80): STAR_MAP[_i] = "★★★½"
for _i in range(80, 84): STAR_MAP[_i] = "★★★¾"
for _i in range(84, 88): STAR_MAP[_i] = "★★★★"
for _i in range(88, 92): STAR_MAP[_i] = "★★★★¼"
for _i in range(92, 96): STAR_MAP[_i] = "★★★★½"
for _i in range(96, 100): STAR_MAP[_i] = "★★★★¾"
for _i in range(100, 104): STAR_MAP[_i] = "★★★★★"
STAR_MAP[104] = "★★★★★¼"
STAR_MAP[105] = "★★★★★½"
STAR_MAP[106] = "★★★★★¾"
STAR_MAP[107] = "★★★★★★"

# =============================================================================
# HELPER
# =============================================================================
def get_era_logo(date):
    """Return era-appropriate PWA logo filename based on event year."""
    year = date.year
    if year <= 1989:
        return "PWA_1982-1989.png"
    elif year <= 2018:
        return "PWA_1990-2018.png"
    else:
        return "PWA_2019-ff.png"

def slugify(text): return re.sub(r'[^a-z0-9\-]', '', re.sub(r'[\s_]+', '-', str(text).lower()))
def sanitize_filename(text):
    """Remove characters illegal in filenames across OSes (:, ?, *, ", <, >, |, \, /)."""
    s = str(text)
    for char in ':*?"<>|\\':
        s = s.replace(char, '-')
    s = s.replace('/', '-')
    # Collapse multiple dashes
    s = re.sub(r'-+', '-', s)
    # Strip trailing dashes/spaces
    s = s.strip(' -')
    return s
def clean_name(n): return re.sub(r"(?i)\s+(?:w/|/w)\s*[A-Za-z0-9 _.-]+", "", re.sub(r"\s*\(.*?\)", "", str(n))).strip()

def get_numeric_rating(score):
    """Convert Choke Slam numeric score to human-readable rating (e.g., 100 → 5.00)."""
    try:
        s = int(round(float(score)))
    except (ValueError, TypeError):
        return "-"
    if s in STAR_MAP:
        stars = STAR_MAP[s]
        count = stars.count("★")
        if "¾" in stars: frac = 0.75
        elif "½" in stars: frac = 0.50
        elif "¼" in stars: frac = 0.25
        else: frac = 0
        return f"{count + frac:.2f}"
    if s < 50: return "DUD"
    return f"{s:.0f}"

def get_star_rating(val):
    if pd.isna(val) or val == "": return "?"
    val_str = str(val).strip()
    # Replace old asterisks with unicode stars
    if "*" in val_str or "1/2" in val_str or "1/4" in val_str or "3/4" in val_str:
        val_str = val_str.replace("*", "★").replace("1/2", "½").replace("1/4", "¼").replace("3/4", "¾")
        return val_str
    try:
        ival = int(round(float(val)))
        if ival in STAR_MAP: return STAR_MAP[ival]
        if ival < 50: return "DUD"
        return f"{ival}★"
    except:
        return val_str

KNOWN_TEAMS = set([
    "Brutes", "Blake Twins", "Los Rudos Diablos", "Masked Lucha Alliance",
    "Mysterious Fantasticos", "Veteran Devastators", "Ringkampf", "Invasores"
])

def clean_participants(val):
    if pd.isna(val) or val == "": return ""
    val_str = str(val)
    if val_str.lower() in ("none", "nan"): return ""
    
    # 1. Strip out managers entirely (e.g. w/Lex Rider)
    val_str = re.sub(r'\\(\\s*w/[^)]+\\)', '', val_str, flags=re.IGNORECASE)
    val_str = re.sub(r'(?i)vet\.?\s*devastators', 'Veteran Devastators', val_str)
    # Nur bare "Devastators" ersetzen wenn nicht schon "Veteran Devastators"
    val_str = re.sub(r'(?i)(?<!veteran\s)\bdevastators\b', 'Veteran Devastators', val_str)
    
    # 2. Parse teams with members in parens (e.g. Brutes (Mike Hool & Sullface Killah))
    tokens = []
    def repl(m):
        tokens.append((m.group(1).strip(), m.group(2).strip()))
        return f"__TEAM_{len(tokens)-1}__"

    text_replaced = re.sub(r'([A-Za-z0-9 _-]+?)\s*\(([^)]+)\)', repl, val_str)
    
    parsed = []
    for part in text_replaced.split(','):
        part = part.strip()
        if not part: continue
        
        match = re.search(r'__TEAM_(\d+)__', part)
        if match:
            idx = int(match.group(1))
            team_name, members_str = tokens[idx]
            KNOWN_TEAMS.add(team_name)
            parsed.append(team_name)
            
            members = re.split(r',|&', members_str)
            for m in members:
                if m.strip(): parsed.append(m.strip())
        else:
            if '&' in part:
                parsed.extend([m.strip() for m in part.split('&') if m.strip()])
            else:
                if part.strip(): parsed.append(part.strip())
                
    seen = set()
    deduped = [x for x in parsed if not (x in seen or seen.add(x))]
    return ", ".join(deduped)

def clean_stipulation(val):
    if pd.isna(val) or val == "": return ""
    stips = [s.strip() for s in str(val).split(',')]
    out = []
    for s in stips:
        if not s: continue
        s_low = s.lower()
        if s_low == "texas death": s = "Texas Death Match"
        elif s_low == "ironman": s = "Iron Man"
        elif s_low == "gauntlet": s = "Gauntlet Match"
        elif s_low == "fatal four way": s = "Fatal 4 Way"
        elif s_low == "triple threat match": s = "Triple Threat"
        if s not in out:
            out.append(s)
    return ", ".join(out)



KNOWN_STIPULATIONS = ["Submission", "Last Man Standing", "No Holds Barred", "Street Fight", 
                "Steel Cage", "Tornado", "Elimination Chamber", "Money in the Bank", 
                "Royal Rumble", "Battle Royal", "Triple Threat", "Tag Team", 
                "2 out of 3 Falls", "Beat the Clock", "Three Way", "No Disqualification", 
                "No Count Out", "SWA Rules", "Extreme Rules", "Exploding Landmine Death", 
                "Tables", "Ladder", "Hell in a Cell", "Iron Man", "Mask vs. Mask", 
                "Hair vs. Hair", "Shoot Style", "Gauntlet Match", "Gauntlet", "Texas Death Match", 
                "Texas Death", "Eliminator", "Empty Arena", "Falls Count Anywhere", "Fatal 4 Way", 
                "Fatal Four Way", "TLC", "First Blood", "Ironman", "Lumberjack", "Casket", 
                "Buried Alive", "Handicap", "I Quit"]

KNOWN_CHAMPIONSHIPS = ["PWA World Heavyweight Championship", "PWA World Tag Team Championship", 
                    "PWA Junior Heavyweight Championship", "PWA International Championship",
                    "PWA World Title", "PWA Junior Heavyweight Title", "PWA International Title",
                    "PWA World Tag Team Title", "NWA World Heavyweight Championship", 
                    "ROH World Championship", "ROH World Title"]

def extract_missing_links(text):
    found = []
    text_lower = str(text).lower()
    for s in KNOWN_STIPULATIONS:
        if s.lower() in text_lower: found.append(s)
    for c in KNOWN_CHAMPIONSHIPS:
        if c.lower() in text_lower: found.append(c)
    return found

def smart_link_safe(text, participants_str, stipulation=None, championship=None):
    if pd.isna(text): return ""
    text = str(text)
    
    parts = []
    if pd.notna(participants_str):
        parts.extend([p.strip() for p in str(participants_str).split(',') if p.strip() and p.strip().lower() not in ("none", "nan") and len(p.strip()) > 2])
    
    if stipulation and pd.notna(stipulation):
        parts.extend([s.strip() for s in str(stipulation).split(',') if s.strip()])
        
    if championship and pd.notna(championship):
        parts.append(str(championship).strip())
        
    # Auto-extract from match text
    parts.extend(extract_missing_links(text))
        
    parts = sorted(set(parts), key=len, reverse=True)
    
    def replace_parts(s):
        # We replace the longest first.
        # But to prevent double linking, we use a placeholder mechanism.
        # However, a simpler way is to compile a regex of ALL parts.
        if not parts: return s
        
        # Sort by length, reverse
        escaped_parts = [re.escape(p) for p in parts]
        # Match any of the parts, ensuring word boundaries but tolerant to Jr. etc.
        # Since we use | it will greedily match the longest if ordered properly.
        pattern = r"(?<![a-zA-Z0-9])(" + "|".join(escaped_parts) + r")(?![a-zA-Z0-9])"
        
        # Just use re.sub with a function
        return re.sub(pattern, lambda m: f"[[{m.group(1)}]]", s)

    tokens = re.split(r'(\[\[.*?\]\])', text)
    out = []
    for token in tokens:
        if token.startswith("[["): 
            out.append(token)
        else:
            out.append(replace_parts(token))
            
    res = "".join(out)
    return res

def generate_donut(name, w, l, d):
    total = w + l + d
    if total == 0: return ""
    fname = f"{slugify(name)}_donut.png"
    fpath = os.path.join(DIRS['charts'], fname)
    labels, sizes, colors = [], [], []
    if w > 0: labels.append('Wins'); sizes.append(w); colors.append(COLOR_RED)
    if l > 0: labels.append('Losses'); sizes.append(l); colors.append(COLOR_BLUE)
    if d > 0: labels.append('Draws'); sizes.append(d); colors.append(COLOR_GREY)
    
    plt.figure(figsize=(4, 4))
    plt.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%', startangle=90, pctdistance=0.85, 
            wedgeprops=dict(width=0.4, edgecolor='white'), textprops={'color': COLOR_WHITE, 'weight': 'bold'})
    plt.title(f"Record: {w}-{l}-{d}", color=COLOR_WHITE, fontsize=14, weight='bold')
    plt.gca().patch.set_alpha(0); plt.gcf().patch.set_alpha(0)
    plt.tight_layout()
    plt.savefig(fpath, transparent=True, dpi=100)
    plt.close(); plt.clf()
    return f"![[{fname}]]"

def normalize_title(matchdict):
    title = matchdict.get('Championship', '') or matchdict.get('Match', '')
    if not title or str(title).lower() == 'nan': return None
    known_titles = ["PWA World Heavyweight Championship", "PWA World Tag Team Championship", 
                    "PWA Junior Heavyweight Championship", "PWA International Championship"]
    for t in known_titles:
        if t.lower() in str(title).lower(): return t
    return None

def parse_champion_from_match(match_str):
    if "vacant" in str(match_str).lower(): return "Vacant"
    # Remove member-lists in parens that immediately precede (c), e.g. "The Young Bucks (Matt Jackson & Nick Jackson) (c)"
    cleaned = re.sub(r'\([^)]+\)\s*(?=\(c\))', '', str(match_str))
    match = re.search(r"([\w&'\-]+(?:\s+[\w&'\-]+)*)\s*\(c\)", cleaned, re.IGNORECASE)
    if match: return clean_name(match.group(1))
    return None

def parse_list(row, col): 
    return [clean_name(x) for x in str(row.get(col, '')).split(',') if x.strip()]

# =============================================================================
# MAIN
# =============================================================================
def main():
    print("🚀 Starte PWA Markdown Generierung (Part 2)...")
    if not os.path.exists(PFAD_EXCEL_HISTORY) or not os.path.exists(PFAD_EXCEL_SYNC):
        print(f"❌ Fehler: Eine der Excel-Dateien fehlt!")
        return
    try:
        # Handle both 'Matches' and 'Sheet1' for History
        try:
            df_history = pd.read_excel(PFAD_EXCEL_HISTORY, sheet_name="Matches")
        except:
            df_history = pd.read_excel(PFAD_EXCEL_HISTORY, sheet_name="Sheet1")
        df_sync = pd.read_excel(PFAD_EXCEL_SYNC, sheet_name="Matches")
        df = pd.concat([df_history, df_sync], ignore_index=True)
    except Exception as e:
        print(f"❌ Fehler beim Einlesen der Excel-Dateien: {e}")
        return

    # --- Dedup-Logik: PWA_History-Zeilen ersetzen Sync-Zeilen, aber POSITION aus Sync bleibt ---
    def _normalize_match_name(name):
        if pd.isna(name):
            return ''
        return re.sub(r'\s+', ' ', str(name)).strip().lower()

    df_history['_date_key'] = df_history['Datum'].astype(str).str.strip().str[:10]
    df_history['_match_key'] = df_history['Match'].apply(_normalize_match_name)
    df_history['_src'] = 'history'

    df_sync['_date_key'] = df_sync['Datum'].astype(str).str.strip().str[:10]
    df_sync['_match_key'] = df_sync['Match'].apply(_normalize_match_name)
    df_sync['_src'] = 'sync'

    # Build lookup: (date_key, match_key) → history row
    hist_lookup = {}
    for _, row in df_history.iterrows():
        key = (row['_date_key'], row['_match_key'])
        if key not in hist_lookup:
            hist_lookup[key] = row

    before_dedup = len(df_sync)
    # Iterate through sync IN ORDER, replacing with history data where available
    rows_out = []
    replaced = 0
    seen = set()
    for _, sync_row in df_sync.iterrows():
        key = (sync_row['_date_key'], sync_row['_match_key'])
        if key in seen:
            continue
        seen.add(key)
        if key in hist_lookup:
            # Use PWA_History version but keep the sync row's position
            hr = hist_lookup[key]
            # Use history data for all columns except internal keys
            for col in df_sync.columns:
                if col in hr.index and col not in ('_date_key', '_match_key', '_src'):
                    sync_row[col] = hr[col]
            replaced += 1
        rows_out.append(sync_row)

    df = pd.DataFrame(rows_out)
    after_dedup = len(df)
    dup_count = before_dedup - after_dedup + replaced
    if dup_count > 0:
        print(f"  ❌ {replaced} Sync-Zeilen mit PWA_History-Daten überschrieben, {before_dedup - after_dedup} Duplikate entfernt — {after_dedup} Matches")
    else:
        print(f"  ✅ Keine Duplikate — {after_dedup} Matches")

    df = df.drop(columns=['_date_key', '_match_key', '_src'])

    # --- Keine Neusortierung! Reihenfolge aus PWA_Sync bleibt 1:1 erhalten ---
    # Merge-Sync hat bereits korrekt sortiert (NAWA → PWA_History → PWA_Export)
    # Datum als konsistenten String speichern
    df['Datum'] = pd.to_datetime(df['Datum'], errors='coerce')
    df['Datum'] = df['Datum'].apply(lambda x: x.strftime('%Y-%m-%d') if pd.notna(x) else '')

    # --- Merged DataFrame zurück in FPWW Sync speichern ---
    print("Speichere merged DataFrame zurück in PWA_Sync.xlsx...")
    merged_cols = list(df.columns)
    df.to_excel(PFAD_EXCEL_SYNC, sheet_name="Matches", index=False, columns=merged_cols)
    print(f"  ✅ {len(df)} Matches in PWA_Sync.xlsx gespeichert")

    # Nextcloud Scan nach dem Speichern
    import subprocess
    print("Führe Nextcloud Scan durch...")
    scan_result = subprocess.run(
        'docker exec -u www-data nextcloud-app php occ files:scan hendrik --path="/hendrik/files/Obsidian/PWA" 2>&1 | tail -3',
        shell=True, capture_output=True, text=True
    )
    print(scan_result.stdout.strip())

    df.columns = [c.strip() for c in df.columns]
    df['Datum'] = pd.to_datetime(df['Datum'], errors='coerce')
    if 'Match' in df.columns:
        df['Match'] = df['Match'].astype(str).str.replace(r'(?i)vet\.?\s*devastators', 'Veteran Devastators', regex=True)
        df['Match'] = df['Match'].astype(str).str.replace(r'(?i)\bdevastators\b', 'Veteran Devastators', regex=True)
        df['Match'] = df['Match'].apply(vacant_to_title)  # erst hier: PWA_Sync/PWA_History behalten den Originalnamen
    df = df.dropna(subset=['Datum'])
    max_date = df['Datum'].max()
    
    # --- NEW COMPREHENSIVE ROW-LEVEL CLEANUP ---
    TEAMS_MAP = {
        "Brutes": ["Mike Hool", "Rampage Rage", "Skullface Killah", "Jack Fury", "Blade"],
        "Blake Twins": ["Sammy Blake", "Elias Blake"],
        "Los Rudos Diablos": ["El Experto", "Diablo Blanco", "L.A. Park", "Pentagón Jr.", "Rey Fénix", "Allen Hawkins", "Golden Grappler"],
        "Masked Lucha Alliance": ["Cobra", "Cobra III", "Macho Especial", "Blue Spider", "El Canek"],
        "Mysterious Fantasticos": ["Fantasio Fantastico", "Mystery Panther", "Misterio Guerrero"],
        "Veteran Devastators": ["Montgomery Hayes", "Keith Rowans", "The Gatekeeper", "Fabrizio Tiziano", "Mackenzie Bergeron", "Blue Blazer Jr.", "Elias Blake"],
        "Ringkampf": ["Timothy Thatcher", "WALTER", "Alexander Wolfe", "Ilja Dragunov"],
        "Invasores": ["Jupiter Solar", "Neptune Tritano"]
    }
    
    # Pre-parse to dynamically learn teams
    for idx, r in df.iterrows():
        m_str = str(r.get('Match', ''))
        row_teams = set()
        for t_name in KNOWN_TEAMS:
            if t_name in m_str: row_teams.add(t_name)
        # Find Team (A & B)
        for m in re.finditer(r'([A-Za-z0-9 _-]+?)\s*\(([^)]+)\)', m_str):
            t_name = m.group(1).strip()
            members_str = m.group(2)
            # Make sure it's not a manager or champion tag
            if members_str.lower().startswith('w/') or members_str.lower() == 'c': continue
            if '&' in members_str or ',' in members_str:
                m_list = [clean_name(x) for x in re.split(r',|&', members_str) if x.strip()]
                existing = TEAMS_MAP.get(t_name, [])
                for m_item in m_list:
                    if m_item not in existing: existing.append(m_item)
                TEAMS_MAP[t_name] = existing
                KNOWN_TEAMS.add(t_name)
                
    # Now process each row
    for idx, r in df.iterrows():
        m_str = str(r.get('Match', ''))
        row_teams = set()
        for t_name in KNOWN_TEAMS:
            if t_name in m_str: row_teams.add(t_name)
        
        # 1. Extract managers to exclude
        managers = []
        for m in re.finditer(r'\(\s*(?:w/|/w)\s*([^)]+)\)', m_str, flags=re.IGNORECASE):
            mgrs_str = m.group(1)
            mgr_names = [clean_name(x) for x in re.split(r',|&', mgrs_str) if x.strip()]
            managers.extend(mgr_names)
            
        m_str_no_parens = re.sub(r'\(\s*(?:w/|/w)\s*[^)]+\)', '', m_str, flags=re.IGNORECASE)
        for m in re.finditer(r'(?:^|\s)(?:w/|/w)\s*([A-Za-z0-9 _.-]+)', m_str_no_parens, flags=re.IGNORECASE):
            mgrs_str = m.group(1)
            mgr_names = [clean_name(x) for x in re.split(r',|&', mgrs_str) if x.strip()]
            managers.extend(mgr_names)
            
        # If the manager is a known team, also exclude its members
        for mn in list(managers):
            if mn in TEAMS_MAP and TEAMS_MAP[mn]:
                managers.extend(TEAMS_MAP[mn])
        # 2. Helper to process a column (Winner, Loser, Teilnehmer, Draw)
        def process_col(col_name):
            val = r.get(col_name, '')
            if pd.isna(val) or str(val).strip() == "": return ""
            # Split by comma
            parts = [clean_name(x) for x in str(val).split(',') if x.strip()]
            
            # Remove managers
            parts = [p for p in parts if p not in managers]
            
            # Add teams if all their members are in this list
            # Or if the team name itself is already in the list
            final_parts = list(parts)
            for t_name, t_members in TEAMS_MAP.items():
                if t_name in parts: continue
                # If we know the members, check if they are all present
                if t_members and all(m in parts for m in t_members):
                    final_parts.append(t_name)
                elif t_name in row_teams and any(m in parts for m in t_members):
                    final_parts.append(t_name)
                    
            return ", ".join(final_parts)

        df.at[idx, 'Teilnehmer'] = process_col('Teilnehmer')
        if 'Winner' in df.columns: df.at[idx, 'Winner'] = process_col('Winner')
        if 'Loser' in df.columns: df.at[idx, 'Loser'] = process_col('Loser')
        if 'Draw' in df.columns: df.at[idx, 'Draw'] = process_col('Draw')
        
    if 'Stipulation' in df.columns:
        df['Stipulation'] = df['Stipulation'].apply(clean_stipulation)
            
    # Normalize stars
    if 'Bewertung (Sterne)' in df.columns:
        df['Bewertung (Sterne)'] = df.apply(lambda r: get_star_rating(r['Bewertung (Sterne)']) if pd.notna(r['Bewertung (Sterne)']) and str(r['Bewertung (Sterne)']).strip() != "" else get_star_rating(r.get('Bewertung (Numerisch)', '')), axis=1)


    print(f"-> {len(df)} valide Matches geladen.")
    
    edits = {}
    if os.path.exists(PFAD_EDITS_CSV):
        try:
            edits_df = pd.read_csv(PFAD_EDITS_CSV)
            for _, row in edits_df.iterrows():
                if "Name" in row and pd.notna(row["Name"]):
                    edits[str(row["Name"]).strip().lower()] = row.to_dict()
        except: pass

    # 1. EVENTS
    print("Generiere Events...")
    for (d, show), group in df.groupby(["Datum", "Show"]):
        d_str = d.strftime("%Y-%m-%d")
        safe_show = sanitize_filename(str(show).strip())
        fname = os.path.join(DIRS['events'], f"{d_str} - {safe_show}.md")
        venue = group.iloc[0]['Venue'] if 'Venue' in group.columns and pd.notna(group.iloc[0]['Venue']) else ""
        location = group.iloc[0]['Location'] if 'Location' in group.columns and pd.notna(group.iloc[0]['Location']) else ""
        
        with open(fname, "w", encoding="utf-8") as f:
            f.write(f"---\ndg-publish: true\ntitle: \"{safe_show}\"\ndate: \"{d_str}\"\npromotion: PWA\n")
            era_logo = get_era_logo(d)
            f.write(f"venue: \"{venue}\"\nlocation: \"{location}\"\nimage: \"/z_Images/{era_logo}\"\ntype: event\nmatches:\n")
            for _, r in group.iterrows():
                name_clean = str(r["Match"]).replace('"', '\\"')
                finish_val = str(r.get("Finish","")).replace('"', '\\"')
                rating_val = str(r.get("Bewertung (Sterne)","?"))
                f.write(f'  - name: "{name_clean}"\n    finish: "{finish_val}"\n    rating: "{rating_val}"\n')
            f.write(f"---\n# <img src=\"/z_Images/{era_logo}\" width=\"60\" style=\"vertical-align:bottom\"> {safe_show}\n")
            # Poster + Event-Metadaten in zwei-spaltiger Tabelle
            poster_file = f"{d_str} - {safe_show}.png"
            poster_full = os.path.join(DIRS['poster'], poster_file)
            meta_lines = [f"**Date:** {d_str}"]
            if venue:
                meta_lines.append(f"**Venue:** {venue}")
            if location:
                meta_lines.append(f"**Location:** {location}")
            if os.path.exists(poster_full):
                f.write(f"\n| | |\n|---|---|\n")
                f.write(f'| <img src="/z_Images/Poster/{poster_file}" width="200"> | {"<br>".join(meta_lines)} |\n')
            else:
                f.write("\n".join(meta_lines) + "\n")
            f.write("\n## Matches\n| # | Match | Finish | Time | Rating | Rating (★) |\n|---|---|---|---|---|---|\n")
            footnotes = []
            for i, (_, r) in enumerate(group.iterrows(), 1):
                m_link = smart_link_safe(r['Match'], r.get('Teilnehmer', ''), r.get('Stipulation', ''), r.get('Championship', ''))
                r_num = int(r.get('Bewertung (Numerisch)', 0)) if pd.notna(r.get('Bewertung (Numerisch)', 0)) and str(r.get('Bewertung (Numerisch)', '')).strip() != '' else '-'
                r_star = r.get('Bewertung (Sterne)', '?') or get_star_rating(r.get('Bewertung (Numerisch)', 0))
                
                note = str(r.get('Anmerkungen', '')).strip()
                note_ref = ""
                if note and note.lower() != 'nan':
                    fn_num = len(footnotes) + 1
                    note_ref = f" [^{fn_num}]"
                    note_clean = re.sub(r'\n+', ' ', note).strip()
                    footnotes.append((fn_num, note_clean))
                
                f.write(f"| {i} | {m_link}{note_ref} | {r.get('Finish','')} | {r.get('Dauer','0:00')} | {r_num} | {r_star} |\n")
            
            if footnotes:
                f.write("\n## Anmerkungen\n\n")
                for fn_num, note in footnotes:
                    f.write(f"[^{fn_num}]: {note}\n")


    # Events.md Index — immer neu generieren (überschreiben)
    print("Generiere Events.md Index...")
    events_md_path = os.path.join(OBSIDIAN_BASE, "00_Index", "Events.md")
    with open(events_md_path, "w", encoding="utf-8") as fm:
        fm.write("---\ntags: [events, index]\ndg-publish: true\n---\n\n# Events\n\n")
        fm.write("| Date | Event | Main Event | Winner | Rating |\n|------|-------|------------|--------|--------|\n")
        for (d, show), group in sorted(df.groupby(["Datum", "Show"]), key=lambda x: x[0][0]):
            d_str = d.strftime("%Y-%m-%d")
            safe_show = sanitize_filename(str(show).strip())
            main_event = group.iloc[-1]
            me_match = smart_link_safe(main_event.get('Match', ''), main_event.get('Teilnehmer', ''), main_event.get('Stipulation', ''), main_event.get('Championship', ''))
            me_winner = smart_link_safe(main_event.get('Winner', ''), main_event.get('Winner', ''))
            me_rating = main_event.get('Bewertung (Sterne)', '?')
            fm.write(f"| [[{d_str} - {safe_show}]] | {safe_show} | {me_match} | {me_winner} | {me_rating} |\n")
    # 2. CHAMPIONSHIPS

    print("Generiere Championships...")
    championship_matches = {}
    for _, m in df.iterrows():
        title = normalize_title(m)
        if title: championship_matches.setdefault(title, []).append(m)
    
    all_champs_data = {} 
    wrestler_titles = {}
    _hist_dates = pd.to_datetime(df_history['Datum'], errors='coerce').dropna()
    history_start = _hist_dates.min() if len(_hist_dates) else None  # Beginn des festen Kerns (PWA_History)
    
    def get_true_end_date(champion, start_date, vacate_match_date):
        if not champion or champion == "Vacant": return vacate_match_date, "Vacated"
        
        champ_parts = [p.strip() for p in champion.replace("&", ",").split(",") if p.strip()]
        if not champ_parts: return vacate_match_date, "Vacated"
        p1 = champ_parts[0]
        
        mask = (df['Datum'] >= start_date) & (df['Datum'] <= vacate_match_date) & (
            df['Teilnehmer'].str.contains(p1, na=False, case=False) | 
            df['Winner'].str.contains(p1, na=False, case=False) | 
            df['Loser'].str.contains(p1, na=False, case=False)
        )
        period_matches = df[mask].sort_values('Datum')
        
        if period_matches.empty:
            return vacate_match_date, "Vacated"
            
        for _, r in period_matches.iterrows():
            notes = str(r.get('Anmerkungen', '')).lower()
            if any(kw in notes for kw in ['verletzt', 'vakant', 'vacant', 'broken', 'verletzung']):
                return r['Datum'], r['Show']
                
        last_m = period_matches.iloc[-1]
        return last_m['Datum'], last_m['Show']

    for title, matches in championship_matches.items():
        reigns = []; current = "Vacant"; start_d = None; start_ev = None; defs = 0; last_def = None; last_def_ev = None
        matches = sorted(matches, key=lambda x: x['Datum'])
        last_match_date = None
        
        for m in matches:
            w_raw = clean_name(m.get('Winner',''))
            w_parts = [p.strip() for p in w_raw.split(',') if p.strip()]
            winner = None
            # For tag team titles, resolve to faction name if all winners belong to one known team
            if 'Tag Team' in str(m.get('Championship', '')):
                winner = resolve_champion_for_tag_title(w_parts)
            elif len(w_parts) > 1:
                winner = " & ".join(sorted(w_parts))
            elif len(w_parts) == 1:
                winner = w_parts[0]
            
            match_str = str(m.get('Match','')); finish_str = str(m.get('Finish','')).lower(); date = m['Datum']
            champ_before = parse_champion_from_match(match_str)
            # "Cobra III & Macho Especial (c)" ist derselbe Champion wie "Masked Lucha Alliance (c)"
            if champ_before and '&' in champ_before and 'Tag Team' in str(m.get('Championship', '')):
                champ_before = resolve_champion_for_tag_title([p.strip() for p in champ_before.split('&') if p.strip()])
            is_vacant_match = "(vacant)" in match_str.lower() or "(vakant)" in match_str.lower()
            if not champ_before and not is_vacant_match: champ_before = current
            
            # Vacancy
            if is_vacant_match and current != "Vacant":
                end_date, end_ev = get_true_end_date(current, start_d, date)
                reigns.append({'champion': current, 'start': start_d, 'start_event': start_ev, 'end': end_date, 'end_event': end_ev, 'defenses': defs})
                # Store for the team
                wrestler_titles.setdefault(current, []).append({'title': title, 'start': start_d, 'end': end_date, 'defs': defs})
                # Store for individual wrestlers if it's a team/faction
                for _p in resolve_team(current):
                    if _p != current:
                        wrestler_titles.setdefault(_p, []).append({'title': title, 'start': start_d, 'end': end_date, 'defs': defs})
                if end_date != date:
                    reigns.append({'champion': "Vacant", 'start': end_date, 'start_event': "Vacated", 'end': date, 'end_event': m['Show'], 'defenses': 0})
                current = "Vacant"; start_d = date; start_ev = m['Show']; defs = 0
            
            # Lücke zwischen PWA Classic (MotW, vor PWA_History) und PWA_History: nennt das erste Titelmatch ab
            # PWA_History einen anderen Champion (c) als den letzten Classic-Champion, endet dessen Regentschaft
            # zu unbekanntem Datum (z. B. Dory Funk Jr. 1982 → Big Dragon 1993). Nur an dieser Nahtstelle.
            explicit_champ = parse_champion_from_match(match_str)
            if (not is_vacant_match and explicit_champ and explicit_champ != "Vacant"
                    and current not in ("Vacant", explicit_champ) and start_d is not None
                    and history_start is not None and start_d < history_start <= date):
                gap = {'end_unknown': True}
                reigns.append({'champion': current, 'start': start_d, 'start_event': start_ev, 'end': date, 'end_event': None, 'defenses': defs, **gap})
                wrestler_titles.setdefault(current, []).append({'title': title, 'start': start_d, 'end': date, 'defs': defs, **gap})
                for _p in resolve_team(current):
                    if _p != current:
                        wrestler_titles.setdefault(_p, []).append({'title': title, 'start': start_d, 'end': date, 'defs': defs, **gap})
                current = "Vacant"; start_d = None; start_ev = None; defs = 0; last_def = None; last_def_ev = None

            # Logic
            new_champ = current
            if is_vacant_match:
                if winner:
                    if "disqualification" in finish_str or " dq " in finish_str.lower() or " dq" in finish_str.lower() or finish_str.lower().endswith("dq") or "count out" in finish_str or "ring out" in finish_str or "no contest" in finish_str:
                        new_champ = "Vacant"
                    else:
                        new_champ = winner
            elif champ_before and champ_before != "Vacant":
                if winner == champ_before:
                    new_champ = champ_before; defs += 1; last_def = date; last_def_ev = m["Show"]
                elif winner:
                    if "disqualification" in finish_str or " dq " in finish_str.lower() or " dq" in finish_str.lower() or finish_str.lower().endswith("dq") or "count out" in finish_str or "draw" in finish_str or "ring out" in finish_str or "no contest" in finish_str:
                        new_champ = champ_before; defs += 1; last_def = date; last_def_ev = m["Show"]
                    else: new_champ = winner
            
            if new_champ != current:
                if current != "Vacant" or start_d is not None:
                    reigns.append({'champion': current, 'start': start_d, 'start_event': start_ev, 'end': date, 'end_event': m['Show'], 'defenses': defs})
                if current != "Vacant":
                    wrestler_titles.setdefault(current, []).append({'title': title, 'start': start_d, 'end': date, 'defs': defs})
                    for _p in resolve_team(current):
                        if _p != current:
                            wrestler_titles.setdefault(_p, []).append({'title': title, 'start': start_d, 'end': date, 'defs': defs})
                current = new_champ; start_d = date; start_ev = m['Show']; defs = 0; last_def = None; last_def_ev = None
            last_match_date = date
                
        if current != "Vacant":
            reigns.append({'champion': current, 'start': start_d, 'start_event': start_ev, 'end': None, 'end_event': None, 'defenses': defs})
            wrestler_titles.setdefault(current, []).append({'title': title, 'start': start_d, 'end': None, 'defs': defs})
            for _p in resolve_team(current):
                if _p != current:
                    wrestler_titles.setdefault(_p, []).append({'title': title, 'start': start_d, 'end': None, 'defs': defs})
            
        merged = []
        for r in reigns:
            if merged and merged[-1]['champion'] == r['champion']:
                merged[-1]['end'] = r['end']
                merged[-1]['defenses'] = merged[-1].get('defenses', 0) + r.get('defenses', 0)
            else: merged.append(r)
        reigns = merged
        
        all_champs_data[title] = {'reigns': reigns, 'current_champion': current, 'last_def': last_def, 'start': start_d, 'defs': defs}
        
        safe_title = sanitize_filename(str(title).strip())
        fname = os.path.join(DIRS['championships'], f"{safe_title}.md")
        with open(fname, "w", encoding="utf-8") as f:
            # Frontmatter + Image + Heading
            img_file = f"{title}.png"
            f.write(f"---\ndg-publish: true\ntitle: \"{title}\"\ntype: championship\nimage: \"/z_Images/Championships/{img_file}\"\n---\n\n")
            f.write(f"# <img src=\"/z_Images/Championships/{img_file}\" width=\"175\" style=\"vertical-align:bottom\"> {title}\n\n")
            if current != "Vacant":
                days = (max_date - start_d).days if start_d else 0
                s_ev_str = f" ({sanitize_filename(str(start_ev).strip())}" if start_ev else ""
                s_str = start_d.strftime('%Y-%m-%d') + s_ev_str if start_d else '?'
                if last_def:
                    ld_ev_str = f" ({sanitize_filename(str(last_def_ev).strip())})" if last_def_ev else ""
                    ld_str = last_def.strftime('%Y-%m-%d') + ld_ev_str
                else:
                    ld_str = "None"
                holders = " (" + " & ".join(f"[[{h}]]" for h in TITLE_HOLDERS[current]) + ")" if current in TITLE_HOLDERS else ""
                f.write(f"Current Champion: **[[{current}]]**{holders}\n- Won: {s_str} ({days} Days)\n- Defenses: {defs}\n- Last Defense: {ld_str}\n\n")
            else: f.write("Vacant\n\n")
            f.write("## History\n| Champion | Won | Lost | Days | Defenses |\n|---|---|---|---|---|\n")
            for r in reversed(reigns):
                s_s = r['start'].strftime('%Y-%m-%d') if r['start'] else '?'
                e_s = r['end'].strftime('%Y-%m-%d') if r['end'] else 'Current'
                d_val = ((r['end'] or max_date) - r['start']).days if r['start'] else 0
                if r.get('end_unknown'):
                    e_s, d_val = '?', '?'  # Ende nicht überliefert (Lücke zwischen den Aufzeichnungen)
                f.write(f"| [[{r['champion']}]] | {s_s} | {e_s} | {d_val} | {r['defenses']} |\n")
            
            f.write("\n## Title Matches\n| Date | Show | Match | Rating | Rating (★) |\n|---|---|---|---|---|\n")
            champ_footnotes = []
            for m in reversed(matches):
                d_s = m['Datum'].strftime('%Y-%m-%d')
                event_safe = sanitize_filename(str(m['Show']).strip())
                show_link = f"[[{d_s} - {event_safe}\\|{event_safe}]]"
                match_text = smart_link_safe(m['Match'], m.get('Teilnehmer', ''), m.get('Stipulation', ''), m.get('Championship', ''))
                r_num = int(m.get('Bewertung (Numerisch)', 0)) if pd.notna(m.get('Bewertung (Numerisch)')) and str(m.get('Bewertung (Numerisch)', '')).strip() != '' else '-'
                r_star = get_star_rating(m.get('Bewertung (Numerisch)', 0)) if pd.notna(m.get('Bewertung (Numerisch)')) and str(m.get('Bewertung (Numerisch)', '')).strip() != '' else m.get('Bewertung (Sterne)', '?')
                
                note = str(m.get('Anmerkungen', '')).strip()
                note_ref = ""
                if note and note.lower() != 'nan':
                    fn_num = len(champ_footnotes) + 1
                    note_ref = f" [^{fn_num}]"
                    note_clean = re.sub(r'\n+', ' ', note).strip()
                    champ_footnotes.append((fn_num, note_clean))
                
                f.write(f"| {d_s} | {show_link} | {match_text}{note_ref} | {r_num} | {r_star} |\n")
            
            if champ_footnotes:
                f.write("\n## Anmerkungen\n\n")
                for fn_num, note in champ_footnotes:
                    f.write(f"[^{fn_num}]: {note}\n")

    # 3. WRESTLER (Enhanced Stats)
    print("Generiere Wrestler...")
    wrestlers = {} # Sammle Stats pro Wrestler
    for idx, r in df.iterrows():
        parts = [clean_name(p) for p in str(r.get('Teilnehmer','')).split(',') if p.strip()]
        winners = parse_list(r, 'Winner'); losers = parse_list(r, 'Loser')
        match_date = r['Datum']
        rating = r.get('Bewertung (Numerisch)', 0)
        
        for name in parts:
            if not name: continue
            if name not in wrestlers:
                wrestlers[name] = {'matches': [], 'wins': 0, 'losses': 0, 'draws': 0, 'opponents': {}, 'partners': {}}
            
            stats = wrestlers[name]
            result = 'draw'
            if name in winners: result = 'win'; stats['wins'] += 1
            elif name in losers: result = 'loss'; stats['losses'] += 1
            else: stats['draws'] += 1
            
            if result == 'win': opps = [p for p in losers if p!=name]; parts_p = [p for p in winners if p!=name]
            elif result == 'loss': opps = [p for p in winners if p!=name]; parts_p = [p for p in losers if p!=name]
            else: opps = [p for p in parts if p!=name]; parts_p = []
            
            for o in opps: stats['opponents'][o] = stats['opponents'].get(o, 0) + 1
            for p in parts_p: stats['partners'][p] = stats['partners'].get(p, 0) + 1
            
            stats['matches'].append({
                'date': match_date, 'event': r['Show'], 'match': r['Match'], 'result': result, 
                'rating': rating, 'finish': r.get('Finish', ''),
                'participants': r.get('Teilnehmer', ''),
                'stipulation': r.get('Stipulation', ''),
                'championship': r.get('Championship', '')
            })

    cnt = 0
    for name, stats in sorted(wrestlers.items()):
        chart_md = generate_donut(name, stats['wins'], stats['losses'], stats['draws'])
        info = edits.get(name.lower(), {})
        
        # Facts
        nemesis = max(stats['opponents'], key=stats['opponents'].get) if stats['opponents'] else "None"
        partner = max(stats['partners'], key=stats['partners'].get) if stats['partners'] else "None"
        top_match = sorted(stats['matches'], key=lambda x: x['rating'], reverse=True)[0] if stats['matches'] else None
        
        # Form (Last 5)
        last_5 = sorted(stats['matches'], key=lambda x: x['date'], reverse=True)[:5]
        form_text = ""
        for m in last_5:
            icon = "✅" if m['result']=='win' else "❌" if m['result']=='loss' else "⚪️"
            d_s = m['date'].strftime('%Y-%m-%d')
            link = f"[[{d_s} - {sanitize_filename(str(m['event']).strip())}]]"
            form_text += f"{icon} **{m['result'].title()}:** {m['match']} ({link})<br>"
            
        facts_text = f"**Nemesis:** [[{nemesis}]]<br>**Best Partner:** [[{partner}]]"
        if top_match:
            facts_text += f"<br>**Best Match:** {top_match['rating']}% ({top_match['match']})"
            
        target_dir = DIRS['teams'] if name in KNOWN_TEAMS else DIRS['wrestler']
        safe_name = sanitize_filename(str(name).strip())
        fname = os.path.join(target_dir, f"{safe_name}.md")
        img_path = f"/z_Images/Wrestler/{name.replace(' ','_')}.png"
        
        with open(fname, "w", encoding="utf-8") as f:
            f.write(f"---\ndg-publish: true\ntitle: \"{name}\"\n---\n\n# {name}\n\n")
            
            if name in KNOWN_TEAMS:
                members = TEAMS_MAP.get(name, [])
                if "Brutes" in name: print("DEBUG Brutes members:", members)
                if name == "Brutes": print("DEBUG Brutes members:", members)
                img_html = ""
                for m in members:
                    m_img = f"/z_Images/Wrestler/{m.replace(' ','_')}.png"
                    img_html += f'<img src="{m_img}" width="150" style="border-radius: 8px; object-fit: cover;">\n  '
                
                f.write(f'<div style="display: flex; gap: 15px; align-items: flex-start; flex-wrap: wrap;">\n  {img_html}\n</div>\n\n')
                f.write("### Members\n")
                if members:
                    for m in members:
                        f.write(f"- [[{m}]]\n")
                else:
                    f.write("- Unknown\n")
                f.write("\n")
            else:
                f.write(f'<div style="display: flex; gap: 20px; align-items: flex-start;">\n  <img src="{img_path}" width="250" style="border-radius: 8px;">\n')
                f.write(f'  <div>\n    <p><b>Height:</b> {info.get("Height","?")}</p>\n    <p><b>Weight:</b> {info.get("Weight","?")}</p>\n    <p><b>Finisher:</b> {info.get("Finisher","?")}</p>\n  </div>\n</div>\n\n')
            
            f.write(f"## Advanced Stats\n| Record | Form | Facts |\n|:---:|---|---|\n")
            f.write(f"| {chart_md} | {form_text} | {facts_text} |\n\n")

            # current titles logic
            past = wrestler_titles.get(name, [])
            if name in KNOWN_TEAMS:
                past = [t for t in past if "tag team" in t['title'].lower() or "trios" in t['title'].lower()]
                
            if past:
                f.write("## Championship History\n| Title | Won | Lost | Days | Defenses |\n|---|---|---|---|---|\n")
                for pt in sorted(past, key=lambda x: (x['end'] is None, x['start']), reverse=True):
                    if pt['end'] is None:
                        end_date = pd.Timestamp.now()
                        es = "Current"
                    else:
                        end_date = pt['end']
                        es = end_date.strftime('%Y-%m-%d')
                    
                    if pt['start']:
                        days = (end_date - pt['start']).days
                        ss = pt['start'].strftime('%Y-%m-%d')
                    else:
                        days = 0
                        ss = "?"
                    if pt.get('end_unknown'):
                        es, days = "?", "?"
                        
                    f.write(f"| [[{pt['title']}]] | {ss} | {es} | {days} | {pt['defs']} |\n")
                f.write("\n")
            
            f.write("## Top 5 Matches\n| Date | Show | Match | Rating | Star |\n|---|---|---|---|---|\n")
            
            valid_matches = []
            for m in stats['matches']:
                if not pd.notna(m.get('rating')) or str(m.get('rating')).strip() == '': continue
                if name in KNOWN_TEAMS and 'brawl' in str(m.get('match', '')).lower(): continue
                valid_matches.append(m)
                
            top_5 = sorted(valid_matches, key=lambda x: float(x['rating']), reverse=True)[:5]
            for m in top_5:
                d_s = m['date'].strftime('%Y-%m-%d')
                event_safe = sanitize_filename(str(m['event']).strip())
                show_link = f"[[{d_s} - {event_safe}\\|{event_safe}]]"
                # Need rating star. It wasn't saved in stats['matches'], let's grab it via get_star_rating
                star_rating = get_star_rating(m.get('rating', 0))
                # Need to use smart_link_safe for m['match']
                match_text = smart_link_safe(m['match'], m.get('participants', ''), m.get('stipulation', ''), m.get('championship', ''))
                f.write(f"| {d_s} | {show_link} | {match_text} | {m['rating']} | {star_rating} |\n")

        cnt+=1; 
        if cnt%50==0: gc.collect()


    # ── Auto-Team-Erkennung: Paare mit ≥5 gemeinsamen Matches ──────────
    print("Erkenne unbenannte Teams (≥5 Matches)...")
    pair_counts = {}
    for name, stats in wrestlers.items():
        if name in KNOWN_TEAMS:
            continue
        for partner, count in stats.get('partners', {}).items():
            if partner in KNOWN_TEAMS:
                continue
            if name < partner:
                key = (name, partner)
            else:
                key = (partner, name)
            pair_counts[key] = pair_counts.get(key, 0) + count

    auto_teams_added = 0
    for (a, b), count in sorted(pair_counts.items(), key=lambda x: -x[1]):
        if count >= 5 and a not in KNOWN_TEAMS and b not in KNOWN_TEAMS:
            team_name = f"{a} & {b}"
            if team_name not in TEAMS_MAP:
                # Verifiziere: beide haben mind. 5 Matches zusammen
                a_partner_count = wrestlers.get(a, {}).get('partners', {}).get(b, 0)
                b_partner_count = wrestlers.get(b, {}).get('partners', {}).get(a, 0)
                if a_partner_count >= 5 and b_partner_count >= 5:
                    TEAMS_MAP[team_name] = [a, b]
                    KNOWN_TEAMS.add(team_name)
                    auto_teams_added += 1
                    print(f"  🆕 {team_name} ({count} gemeinsame Matches)")

    if auto_teams_added == 0:
        print("  ✅ Keine neuen Teams gefunden")
    else:
        print(f"  ✅ {auto_teams_added} neue Teams erkannt")

    # ── Wrestler/Team Notizen generieren (mit aktualisierten KNOWN_TEAMS) ──
    # Generate Wrestler.md & Teams.md Index
    print("Generiere Wrestler.md & Teams.md Index...")
    w_index = os.path.join(OBSIDIAN_BASE, "00_Index", "Wrestler.md")
    t_index = os.path.join(OBSIDIAN_BASE, "00_Index", "Teams.md")
    
    with open(w_index, "w", encoding="utf-8") as f_w, open(t_index, "w", encoding="utf-8") as f_t:
        f_w.write("---\ndg-publish: true\ntags: [index, wrestler]\n---\n\n# Wrestler\n\n")
        f_w.write("| Wrestler | Matches | Wins | Losses | Draws | Win % | Ø Rating |\n|----------|---------|------|--------|-------|--------|-----------|\n")
        
        f_t.write("---\ndg-publish: true\ntags: [index, teams]\n---\n\n# Teams & Stables\n\n")
        f_t.write("| Team | Matches | Wins | Losses | Draws | Win % | Ø Rating |\n|------|---------|------|--------|-------|--------|-----------|\n")
        
        
        for name, stats in sorted(wrestlers.items()):
            t_m = stats['wins'] + stats['losses'] + stats['draws']
            win_pct = f"{(stats['wins'] / t_m * 100):.1f}%" if t_m > 0 else "0.0%"
            
            ratings = [float(m['rating']) for m in stats['matches'] if pd.notna(m.get('rating')) and str(m.get('rating')).strip() != '']
            avg_rating = f"{(sum(ratings) / len(ratings)):.2f}" if ratings else "0.00"
            
            line = f"| [[{name}]] | {t_m} | {stats['wins']} | {stats['losses']} | {stats['draws']} | {win_pct} | {avg_rating} |\n"
            if name in KNOWN_TEAMS:
                f_t.write(line)
            else:
                f_w.write(line)

    # 4. STATS – Globale Statistiken disabled (redundant with Jahrésrückblicke + Top 25)
    print("Globale Statistiken – skipped (deaktiviert)")


    # 5. Top 25 / Worst 25 / Stipulations
    print("Generiere Top 25 / Worst 25 Matches...")
    
    # We need to sort by Rating (Numerisch) descending for Top 25, ascending for Worst 25
    # Filter out empty ratings
    rated_df = df[df['Bewertung (Numerisch)'].notna() & (df['Bewertung (Numerisch)'] != '')].copy()
    rated_df['Bewertung (Numerisch)'] = pd.to_numeric(rated_df['Bewertung (Numerisch)'], errors='coerce')
    rated_df = rated_df.dropna(subset=['Bewertung (Numerisch)'])
    
    top_25 = rated_df.sort_values(by=['Bewertung (Numerisch)', 'Datum'], ascending=[False, True]).head(25)
    worst_25 = rated_df.sort_values(by=['Bewertung (Numerisch)', 'Datum'], ascending=[True, True]).head(25)
    
    with open(os.path.join(DIRS['stats'], "Top 25 Matches.md"), "w", encoding="utf-8") as f:
        f.write("---\ntags: [stats, index]\ndg-publish: true\n---\n\n# Top 25 Matches\n\n")
        f.write("| Rank | Date | Show | Match | Rating | Rating (★) |\n|---|---|---|---|---|---|\n")
        for i, (_, r) in enumerate(top_25.iterrows(), 1):
            d_s = r['Datum'].strftime('%Y-%m-%d')
            show_link = f"[[{d_s} - {sanitize_filename(str(r['Show']).strip())}\\|{r['Show']}]]"
            m_link = smart_link_safe(r['Match'], r.get('Teilnehmer', ''), r.get('Stipulation', ''), r.get('Championship', ''))
            r_num = int(r.get('Bewertung (Numerisch)', 0)) if pd.notna(r.get('Bewertung (Numerisch)', 0)) and str(r.get('Bewertung (Numerisch)', '')).strip() != '' else '-'
            r_star = r.get('Bewertung (Sterne)', '?') or get_star_rating(r.get('Bewertung (Numerisch)', 0))
            f.write(f"| {i} | {d_s} | {show_link} | {m_link} | {r_num} | {r_star} |\n")

    with open(os.path.join(DIRS['stats'], "Worst 25 Matches.md"), "w", encoding="utf-8") as f:
        f.write("---\ntags: [stats, index]\ndg-publish: true\n---\n\n# Worst 25 Matches\n\n")
        f.write("| Rank | Date | Show | Match | Rating | Rating (★) |\n|---|---|---|---|---|---|\n")
        for i, (_, r) in enumerate(worst_25.iterrows(), 1):
            d_s = r['Datum'].strftime('%Y-%m-%d')
            show_link = f"[[{d_s} - {sanitize_filename(str(r['Show']).strip())}\\|{r['Show']}]]"
            m_link = smart_link_safe(r['Match'], r.get('Teilnehmer', ''), r.get('Stipulation', ''), r.get('Championship', ''))
            r_num = int(r.get('Bewertung (Numerisch)', 0)) if pd.notna(r.get('Bewertung (Numerisch)', 0)) and str(r.get('Bewertung (Numerisch)', '')).strip() != '' else '-'
            r_star = r.get('Bewertung (Sterne)', '?') or get_star_rating(r.get('Bewertung (Numerisch)', 0))
            f.write(f"| {i} | {d_s} | {show_link} | {m_link} | {r_num} | {r_star} |\n")
            
    # Einzelseiten für Stipulationen generieren (Dashboard in Matcharten-Dashboard.md)
    print("Generiere Matcharten Einzelseiten...")
    matches_by_stipulation = {}
    stipulations_counts = {}

    for _, r in df.iterrows():
        stip = str(r.get('Stipulation', '')).strip()
        if stip and stip.lower() != 'nan':
            # Handle comma separated stipulations
            for s in stip.split(','):
                s = s.strip()
                if s:
                    matches_by_stipulation.setdefault(s, []).append(r)
                    stipulations_counts[s] = stipulations_counts.get(s, 0) + 1

    for stip_name, matches_list in matches_by_stipulation.items():
        safe_stip = sanitize_filename(str(stip_name).strip())
        fname = os.path.join(DIRS['stipulation_notes'], f"{safe_stip}.md")
        with open(fname, "w", encoding="utf-8") as f:
            f.write(f"---\ndg-publish: true\ntitle: \"{stip_name}\"\ntags: [stipulation, stats]\n---\n\n# {stip_name}\n\n")
            f.write(f"## Matches ({len(matches_list)})\n")
            f.write("| # | Match | Finish | Time | Rating (Num) (%) | Rating (★) |\n|---|---|---|---|---|---|\n")
            # Sort matches by date, newest first
            sorted_matches = sorted(matches_list, key=lambda x: x['Datum'], reverse=True)
            stip_footnotes = []
            for i, r in enumerate(sorted_matches, 1):
                m_link = smart_link_safe(r['Match'], r.get('Teilnehmer', ''), r.get('Stipulation', ''), r.get('Championship', ''))
                r_num = int(r.get('Bewertung (Numerisch)', 0)) if pd.notna(r.get('Bewertung (Numerisch)', 0)) and str(r.get('Bewertung (Numerisch)', '')).strip() != '' else '-'
                r_star = r.get('Bewertung (Sterne)', '?') or get_star_rating(r.get('Bewertung (Numerisch)', 0))
                
                note = str(r.get('Anmerkungen', '')).strip()
                note_ref = ""
                if note and note.lower() != 'nan':
                    fn_num = len(stip_footnotes) + 1
                    note_ref = f" [^{fn_num}]"
                    note_clean = re.sub(r'\n+', ' ', note).strip()
                    stip_footnotes.append((fn_num, note_clean))
                
                f.write(f"| {i} | {m_link}{note_ref} | {r.get('Finish','')} | {r.get('Dauer','0:00')} | {r_num} (%) | {r_star} |\n")
            
            if stip_footnotes:
                f.write("\n## Anmerkungen\n\n")
                for fn_num, note in stip_footnotes:
                    f.write(f"[^{fn_num}]: {note}\n")

    # Matcharten-Dashboard is the single overview page (kein separates Matcharten.md mehr)
    print("  ✅ Matcharten Einzelseiten generiert (Dashboard: Matcharten-Dashboard.md)")
    print("🏁 Fertig (Part 2).")
    for old_index in ["Events.md", "Wrestler.md", "Teams.md"]:
        old_path = os.path.join(OBSIDIAN_BASE, old_index)
        if os.path.exists(old_path):
            os.remove(old_path)
            print(f"  🗑️ Gelöscht: {old_index}")
    print("🏁 Fertig (Part 2).")


if __name__ == "__main__": main()