#!/usr/bin/env python3
"""
NAWA PWA Extractor – Liest NAWA Obsidian-Cards (Professional Wrestling Association)
aus und integriert die Daten in die bestehende PWA_History.xlsx.

Verwendet die .xlsx-Dateien als Datenquellen (kein CSV).
Erhält das bestehende PWA_History.xlsx-Format inkl. aller vorhandenen Zeilen.
"""

import pandas as pd
import re
import os
import yaml

# =============================================================================
# KONFIGURATION
# =============================================================================
BASE_DIR = "/data/nextcloud"
NAWA_VAULT_PATH = os.path.join(BASE_DIR, "Obsidian/NAWA/Cards/Professional Wrestling Association/")
PFAD_STAR_RATINGS = os.path.join(BASE_DIR, "Obsidian/PWA/Star Ratings Schlüssel.xlsx")
PFAD_PWA_HISTORY = os.path.join(BASE_DIR, "Obsidian/PWA/PWA_History.xlsx")
PFAD_NAWA_EXTRACT = os.path.join(BASE_DIR, "Obsidian/PWA/NAWA_Extract.xlsx")


# =============================================================================
# HELPER
# =============================================================================
def clean_name(n):
    """Bereinigt einen Namen: entfernt Markdown-Links und Parenthesen."""
    if pd.isna(n):
        return ""
    s = str(n).strip()
    s = re.sub(r'\[\[(.*?)\]\]', r'\1', s)  # [[Link]] → Link
    s = re.sub(r'\s*\(c\)', '', s)  # (c) entfernen
    return s.strip()


def parse_match_time(time_str):
    """Wandelt '08:22' oder '7 Min. 49 Sec.' in '08:22' um."""
    if pd.isna(time_str) or time_str == "":
        return "00:00"
    time_str = str(time_str)
    parts = re.findall(r'\d+', time_str)
    if len(parts) >= 2:
        try:
            m, s = int(parts[0]), int(parts[1])
            return f"{m:02d}:{s:02d}"
        except ValueError:
            return "00:00"
    return "00:00"


def parse_stars_to_float(star_str):
    """
    Konvertiert einen Sterne-String in einen Float-Wert (z.B. '***3/4' → 3.75).
    Unterstützt beide Formate:
      - Unicode: ★★★¾, ★★★½, ★★, SQUASH, DUD
      - ASCII:   ***3/4, ***1/2, **, SQUASH, DUD
    """
    if pd.isna(star_str) or star_str == "":
        return 0.0
    s = str(star_str).strip().upper()

    if s == "DUD":
        return 0.0
    if "SQUASH" in s:
        return -1.0

    # Sterne zählen (beide Zeichensätze)
    val = 0.0
    val += s.count("★")
    val += s.count("*")

    # Bruchteile ersetzen – Unicode-Fraktionen + Text-Fraktionen
    s_fixed = s.replace("½", ".5").replace("¼", ".25").replace("¾", ".75")
    s_fixed = s_fixed.replace("1/2", ".5")
    s_fixed = s_fixed.replace("1/4", ".25")
    s_fixed = s_fixed.replace("3/4", ".75")

    if ".75" in s_fixed:
        val += 0.75
    elif ".5" in s_fixed:
        val += 0.5
    elif ".25" in s_fixed:
        val += 0.25

    return val


