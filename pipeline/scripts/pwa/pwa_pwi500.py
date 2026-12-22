#!/usr/bin/env python3
"""
PWA PWI Power Ranking Generator
Erstellt dynamisches Power-Ranking für PWA:
- Singles und Tag Team Rankings
- W-L-D mit Championship-Boni
- Generiert Markdown-Notiz unter /PWA/Statistiken/
"""

import pandas as pd
import re
import os
from collections import defaultdict
from pathlib import Path

# ─── Config ──────────────────────────────────────────────────────────────────
SYNC_XLSX = "/data/nextcloud/Obsidian/PWA/PWA_Sync.xlsx"
OUTPUT_DIR = Path("/data/nextcloud/Obsidian/PWA/Statistiken")
OUTPUT_FILE = OUTPUT_DIR / "PWI Power Ranking.md"

# Championship bonus points (current title holders)
CHAMP_BONUS = {
    "PWA World Heavyweight Championship": 20,
    "NWA World Heavyweight Championship": 20,
    "PWA International Championship": 15,
    "PWA Junior Heavyweight Championship": 10,
    "PWA World Tag Team Championship": 8,
}

# Known tag teams and their members (from PWA/Teams/)
TAG_TEAMS = {
    "Sweet 'n Sour Elite": ["Fantasio Fantastico", "Dynamite Smith"],
    "Brutes": ["Mike Hool", "Rampage Rage", "Skullface Killah", "Jack Fury", "Blade"],
    "Blake Twins": ["Sammy Blake", "Elias Blake", "Elias", "Sammy"],
    "British Strong Style": ["Pete Dunne", "Trent Seven", "Tyler Bate"],
    "Golden Lovers": ["Kenny Omega", "Kota Ibushi"],
    "Guerrillas Of Destiny": ["Tama Tonga", "Tanga Loa"],
    "Los Rudos Diablos": ["Villano III Jr.", "El Hijo del Fantasma", "El Experto", "Diablo Blanco", "L.A. Park", "Pentagón Jr.", "Rey Fénix", "Allen Hawkins", "Golden Grappler"],
    "Masked Lucha Alliance": ["Cobra", "Cobra III", "Macho Especial", "Blue Spider", "El Canek", "Grizzlor"],
    "Invasores": ["Jupiter Solar", "Neptune Tritano", "Medic 1", "Medic 2"],
    "Lifeblood": ["Bandido", "Mark Haskins"],
    "Los Ingobernables": ["Andrade El Idolo", "Rush"],
    "MexiSquad": ["Bandido", "Flamita", "Rey Horus"],
    "Mysterious Fantasticos": ["Fantasio Fantastico", "Mystery Panther", "Misterio Guerrero"],
    "Ringkampf": ["Timothy Thatcher", "WALTER", "Alexander Wolfe", "Ilja Dragunov"],
    "The Elite": ["Matt Jackson", "Nick Jackson", "Kenny Omega", "Cody Rhodes"],
    "The Young Bucks": ["Matt Jackson", "Nick Jackson"],
    "Veteran Devastators": ["Montgomery Hayes", "Keith Rowans", "The Gatekeeper", "Fabrizio Tiziano", "Mackenzie Bergeron", "Blue Blazer Jr.", "Elias Blake"],
    "Veteran Veteran Devastators": ["Blazer jr.", "Tiziano", "Bergeron", "Blue Blazer Jr.", "Mackenzie Bergeron"],
}

def normalize_name(name):
    """Clean up wrestler names."""
    if pd.isna(name) or name == '':
        return None
    n = str(name).strip()
    # Remove trailing "(c)" or similar markers
    n = re.sub(r'\s*\(c\)\s*$', '', n)
    n = re.sub(r'\s*\[c\]\s*$', '', n)
    return n

