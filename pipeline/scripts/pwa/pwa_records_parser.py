#!/usr/bin/env python3
"""
records.dat Parser + NAWA Extractor (v2)
Liest records.dat → NAWA_Extract.xlsx (ersetzt den alten NAWA-Vault-Extractor).
Output: Excel im PWA-kompatiblen Format (17 Standard-Spalten).

Fallback: pwa_photo_extractor.py für Screenshots.
"""

import struct
import os
import re
import csv
from collections import Counter
import pandas as pd

# ── Output Paths ──────────────────────────────────────────────────────────
DAT_PATH = os.environ.get("PWA_RECORDS") or "/data/nextcloud/Fire Prowrestling World/ModPackData/SaveGames/MainSave/records.dat"
XLSX_PATH = "/data/nextcloud/Obsidian/PWA/NAWA_Extract.xlsx"
CSV_PATH = "/data/nextcloud/Obsidian/PWA/records_export.csv"
MD_PATH  = "/data/nextcloud/Obsidian/PWA/records_export.md"

# ── Result code mapping ────────────────────────────────────────────────────
RESULT_MAP = {
    0:  "-", 1: "Pinfall", 2: "Submission", 3: "KO", 4: "Draw", 5: "DQ",
    6: "Countout", 7: "TimeLimit", 8: "Pinfall", 9: "Pinfall",
    10: "Pinfall", 11: "Pinfall", 12: "Draw", 13: "Pinfall",
    14: "Pinfall", 15: "Pinfall", 16: "Pinfall", 17: "Pinfall",
    18: "Pinfall", 19: "Pinfall", 20: "Pinfall", 21: "Pinfall",
    22: "Pinfall", 23: "Pinfall", 24: "Countout", 25: "Pinfall",
    26: "Pinfall", 27: "Pinfall", 28: "Pinfall", 29: "Pinfall",
    30: "Pinfall", 31: "Pinfall",
}

HEADER_SIZE = 24


def read_str(data, offset):
    """Read a length-prefixed UTF-8 string (1-byte length + data)."""
    if offset >= len(data):
        return None, offset
    length = data[offset]
    offset += 1
    if offset + length > len(data):
        return None, offset
    s = data[offset:offset + length].decode('utf-8', errors='replace')
    return s, offset + length


def read_i32(data, offset):
    """Read a little-endian 32-bit unsigned int."""
    if offset + 4 > len(data):
        return None, 0
    return struct.unpack_from('<I', data, offset)[0], offset + 4


def is_printable(s, threshold=0.75):
    """Check if string is mostly printable ASCII."""
    if not s:
        return True
    printable = sum(1 for c in s if 32 <= ord(c) < 127)
    return printable / max(len(s), 1) > threshold


def strip_extra_whitespace(s):
    """Normalize whitespace in a string."""
    import re
    return re.sub(r'\s+', ' ', s).strip()


# Known words that should NEVER appear inside a wrestler name
# (these come from adjacent event/promo strings when parser enters at wrong offset)
_KNOWN_EVENT_WORDS = {'Wrestling', 'Wrestle', 'Countout', 'Championship', 'Arena'}


def is_valid_wrestler_name(s):
    """
    Validate a wrestler name is clean (not contaminated by adjacent event/promo strings).
    """
    if not s or len(s) < 2 or len(s) > 100:
        return False
    for word in _KNOWN_EVENT_WORDS:
        if word in s:
            return False
    # Reject: lowercase directly followed by uppercase (concatenated strings)
    if re.search(r'[a-z][A-Z]', s):
        return False
    # Reject: spaces followed by digits (garbled event name fragments)
    if re.search(r'\s\d', s):
        return False
    # Reject: names that contain commas (team list fragments)
    if ',' in s:
        return False
    # Reject: names with 'None' as a substring
    if 'None' in s:
        return False
    return True