# =============================================================================
# BODY-PARSING
# =============================================================================
def find_match_body(body, idx, total_matches):
    """
    Sucht den Textabschnitt im Body, der zu einem bestimmten Match (idx) gehört.
    Unterstützt '###### Match #N:', 'Match #N:', '###### MAIN EVENT:' und 'MAIN EVENT:'.
    """
    match_num = idx + 1
    is_last = (idx == total_matches - 1)

    patterns = []
    # {{1,6}} → literal {1,6} in der Regex; {} → Platzhalter für match_num
    patterns.append(r'^#{{1,6}}\s*Match\s*#{}\s*:\s*$'.format(match_num))
    patterns.append(r'^Match\s*#{}\s*:\s*$'.format(match_num))
    if is_last:
        # Diese Patterns nutzen kein .format(), daher direkt {1,6} verwenden
        patterns.append(r'^#{1,6}\s*MAIN\s+EVENT\s*:\s*$')
        patterns.append(r'^MAIN\s+EVENT\s*:\s*$')

    start = None
    for pat in patterns:
        m = re.search(pat, body, re.MULTILINE)
        if m:
            start = m.end()
            break

    if start is None:
        return ""

    # Nächsten Match-Header finden
    next_pat = r'^(?:#{1,6}\s*)?(?:Match\s*#\d+\s*:|MAIN\s+EVENT\s*:)\s*$'
    next_matches = list(re.finditer(next_pat, body[start:], re.MULTILINE))
    if next_matches:
        end_pos = start + next_matches[0].start()
    else:
        end_pos = len(body)

    return body[start:end_pos].strip()


def _clean_stipulation_lines(text):
    """Entfernt Zeilen, die nur Stipulations-Markierungen enthalten."""
    lines = text.split('\n')
    cleaned = []
    for line in lines:
        stripped = line.strip()
        if re.match(r'^\*{1,3}\[\[.*?\]\]\*{0,3}$', stripped):
            continue
        if stripped.startswith('***') and stripped.endswith('***'):
            continue
        cleaned.append(line)
    return '\n'.join(cleaned)


def _find_wrestler_names(text):
    """Findet Wrestler-Namen [[Name]], filtert Nicht-Wrestler."""
    names = re.findall(r'\[\[(.*?)\]\]', text)
    skip_patterns = [
        r'Match$', r'Falls$', r'Championship',
        r'^[★*]+[¼½¾\d/]*$',  # Star-Ratings: ★★★, ★★★¾, ***1/2, etc.
        r'^DUD$', r'^SQUASH$',
    ]
    filtered = []
    for name in names:
        if not any(re.search(sp, name) for sp in skip_patterns):
            filtered.append(name)
    # Reihenfolge erhalten, Duplikate entfernen
    seen = set()
    result = []
    for n in filtered:
        if n not in seen:
            seen.add(n)
            result.append(n)
    return result