def parse_participants(teilnehmer_str):
    """Parse comma-separated participant list."""
    if pd.isna(teilnehmer_str) or teilnehmer_str == '':
        return []
    return [normalize_name(p) for p in str(teilnehmer_str).split(',') if normalize_name(p)]

def get_current_champions(df):
    """Find current champions from the most recent championship matches."""
    champs = {}
    champ_matches = df[df['Championship'].notna() & (df['Championship'] != '')].copy()
    champ_matches['Datum'] = pd.to_datetime(champ_matches['Datum'], errors='coerce')
    champ_matches = champ_matches.sort_values('Datum', ascending=False)
    
    for champ_name in CHAMP_BONUS:
        relevant = champ_matches[champ_matches['Championship'] == champ_name]
        if len(relevant) == 0:
            continue
        
        # Find the most recent winner (defended or won)
        latest = relevant.iloc[0]
        winner_raw = str(latest['Winner']) if pd.notna(latest['Winner']) and latest['Winner'] != '' else None
        if not winner_raw:
            # Check participants in draw matches
            if pd.notna(latest['Draw']) and latest['Draw'] != '':
                continue
            # Check Teilnehmer
            parts = parse_participants(latest['Teilnehmer'])
            if parts:
                winner_raw = parts[0]
        
        if winner_raw:
            # For tag titles, join all winners with comma
            winners = [normalize_name(w) for w in winner_raw.split(',') if normalize_name(w)]
            champs[champ_name] = ', '.join(winners)
    
    return champs

def guess_team_from_members(members_set):
    """Try to match a set of members to a known tag team."""
    for team_name, roster in TAG_TEAMS.items():
        if members_set == set(roster[:len(members_set)]):
            return team_name
    # Partial match (2 of 3+ members)
    for team_name, roster in TAG_TEAMS.items():
        if len(members_set) >= 2 and members_set.issubset(set(roster)):
            return team_name
    return None

def compute_records(df):
    """Compute W-L-D records for wrestlers and tag teams."""
    wrestler_stats = defaultdict(lambda: {'wins': 0, 'losses': 0, 'draws': 0, 'total_rating': 0, 'match_count': 0, 'match_rating_count': 0})
    team_stats = defaultdict(lambda: {'wins': 0, 'losses': 0, 'draws': 0, 'total_rating': 0, 'match_count': 0, 'match_rating_count': 0, 'members': set()})
    
    for _, row in df.iterrows():
        rating = row.get('Bewertung (Numerisch)', 0)
        if pd.isna(rating):
            rating = 0
        
        # Winner/Loser can contain comma-separated team members
        winner = normalize_name(row['Winner'])
        loser = normalize_name(row['Loser'])
        winners = [normalize_name(w) for w in str(row['Winner']).split(',') if normalize_name(w)] if pd.notna(row['Winner']) and row['Winner'] != '' else []
        losers = [normalize_name(l) for l in str(row['Loser']).split(',') if normalize_name(l)] if pd.notna(row['Loser']) and row['Loser'] != '' else []
        draw_val = row['Draw'] if pd.notna(row['Draw']) and row['Draw'] != '' else None
        participants = parse_participants(row['Teilnehmer'])
        
        if draw_val:
            # Draw match
            draw_participants = parse_participants(draw_val)
            
            # Singles draw (2 wrestlers)
            if len(draw_participants) == 2:
                for p in draw_participants:
                    wrestler_stats[p]['draws'] += 1
                    wrestler_stats[p]['match_count'] += 1
                    if rating > 0:
                        wrestler_stats[p]['total_rating'] += rating
                        wrestler_stats[p]['match_rating_count'] += 1
            
            # Multi-man draw (3+ wrestlers)
            elif len(draw_participants) >= 3:
                for p in draw_participants:
                    wrestler_stats[p]['draws'] += 1
                    wrestler_stats[p]['match_count'] += 1
                    if rating > 0:
                        wrestler_stats[p]['total_rating'] += rating
                        wrestler_stats[p]['match_rating_count'] += 1
                
                # Try to detect tag teams (first half vs second half)
                half = len(draw_participants) // 2
                team1 = set(draw_participants[:half])
                team2 = set(draw_participants[half:])
                
                t1_name = guess_team_from_members(team1)
                t2_name = guess_team_from_members(team2)
                
                if t1_name:
                    team_stats[t1_name]['draws'] += 1
                    team_stats[t1_name]['match_count'] += 1
                if t2_name:
                    team_stats[t2_name]['draws'] += 1
                    team_stats[t2_name]['match_count'] += 1
        
        elif winners and losers:
            # Count per individual
            for w in winners:
                if w:
                    wrestler_stats[w]['wins'] += 1
                    wrestler_stats[w]['match_count'] += 1
                    if rating > 0:
                        wrestler_stats[w]['total_rating'] += rating
                        wrestler_stats[w]['match_rating_count'] += 1
            for l in losers:
                if l:
                    wrestler_stats[l]['losses'] += 1
                    wrestler_stats[l]['match_count'] += 1
                    if rating > 0:
                        wrestler_stats[l]['total_rating'] += rating
                        wrestler_stats[l]['match_rating_count'] += 1
            
            # Detect tag teams: check if winners or losers match known team rosters
            win_set = set(winners)
            loss_set = set(losers)
            
            win_team = guess_team_from_members(win_set)
            loss_team = guess_team_from_members(loss_set)
            
            if win_team:
                team_stats[win_team]['wins'] += 1
                team_stats[win_team]['match_count'] += 1
                team_stats[win_team]['members'].update(win_set)
                if rating > 0:
                    team_stats[win_team]['total_rating'] += rating
                    team_stats[win_team]['match_rating_count'] += 1
            if loss_team:
                team_stats[loss_team]['losses'] += 1
                team_stats[loss_team]['match_count'] += 1
                team_stats[loss_team]['members'].update(loss_set)
                if rating > 0:
                    team_stats[loss_team]['total_rating'] += rating
                    team_stats[loss_team]['match_rating_count'] += 1
    
    return wrestler_stats, team_stats