def try_parse_record(data, offset):
    """
    Attempt to parse one record at `offset`.
    Returns (record_dict, end_offset) on success, or (None, offset) on failure.
    """
    saved = offset

    # 1. Winner Name
    winner, offset = read_str(data, offset)
    if not winner or not winner.strip() or not is_printable(winner):
        return None, saved
    if not is_valid_wrestler_name(winner):
        return None, saved
    winner = strip_extra_whitespace(winner)

    # 2. Count (int32, match-type indicator)
    count, offset = read_i32(data, offset)
    if count is None or count > 20:
        return None, saved

    # 3. Loser Name(s)
    loser, offset = read_str(data, offset)
    if not loser or not loser.strip() or not is_printable(loser):
        return None, saved
    if not is_valid_wrestler_name(loser):
        return None, saved
    loser = strip_extra_whitespace(loser)

    # 4. Duration (minutes, int32)
    duration, offset = read_i32(data, offset)
    if duration is None or duration > 200:
        return None, saved

    # 5. Rating (int32, 0-100 with margin)
    rating, offset = read_i32(data, offset)
    if rating is None or rating > 200:
        return None, saved

    # 6. Title (string, "None" if none)
    title, offset = read_str(data, offset)
    if title is None or not is_printable(title) or len(title) > 200:
        return None, saved
    title = strip_extra_whitespace(title)

    # 7. Promo Short (string, usually empty)
    promo, offset = read_str(data, offset)
    if promo is None or len(promo) > 50:
        return None, saved

    # 8. Promotion Name
    promotion, offset = read_str(data, offset)
    if not promotion or not promotion.strip() or not is_printable(promotion):
        return None, saved
    if len(promotion) > 100:
        return None, saved
    promotion = strip_extra_whitespace(promotion)

    # 9. Venue
    venue, offset = read_str(data, offset)
    if not venue or not venue.strip() or not is_printable(venue):
        return None, saved
    if len(venue) > 100:
        return None, saved
    venue = strip_extra_whitespace(venue)

    # 10. Capacity (int32)
    capacity, offset = read_i32(data, offset)
    if capacity is None:
        return None, saved

    # 11. Unknown int32
    unknown1, offset = read_i32(data, offset)
    if unknown1 is None:
        return None, saved

    # 12. Date string (must contain "/")
    date_str, offset = read_str(data, offset)
    if not date_str or '/' not in date_str:
        return None, saved
    if len(date_str) > 12:
        return None, saved

    # 13. Year (int32, must be in 1900-2030)
    year, offset = read_i32(data, offset)
    if year is None or year < 1900 or year > 2030:
        return None, saved

    # 14. Rounds (int32)
    rounds, offset = read_i32(data, offset)
    if rounds is None or rounds > 20:
        return None, saved

    # 15. Result Code (int32)
    result_code, offset = read_i32(data, offset)
    if result_code is None:
        return None, saved

    # 16. Finish Move (string)
    finish_move, offset = read_str(data, offset)
    if finish_move is None or (len(finish_move) > 0 and not is_printable(finish_move)):
        return None, saved
    if len(finish_move) > 200:
        return None, saved
    finish_move = strip_extra_whitespace(finish_move)

    # ── 17. Variable section: null bytes + match notes + event name ──
    #
    # The format after the finish move is:
    #   [15 null bytes] [event_name] [4 null padding]
    #   OR
    #   [15 null bytes] [match_note_1] [int32_type] [match_note_2] ... [event_name] [4 null padding]
    #
    # Strategy: skip null bytes, then collect consecutive length-prefixed strings.
    # The LAST string with an uppercase first letter + reasonable length is the event name.
    #

    strings_found = []

    while offset < len(data):
        b = data[offset]
        if b == 0x00:
            offset += 1  # skip null byte
            continue
        elif 1 <= b <= 127:
            # Try to read a length-prefixed string
            s, new_o = read_str(data, offset)
            if s is not None and len(s) > 0 and len(s) < 150 and is_printable(s):
                s_clean = strip_extra_whitespace(s)
                strings_found.append(s_clean)
                offset = new_o
            else:
                offset += 1  # skip unreadable byte
        else:
            offset += 1  # skip non-ASCII byte

        # Safety limit: if we've gone 250 bytes and haven't found a good ending, bail
        if offset - saved > 450:
            return None, saved

        # If we have strings, check if the next 4 bytes are null (end padding)
        if len(strings_found) >= 1:
            # See if we're at 4 null bytes (end of record)
            if offset + 4 <= len(data) and data[offset:offset+4] == b'\x00\x00\x00\x00':
                event_name = strings_found[-1]
                offset += 4  # consume null padding
                break

        # If we have strings, also check for pattern: string + 4 nulls + next string start
        # (some records have the event name followed by 4 nulls then nothing)

    else:
        # We exhausted the data without finding end padding
        if strings_found:
            event_name = strings_found[-1]
        else:
            return None, saved

    # Validate event name
    if not event_name or not event_name.strip() or not is_printable(event_name):
        return None, saved
    if not any(c.isalpha() for c in event_name):
        return None, saved

    # ── Assemble result ──────────────────────────────────────────────────
    result = {
        'winner': winner,
        'count': count,
        'loser': loser,
        'duration': duration,
        'rating': rating,
        'title': title,
        'promo': promo,
        'promotion': promotion,
        'venue': venue,
        'capacity': capacity,
        'unknown': unknown1,
        'date': date_str,
        'year': year,
        'rounds': rounds,
        'result_code': result_code,
        'finish_move': finish_move,
        'event_name': event_name,
        '_notes': strings_found[:-1] if len(strings_found) > 1 else [],
    }
    return result, offset