def parse_body_for_match(body_text):
    """
    Extrahiert aus dem Body-Text eines Matches:
      - Prozentwert (XX%)
      - Winner / Loser / Draw
      - Move (Finishing-Move-Name)
      - is_draw (Boolean)
      - Finish (nur als Fallback / für Draws)
    """
    result = {
        'Bewertung (Numerisch)': 0,
        'Winner': '', 'Loser': '', 'Draw': '', 'Finish': '',
        'Move': '', 'is_draw': False
    }

    if not body_text:
        return result

    # Bereinige Stipulations-Zeilen und Manager-Markierungen
    clean_text = _clean_stipulation_lines(body_text)
    clean_text = re.sub(r'\(w/\[\[.*?\]\]\)', '', clean_text)

    # 1. Prozent-Wert finden (XX%)
    pct_match = re.search(r"\((\d+)%\)", body_text)
    if pct_match:
        result['Bewertung (Numerisch)'] = int(pct_match.group(1))

    # 2. Erste Zeile (Match-Beschreibung)
    first_line = clean_text.split('\n')[0] if clean_text else ''

    # 3. Draw-Erkennung
    is_draw = bool(re.search(r'\b(draw|drew|no contest)\b', first_line, re.IGNORECASE))
    result['is_draw'] = is_draw

    if is_draw:
        # Teilnehmernamen aus dem Body extrahieren (nicht "True"!)
        draw_names = _find_wrestler_names(clean_text)
        draw_names_clean = []
        seen = set()
        for n in draw_names:
            cn = clean_name(n)
            if cn and cn not in seen:
                seen.add(cn)
                draw_names_clean.append(cn)
        result['Draw'] = ", ".join(draw_names_clean) if draw_names_clean else ''
        # Finish für Draw: erste Zeile, Wiki-Links entfernt
        fin_text = re.sub(r'\[\[(.*?)\]\]', r'\1', first_line)
        fin_text = re.sub(r'\s*\(\d+%\)', '', fin_text)
        fin_text = re.sub(r'\s+', ' ', fin_text)
        fin_text = fin_text.strip().rstrip('.')
        result['Finish'] = fin_text
        return result

    # 4. Winner/Loser (normale Matches)
    win_pat = r'\[\[(.*?)\]\].*?(?:defeated|beat|def\.).*?\[\[(.*?)\]\]'
    win_res = re.search(win_pat, first_line, re.IGNORECASE | re.DOTALL)
    if win_res:
        result['Winner'] = clean_name(win_res.group(1))
        result['Loser'] = clean_name(win_res.group(2))

        # Move extrahieren: Text nach "with a" / "with" (vor "in", "→", "Pinfall" oder Prozent)
        line_after_links = re.sub(r'\[\[(.*?)\]\]', r'\1', first_line)
        move_match = re.search(
            r'\bwith\s+(?:a\s+)?(.+?)(?:\s+(?:in\b|→|Pinfall|\(\d+%\))|$)',
            line_after_links, re.IGNORECASE
        )
        if move_match:
            result['Move'] = move_match.group(1).strip().rstrip('.')
        else:
            result['Move'] = ''

    # Fallback: vs-Pattern (keine Winner/Loser-Erkennung)
    if not result['Winner'] and not result['is_draw']:
        vs_match = re.search(
            r'(\[\[.*?\]\])\s+vs\.?\s+(\[\[.*?\]\])',
            first_line, re.IGNORECASE
        )
        if vs_match:
            result['Winner'] = clean_name(vs_match.group(1))
            result['Loser'] = clean_name(vs_match.group(2))

    return result


# =============================================================================
# CHAMPIONSHIP HELPER
# =============================================================================
def extract_championship_from_match(match_str):
    """Erkennt, ob ein Match-String einen Championship-Titel enthält."""
    result = {'IsChampionship': False, 'Championship': ''}
    if "Championship" in match_str or "championship" in match_str:
        result['IsChampionship'] = True
        if " - " in match_str:
            result['Championship'] = match_str.split(" - ")[0].strip()
        else:
            c_res = re.search(r'([a-zA-Z\s]+Championship)', match_str, re.IGNORECASE)
            if c_res:
                result['Championship'] = c_res.group(1).strip()
    return result


# =============================================================================
# STAR RATINGS MAPPING
# =============================================================================
def load_star_ratings_map(path):
    """Lädt das Star-Ratings-Mapping aus der Excel-Datei."""
    star_to_numeric = {}

    if not os.path.exists(path):
        print(f"❌ Star Ratings Datei nicht gefunden: {path}")
        return star_to_numeric

    try:
        star_df = pd.read_excel(path)
        print(f"   Star Ratings Spalten: {list(star_df.columns)}")

        pct_col = star_df.columns[0]
        star_col = star_df.columns[1]

        for _, row in star_df.iterrows():
            try:
                pct = row[pct_col]
                star_str = row[star_col]
                if pd.isna(pct):
                    continue
                s_key = parse_stars_to_float(star_str)
                if s_key > 0 and s_key not in star_to_numeric:
                    star_to_numeric[s_key] = int(pct)
            except Exception:
                continue

        print(f"   ✅ {len(star_to_numeric)} Star Ratings geladen.")
        for k, v in sorted(star_to_numeric.items()):
            print(f"      {k} → {v}%")
    except Exception as e:
        print(f"❌ Fehler beim Laden der Star Ratings: {e}")

    return star_to_numeric