def compute_score(wins, losses, draws, championship_bonus, avg_rating, match_count):
    """PWI Power Ranking-style score."""
    
    base = (wins * 2) + draws - losses
    quality_bonus = avg_rating * 0.3  # match quality factor
    score = base + quality_bonus + championship_bonus
    
    win_pct = (wins / match_count * 100) if match_count > 0 else 0.0
    return score, win_pct

def generate_ranking(wrestler_stats, team_stats, current_champs, df):
    """Generate ranked lists."""
    
    # --- Singles Ranking ---
    singles = []
    for name, s in wrestler_stats.items():
        if s['match_count'] < 10:
            continue
        
        # Championship bonus
        bonus = 0
        titles = []
        for champ_name, champ_holder in current_champs.items():
            # Handle tag champions (comma-separated)
            champ_list = [c.strip().lower() for c in champ_holder.split(',')]
            if name.lower() in champ_list:
                bonus = max(bonus, CHAMP_BONUS.get(champ_name, 0))  # Use highest bonus
                short = champ_name.replace('PWA ', '').replace('NWA ', 'NWA ').replace(' Championship', '')
                titles.append(short)
        
        avg_r = s['total_rating'] / s['match_rating_count'] if s['match_rating_count'] > 0 else 0
        score, win_pct = compute_score(s['wins'], s['losses'], s['draws'], bonus, avg_r, s['match_count'])
        
        singles.append({
            'name': name,
            'wins': s['wins'],
            'losses': s['losses'],
            'draws': s['draws'],
            'win_pct': win_pct,
            'avg_rating': avg_r,
            'score': score,
            'titles': titles,
        })
    
    singles.sort(key=lambda x: x['score'], reverse=True)
    
    # --- Tag Team Ranking ---
    teams = []
    for name, s in team_stats.items():
        if s['match_count'] < 5:
            continue
        
        # Championship bonus
        bonus = 0
        has_title = False
        champ_holders_str = current_champs.get('PWA World Tag Team Championship', '')
        champ_holders_list = [c.strip() for c in champ_holders_str.split(',')]
        
        # Check if all champ holders are members of this team
        if champ_holders_list and 'members' in s:
            team_member_names = {m.lower() for m in s.get('members', set())}
            champ_names = {c.lower() for c in champ_holders_list}
            if champ_names.issubset(team_member_names) and len(champ_names) >= 1:
                has_title = True
                bonus = 8
        
        avg_r = s['total_rating'] / s['match_rating_count'] if s['match_rating_count'] > 0 else 0
        score, win_pct = compute_score(s['wins'], s['losses'], s['draws'], bonus, avg_r, s['match_count'])
        
        teams.append({
            'name': name,
            'wins': s['wins'],
            'losses': s['losses'],
            'draws': s['draws'],
            'win_pct': win_pct,
            'avg_rating': avg_r,
            'score': score,
            'champion': '🏆' if has_title else '',
        })
    
    teams.sort(key=lambda x: x['score'], reverse=True)
    
    return singles, teams