def dedup_key(r):
    """Composite key for deduplication.
    Only (date, sorted participants, event, duration) – keeps the first record.
    """
    participants = tuple(get_all_participants(r['winner'], r['loser']))
    return (r['date'], participants, r['event_name'], r['duration'])


def parse_records(data):
    """Parse all records from the binary data via byte-by-byte scan."""
    all_records = []
    offset = HEADER_SIZE

    while offset < len(data):
        result, new_offset = try_parse_record(data, offset)
        if result is not None:
            all_records.append(result)
            offset = new_offset
        else:
            offset += 1

        if offset >= len(data):
            break

    # Deduplicate
    seen = set()
    unique = []
    for r in all_records:
        key = dedup_key(r)
        if key not in seen:
            seen.add(key)
            unique.append(r)

    # Sort by year, then date, then event
    def sort_key(r):
        return (format_date(r['date']), r['event_name'])

    unique.sort(key=sort_key)
    return unique


def get_result_text(rc):
    return RESULT_MAP.get(rc, f"Code {rc}")


def format_title(title):
    return "" if title in ("None", "", None) else title


def format_date(date_str):
    """Convert M/D/YYYY to YYYY-MM-DD."""
    parts = date_str.split('/')
    if len(parts) == 3:
        return f"{parts[2]}-{int(parts[0]):02d}-{int(parts[1]):02d}"
    return date_str


def format_duration(minutes):
    """Convert minutes integer to MM:SS format."""
    return f"{int(minutes):02d}:00"


def get_match_type(count):
    """Derive match type from participant count."""
    return {2: "Singles", 4: "Tag Team", 6: "6-Person"}.get(count, "")


# ── Star Rating Lookup ──────────────────────────────────────────────────
STAR_MAP = {}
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


def star_rating(numeric):
    """Look up star rating from numeric score."""
    return STAR_MAP.get(numeric, "")


def clean_nul(s):
    """Remove NUL bytes from a string."""
    return s.replace('\x00', '') if s else s


def is_draw(result_code):
    """Determine if match was a draw based on result code."""
    return result_code in (4, 7, 12)


def is_championship(title):
    """Determine if a championship match."""
    return title not in ("None", "", None)


def get_all_participants(winner, loser):
    """Extract individual wrestler names from winner and loser strings.
    Splits team names on ' & ' for tag matches.
    """
    parts = []
    for name in [winner, loser]:
        if " & " in name:
            parts.extend(name.split(" & "))
        else:
            parts.append(name)
    return sorted(parts)


def build_match_label(winner, loser):
    """Build 'Winner vs. Loser' match label."""
    return f"{winner} vs. {loser}"