# =============================================================================
# STIPULATION ERKENNUNG
# =============================================================================
def extract_stipulation(match_str):
    """Erkennt Match-Stipulation aus dem Match-String."""
    if pd.isna(match_str):
        return ""

    stip_patterns = [
        (r'2\s*out\s*of\s*3\s*Falls', '2 out of 3 Falls'),
        (r'War\s+Games', 'War Games'),
        (r'Ladder\s+Match', 'Ladder Match'),
        (r'Cage\s+Match', 'Cage Match'),
        (r'Street\s+Fight', 'Street Fight'),
        (r'No\s+DQ', 'No DQ'),
        (r'Hardcore', 'Hardcore Match'),
        (r'Elimination\s+Chamber', 'Elimination Chamber'),
        (r'Royal\s+Rumble', 'Royal Rumble'),
        (r'Tag\s+Team', 'Tag Team'),
        (r'Triple\s+Threat', 'Triple Threat'),
        (r'Fatal\s+4', 'Fatal 4-Way'),
        (r'Fatal\s+Four', 'Fatal 4-Way'),
        (r'Six\s+Man', '6-Man Tag'),
    ]

    for pattern, label in stip_patterns:
        if re.search(pattern, str(match_str), re.IGNORECASE):
            return label
    return ""


# =============================================================================
# MAINFUNKTION
# =============================================================================
def extract_nawa_pwa_data():
    print("=" * 60)
    print("🚀 NAWA PWA Datenextraktion")
    print("=" * 60)

    # ------------------------------------------------------------------
    # 1. Bestehende PWA_History.xlsx laden
    # ------------------------------------------------------------------
    def _normalize_match_key(dt, name):
        """Normalize date+match name for fuzzy duplicate matching."""
        norm = re.sub(r'\s+', ' ', str(name)).strip().lower()
        # Normalize datetime to just YYYY-MM-DD (in case Excel stores datetime with time)
        dt_str = str(dt).strip().split()[0] if str(dt).strip() else ''
        return (dt_str, norm)

    existing_df = None
    existing_match_keys = set()

    if os.path.exists(PFAD_PWA_HISTORY):
        try:
            existing_df = pd.read_excel(PFAD_PWA_HISTORY)
            print(f"📖 Bestehende PWA_History.xlsx geladen: {len(existing_df)} Zeilen")
            for _, row in existing_df.iterrows():
                try:
                    dt = str(row.get('Datum', ''))
                    match_text = str(row.get('Match', ''))
                    if dt and match_text and match_text != 'nan':
                        existing_match_keys.add(_normalize_match_key(dt, match_text))
                except Exception:
                    continue
            print(f"   → {len(existing_match_keys)} eindeutige Match-Keys für Duplikatscheck")
        except Exception as e:
            print(f"⚠️ Konnte PWA_History.xlsx nicht laden: {e}")
            existing_df = None
    else:
        print("⚠️ Keine bestehende PWA_History.xlsx gefunden – lege neue an")

    # ------------------------------------------------------------------
    # 2. Star Ratings Mapping laden
    # ------------------------------------------------------------------
    print("\n📊 Lade Star-Ratings-Mapping...")
    star_to_numeric = load_star_ratings_map(PFAD_STAR_RATINGS)

    # ------------------------------------------------------------------
    # 3. NAWA Markdown-Dateien verarbeiten
    # ------------------------------------------------------------------
    print("\n📂 Verarbeite NAWA Card-Dateien...")
    md_files = sorted([f for f in os.listdir(NAWA_VAULT_PATH) if f.endswith(".md")])
    print(f"   → {len(md_files)} .md Dateien gefunden")

    new_matches = []
    total_skipped = 0

    for md_file in md_files:
        file_path = os.path.join(NAWA_VAULT_PATH, md_file)
        print(f"\n   📄 {md_file}")

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as e:
            print(f"   ⚠️  Konnte Datei nicht lesen: {e}")
            continue

        if not content.startswith("---"):
            print(f"   ⏭️  Kein gültiges Frontmatter")
            continue

        parts = content.split("---", 2)
        if len(parts) < 3:
            print(f"   ⏭️  Formatfehler")
            continue

        frontmatter_raw = parts[1]
        body = parts[2]

        try:
            fm = yaml.safe_load(frontmatter_raw)
        except yaml.YAMLError as e:
            print(f"   ⚠️  YAML-Fehler: {e}")
            continue

        if not fm or 'date' not in fm:
            print(f"   ⏭️  Kein Datum")
            continue

        event_date = pd.to_datetime(fm['date']).strftime("%Y-%m-%d")
        show_name = clean_name(str(fm.get('Card', md_file.replace('.md', ''))))
        venue = clean_name(fm.get('venue', ''))
        location = clean_name(fm.get('location', ''))

        fm_matches = fm.get('matches', [])
        print(f"       Datum: {event_date}, Venue: {venue}, Matches: {len(fm_matches)}")

        for idx, fm_match in enumerate(fm_matches):
            match_name_raw = clean_name(fm_match.get('Match', ''))
            match_time = parse_match_time(fm_match.get('time', ''))
            star_rating_str = str(fm_match.get('rating', '')).strip() if fm_match.get('rating') else ''

            # Duplikatscheck (normalisiert)
            dup_key = _normalize_match_key(event_date, match_name_raw)
            if dup_key in existing_match_keys:
                print(f"       ⏭️  Match #{idx+1}: '{match_name_raw[:50]}...' existiert bereits")
                total_skipped += 1
                continue

            # Body-Text für dieses Match finden
            body_text = find_match_body(body, idx, len(fm_matches))

            # Body parsen (Winner, Loser, Draw, Finish, Prozent)
            body_info = parse_body_for_match(body_text)

            # Stipulation erkennen
            stip = extract_stipulation(match_name_raw)

            # Championship erkennen
            champ_info = extract_championship_from_match(match_name_raw)

            # Bewertung (Numerisch) – Fallback auf Star-Rating-Mapping
            numeric_rating = body_info['Bewertung (Numerisch)']
            if numeric_rating == 0 and star_rating_str:
                s_val = parse_stars_to_float(star_rating_str)
                if s_val in star_to_numeric:
                    numeric_rating = star_to_numeric[s_val]
                elif s_val == -1.0:  # SQUASH
                    numeric_rating = 50

            # Teilnehmer zusammenbauen
            participants = set()
            if body_info['Winner']:
                for p in body_info['Winner'].split(','):
                    p = p.strip()
                    if p:
                        participants.add(p)
            if body_info['Loser']:
                for p in body_info['Loser'].split(','):
                    p = p.strip()
                    if p:
                        participants.add(p)
            # Bei Draws: Namen aus body_info['Draw'] (jetzt echte Namen, nicht "True")
            if body_info['is_draw']:
                if body_info['Draw']:
                    for p in body_info['Draw'].split(','):
                        p = p.strip()
                        if p:
                            participants.add(p)
                # Fallback: Namen aus Body-Text extrahieren
                if not participants:
                    clean_body = _clean_stipulation_lines(body_text)
                    clean_body = re.sub(r'\(w/\[\[.*?\]\]\)', '', clean_body)
                    for name in _find_wrestler_names(clean_body):
                        cn = clean_name(name)
                        if cn:
                            participants.add(cn)

            # ── Finish-String bauen (Referenzformat: "Winner beat Loser in X Min Y Sec with a Move") ──
            if body_info['is_draw']:
                finish = body_info['Finish']  # Draw-Finish aus Body übernehmen
            elif body_info['Winner'] and body_info['Loser']:
                # MM:SS → "X Min Y Sec"
                time_parts = match_time.split(':') if match_time else ['0', '0']
                try:
                    mins, secs = int(time_parts[0]), int(time_parts[1])
                    time_str = f"{mins} Min {secs} Sec" if (mins > 0 or secs > 0) else ''
                except (ValueError, IndexError):
                    time_str = ''
                
                finish = f"{body_info['Winner']} beat {body_info['Loser']}"
                if time_str:
                    finish += f" in {time_str}"
                if body_info.get('Move'):
                    finish += f" with a {body_info['Move']}"
            else:
                finish = body_info.get('Finish', '')

            # Datenzeile bauen
            new_row = {
                'Show': show_name,
                'Datum': event_date,
                'Venue': venue,
                'Location': location,
                'Match': match_name_raw,
                'Stipulation': stip,
                'Championship': champ_info['Championship'],
                'Teilnehmer': ", ".join(sorted(participants)),
                'Winner': body_info['Winner'] if not body_info['is_draw'] else '',
                'Loser': body_info['Loser'] if not body_info['is_draw'] else '',
                'Draw': ", ".join(sorted(participants)) if body_info['is_draw'] else '',
                'Finish': finish,
                'Dauer': match_time,
                'Bewertung (Numerisch)': numeric_rating,
                'Bewertung (Sterne)': star_rating_str,
                'Anmerkungen': '',
                'IsChampionship': champ_info['IsChampionship'],
            }

            new_matches.append(new_row)
            print(f"       ✅ Match #{idx+1}: {numeric_rating}% | {match_name_raw[:50]}")

    # ------------------------------------------------------------------
    # 4. Kombinieren und Speichern
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)

    if not new_matches:
        print(f"❌ Keine neuen NAWA-Matches zum Hinzufügen. ({total_skipped} Duplikate übersprungen)")
        return

    new_df = pd.DataFrame(new_matches)
    # Datum als datetime (wie im bestehenden Format)
    if 'Datum' in new_df.columns:
        new_df['Datum'] = pd.to_datetime(new_df['Datum'])

    print(f"📊 {len(new_df)} neue NAWA-Matches extrahiert ({total_skipped} Duplikate übersprungen)")

    # Spalten-Reihenfolge exakt wie PWA_History.xlsx
    target_cols = [
        'Show', 'Datum', 'Venue', 'Location', 'Match', 'Stipulation',
        'Championship', 'Teilnehmer', 'Winner', 'Loser', 'Draw', 'Finish',
        'Dauer', 'Bewertung (Numerisch)', 'Bewertung (Sterne)',
        'Anmerkungen', 'IsChampionship'
    ]

    for col in target_cols:
        if col not in new_df.columns:
            new_df[col] = ''

    new_df = new_df[target_cols]

    if existing_df is not None and len(existing_df) > 0:
        # Nur zum Dedup: bestehende Matches aus PWA_History laden
        # PWA_History.xlsx selbst wird NICHT verändert (immutable core)
        for col in target_cols:
            if col not in existing_df.columns:
                existing_df[col] = ''
        # Dedup: NAWA-Matches die schon in PWA_History sind, überspringen
        # (wurde bereits in Zeile 362-373 gemacht, hier nur Dokumentation)

    # NAWA-Matches NUR in NAWA_Extract.xlsx speichern, NICHT in PWA_History
    try:
        new_df.to_excel(PFAD_NAWA_EXTRACT, index=False)
        print(f"💾 NAWA-Matches gespeichert: {PFAD_NAWA_EXTRACT}")
        print(f"   → {len(new_df)} Zeilen, {len(target_cols)} Spalten")
        print(f"   ⚠️  PWA_History.xlsx wurde NICHT verändert (immutable core)")
    except Exception as e:
        print(f"❌ Fehler beim Speichern: {e}")
        csv_path = PFAD_NAWA_EXTRACT.replace('.xlsx', '.csv')
        new_df.to_csv(csv_path, index=False)
        print(f"⚠️ Als CSV gespeichert: {csv_path}")

    print("\n✅ NAWA Extraction abgeschlossen!")


if __name__ == "__main__":
    extract_nawa_pwa_data()