def generate_markdown(singles, teams, current_champs, df, yearly_rankings=None):
    """Generate the PWI Power Ranking Markdown note."""
    
    now = pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')
    total_matches = len(df)
    total_wrestlers = len(set(
        [normalize_name(w) for w in df['Winner'].dropna()] +
        [normalize_name(l) for l in df['Loser'].dropna()]
    ))
    
    md = f"""---
dg-publish: true
title: "PWI Power Ranking"
aliases: ["Power Ranking", "PWI Ranking"]
---

# PWI Power Ranking – Power Wrestling Alliance

<img src="/z_Images/Banner_PWI.png" width="600" style="display:block; margin: 10px 0;">

> **Stand:** {now} | **Matches gesamt:** {total_matches} | **Qualifikation:** ≥10 Singles / ≥5 Tag Teams

Das **PWI Power Ranking** ist das offizielle Power-Ranking der PWA. Die Wertung basiert auf:
- 📊 **Win-Loss-Draw Record** (Wins ×2, Draws +1, Losses -1)
- 🏆 **Championship Bonus** (Aktuelle Titelträger erhalten Extrapunkte)
- ⭐ **Match-Qualität** (Ø Bewertung fließt ein)

---

## 🥇 Singles Top 50

| # | Wrestler | W | L | D | Win% | Ø★ | Pts |
|:-:|----------|:-:|:-:|:-:|----:|----:|----:|
"""
    
    for i, w in enumerate(singles[:50], 1):
        title_badge = ' 🏆' if w['titles'] else ''
        md += f"| {i} | [[{w['name']}]]{title_badge} | {w['wins']} | {w['losses']} | {w['draws']} | {w['win_pct']:.0f}% | {w['avg_rating']:.0f} | {w['score']:.0f} |\n"
    
    # Current Champions
    md += """
---

## 🏆 Aktuelle Champions

| Titel | Champion | Bonus |
|-------|----------|:-----:|
"""
    for champ_name, champ_holder in sorted(current_champs.items()):
        short = champ_name.replace('PWA ', '').replace('NWA ', '(NWA) ')
        bonus = CHAMP_BONUS.get(champ_name, 0)
        md += f"| {short} | [[{champ_holder}]] | +{bonus} |\n"
    
    # Tag Team Rankings
    md += """
---

## 👥 Tag Team Top 20

| # | Team | W | L | D | Win% | Pts |
|:-:|------|:-:|:-:|:-:|----:|----:|
"""
    
    for i, t in enumerate(teams[:20], 1):
        md += f"| {i} | [[{t['name']}]] {t['champion']} | {t['wins']} | {t['losses']} | {t['draws']} | {t['win_pct']:.0f}% | {t['score']:.0f} |\n"
    
    # Legend
    md += """
---

## 📊 Legende

| Spalte | Bedeutung |
|--------|-----------|
| **#** | Rang |
| **W** | Wins |
| **L** | Losses |
| **D** | Draws |
| **Win%** | Siegquote |
| **Ø★** | Durchschnittliche Match-Bewertung |
| **Pts** | PWI-Punkte (W×2 + D - L + Bonus + Quality) |
| **🏆** | Aktueller Titelträger |

---
*Automatisch generiert vom PWA PWI Power Ranking Generator*
"""

    # Yearly Top 25
    if yearly_rankings:
        md += "---\n\n## 📅 Top 25 pro Jahr (Singles)\n\n"
        for year, rankings in sorted(yearly_rankings.items(), reverse=True):
            md += f"### {year}\n\n| # | Wrestler | W | L | D | Win% | Ø★ | Pts |\n|:-:|----------|:-:|:-:|:-:|----:|----:|----:|\n"
            for i, w in enumerate(rankings[:25], 1):
                badge = ' 🏆' if w['titles'] else ''
                md += f"| {i} | [[{w['name']}]]{badge} | {w['wins']} | {w['losses']} | {w['draws']} | {w['win_pct']:.0f}% | {w['avg_rating']:.0f} | {w['score']:.0f} |\n"
            md += "\n"
        return md