def main():
    if not os.path.exists(DAT_PATH):
        print(f"❌ File not found: {DAT_PATH}")
        return

    print(f"📂 Parsing: {DAT_PATH}")
    data = open(DAT_PATH, 'rb').read()
    print(f"   File size: {len(data)} bytes")
    header_ints = struct.unpack_from('<7I', data, 0)
    print(f"   Header: {header_ints}")

    records = parse_records(data)

    if not records:
        print("❌ No records found!")
        return

    # ── Ensure output dir ────────────────────────────────────────────────
    # ── Filter: Nur valide Event-Namen behalten ──────────────────────────
    KNOWN_EVENTS = {
        'PNCW Saturday Night Wrestling', 'Pro Wrestling', 'Championship Wrestling',
        'Champion Wrestling Monday Mayhem', 'Pro Wrestling Championship',
        'Pro Wrestling - The Rematch', 'House Show', 'PNCW Live',
    }
    def is_valid_event(name):
        if not name or len(name) < 5:
            return False
        for ke in KNOWN_EVENTS:
            if name.startswith(ke) or ke in name:
                return True
        if re.match(r'^(PNCW|CWC|PWA)\s+(Saturday|Monday|Friday)', name):
            return True
        return False

    before_filter = len(records)
    records = [r for r in records if is_valid_event(clean_nul(r['event_name']))]
    filtered_out = before_filter - len(records)
    if filtered_out:
        print(f"🔇 {filtered_out} False-Positive ausgefiltert")


    os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)

    # ── Write CSV ────────────────────────────────────────────────────────
    with open(CSV_PATH, 'w', newline='', encoding='utf-8') as csvfile:
        w = csv.writer(csvfile)
        w.writerow([
            "Show","Datum","Venue","Location","Match","Stipulation",
            "Championship","Teilnehmer","Winner","Loser","Draw",
            "Dauer","Finish","Bewertung (Numerisch)","Bewertung (Sterne)",
            "Anmerkungen","IsChampionship"
        ])
        for r in records:
            num_rating = r['rating']
            participants = ", ".join(get_all_participants(r['winner'], r['loser']))
            w.writerow([
                clean_nul(r['event_name']),
                format_date(r['date']),
                clean_nul(r['venue']),
                "",  # Location – comes from other source
                build_match_label(r['winner'], r['loser']),
                get_match_type(r['count']),
                format_title(r['title']),
                participants,
                r['winner'],
                r['loser'],
                "WAHR" if is_draw(r['result_code']) else "FALSCH",
                format_duration(r['duration']),
                clean_nul(r['finish_move']),
                num_rating,
                star_rating(num_rating),
                "",  # Anmerkungen – comes from other source
                "WAHR" if is_championship(r['title']) else "FALSCH",
            ])
    print(f"✅ CSV: {CSV_PATH} ({len(records)} rows)")

    # ── Excel Export (PWA-kompatibel, ersetzt NAWA_Extract.xlsx) ──────────
    def clean_for_excel(s):
        """Remove all characters illegal in Excel/XML."""
        if not isinstance(s, str):
            return s
        import unicodedata
        # Filter control chars except tab, newline, carriage return
        s = ''.join(c for c in s if ord(c) >= 32 or c in '\t\n\r')
        # Also remove Unicode categories that Excel can't handle
        s = unicodedata.normalize('NFKD', s)
        return s.strip()

    rows_excel = []
    for r in records:
        num_rating = r['rating']
        participants = ", ".join(get_all_participants(r['winner'], r['loser']))
        rows_excel.append({
            'Show': clean_for_excel(clean_nul(r['event_name'])),
            'Datum': format_date(r['date']),
            'Venue': clean_for_excel(clean_nul(r['venue'])),
            'Location': '',
            'Match': clean_for_excel(build_match_label(r['winner'], r['loser'])),
            'Stipulation': clean_for_excel(get_match_type(r['count'])),
            'Championship': clean_for_excel(format_title(r['title'])),
            'Teilnehmer': clean_for_excel(participants),
            'Winner': clean_for_excel(r['winner']) if not is_draw(r['result_code']) else '',
            'Loser': clean_for_excel(r['loser']) if not is_draw(r['result_code']) else '',
            'Draw': clean_for_excel(', '.join(get_all_participants(r['winner'], r['loser']))) if is_draw(r['result_code']) else '',
            'Finish': clean_for_excel(clean_nul(r['finish_move'])),
            'Dauer': format_duration(r['duration']),
            'Bewertung (Numerisch)': num_rating,
            'Bewertung (Sterne)': star_rating(num_rating),
            'Anmerkungen': '',
            'IsChampionship': is_championship(r['title']),
        })
    df = pd.DataFrame(rows_excel)
    df['Datum'] = pd.to_datetime(df['Datum'])
    df = df.sort_values('Datum').reset_index(drop=True)
    df['Datum'] = df['Datum'].apply(lambda x: x.strftime('%Y-%m-%d'))
    df.to_excel(XLSX_PATH, index=False)
    print(f"✅ XLSX: {XLSX_PATH} ({len(df)} rows) — NAWA_Extract.xlsx")

    # ── Console summary ──────────────────────────────────────────────────
    promos = Counter(r['promotion'] for r in records)
    pwa_matches = [r for r in records if 'PWA' in r['promotion'].upper()]

    print(f"\n📊 **Gesamt: {len(records)} unique Records**")
    print(f"\n### Aufteilung nach Promotion ({len(promos)} Promotions):")
    for promo, cnt in sorted(promos.items(), key=lambda x: -x[1]):
        pct = cnt / len(records) * 100
        print(f"  {promo:22s}: {cnt:4d} ({pct:5.1f}%)")

    print(f"\n### Alle PWA Classic Matches ({len(pwa_matches)}):")
    for i, r in enumerate(pwa_matches, 1):
        winner, loser = r['winner'], r['loser']
        result_text = get_result_text(r['result_code'])
        match_type = get_match_type(r['count'])
        title_info = f" [{format_title(r['title'])}]" if format_title(r['title']) else ""
        print(f"  {i:3d}. {format_date(r['date'])} | {r['event_name']}")
        print(f"       {build_match_label(winner, loser)}")
        print(f"       {match_type} | {result_text} ({format_duration(r['duration'])}, ⭐{r['rating']}/100){title_info}")

    # ── Write Markdown ───────────────────────────────────────────────────
    with open(MD_PATH, 'w', encoding='utf-8') as mdfile:
        mdfile.write(f"# PWA Records Export – {len(records)} Matches\n\n")
        mdfile.write(f"*Exported from `records.dat`*\n\n")

        mdfile.write("## Promotion-Verteilung\n\n")
        mdfile.write("| Promotion | Anzahl |\n")
        mdfile.write("|-----------|-------:|\n")
        for promo, cnt in sorted(promos.items(), key=lambda x: -x[1]):
            mdfile.write(f"| {promo} | {cnt} |\n")

        mdfile.write(f"\n## Alle Matches ({len(records)})\n\n")
        mdfile.write("| # | Show | Datum | Venue | Promotion | Match | Stipulation | Championship | Teilnehmer | Winner | Loser | Draw | Dauer | Finish | Bewertung (Numerisch) | Bewertung (Sterne) | IsChampionship |\n")
        mdfile.write("|---|------|-------|-------|-----------|-------|-------------|--------------|------------|--------|-------|------|-------|--------|----------------------|--------------------|----------------|\n")
        for i, r in enumerate(records, 1):
            num_rating = r['rating']
            participants = ", ".join(get_all_participants(r['winner'], r['loser']))
            mdfile.write(
                f"| {i} | {clean_nul(r['event_name'])} | {format_date(r['date'])} | {clean_nul(r['venue'])} | {r['promotion']} "
                f"| {build_match_label(r['winner'], r['loser'])} | {get_match_type(r['count'])} "
                f"| {format_title(r['title'])} | {participants} "
                f"| {r['winner']} | {r['loser']} "
                f"| {'Ja' if is_draw(r['result_code']) else 'Nein'} | {format_duration(r['duration'])} "
                f"| {clean_nul(r['finish_move'])} | {num_rating} | {star_rating(num_rating)} "
                f"| {'Ja' if is_championship(r['title']) else 'Nein'} |\n"
            )

    print(f"✅ MD: {MD_PATH}")


if __name__ == "__main__":
    main()