def main():
    print("📊 PWA PWI Power Ranking Generator")
    print("=" * 50)
    
    # Load data
    print("📂 Lade Match-Daten...")
    # The Sync workbook already includes the merged historical matches.
    df = pd.read_excel(SYNC_XLSX)
    df['Datum'] = pd.to_datetime(df['Datum'], errors='coerce')
    print(f"   {len(df)} Matches geladen")
    
    # Find current champions
    print("🏆 Ermittle aktuelle Champions...")
    current_champs = get_current_champions(df)
    for champ, holder in current_champs.items():
        short = champ.replace('PWA ', '').replace('NWA ', '(NWA) ')
        print(f"   {short}: {holder}")
    
    # Compute records
    print("📈 Berechne W-L-D Records...")
    wrestler_stats, team_stats = compute_records(df)
    
    # Generate ranking
    print("📋 Erstelle Rankings...")
    singles, teams = generate_ranking(wrestler_stats, team_stats, current_champs, df)
    
    print(f"   Singles: {len(singles)} Wrestler qualifiziert")
    print(f"   Tag Teams: {len(teams)} Teams qualifiziert")
    print(f"   #1 Singles: {singles[0]['name']} ({singles[0]['score']:.0f} pts)" if singles else "   Keine Singles!")
    print(f"   #1 Tag: {teams[0]['name']} ({teams[0]['score']:.0f} pts)" if teams else "   Keine Teams!")
    
    # Generate yearly rankings (2016+)
    print("📅 Berechne Jahres-Rankings...")
    yearly_rankings = {}
    df['_year'] = df['Datum'].dt.year
    for year in range(2016, 2027):
        ydf = df[(df['_year'] == year)]
        if len(ydf) < 20:
            continue
        y_stats, y_team_stats = compute_records(ydf)
        y_singles, _ = generate_ranking(y_stats, y_team_stats, current_champs, ydf)
        if y_singles:
            yearly_rankings[year] = y_singles
            print(f"   {year}: {len(y_singles)} Wrestler qualifiziert, #1: {y_singles[0]['name']} ({y_singles[0]['score']:.0f} pts)")
    
    # Generate markdown
    print(f"📝 Generiere Notiz...")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    md = generate_markdown(singles, teams, current_champs, df, yearly_rankings)
    OUTPUT_FILE.write_text(md, encoding='utf-8')
    print(f"   ✅ Gespeichert: {OUTPUT_FILE}")
    
    print("\n✅ PWI Power Ranking erfolgreich generiert!")

if __name__ == '__main__':
    main()
