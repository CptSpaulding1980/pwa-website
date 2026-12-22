"""Fail-closed championship snapshots: canonical reign + independent XML result.

A match winner alone never defines the current holder. Legacy/untrusted state is
baselined without announcing transitions. Source disagreement leaves state intact.
"""
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

TITLE_MAP = {
    'PWA World Heavyweight Champion': 'PWA World Heavyweight Championship',
    'PWA World Tag Team Champions': 'PWA World Tag Team Championship',
    'PWA Junior Heavyweight Champion': 'PWA Junior Heavyweight Championship',
    'PWA International Champion': 'PWA International Championship',
}
TITLES = set(TITLE_MAP.values())


def text(value):
    import pandas as pd
    return '' if pd.isna(value) else str(value).strip()


def holder(value, title):
    value = text(value)
    if 'Tag Team' in title:
        # Share the existing maintained team identity map with note generation.
        from pwa_manager_part2 import resolve_champion_for_tag_title
        return resolve_champion_for_tag_title(re.split(r'\s*,\s*|\s+&\s+', value))
    return value


def dated(value):
    import pandas as pd
    # Parse per cell: mixed Excel timestamps/ISO/DD.MM.YYYY must not coerce
    # valid later dates to NaT through vectorized format inference.
    value = text(value)
    if not value:
        return None
    date = pd.to_datetime(value, errors='coerce', dayfirst=bool(re.match(r'^\d{2}\.\d{2}\.', value)))
    return date.strftime('%Y-%m-%d') if pd.notna(date) else None


def decisive(row):
    draw = text(row.get('Draw', '')).lower()
    flag = text(row.get('IsChampionship', '')).lower()
    finish = text(row.get('Finish', '')).lower()
    return (flag in ('true', '1', '1.0') and draw in ('', 'false', '0', '0.0')
            and not any(word in finish for word in ('draw', 'time limit', 'no contest', 'disqualification', 'count out', 'countout', 'dq'))
            and bool(text(row.get('Winner', ''))) and bool(text(row.get('Loser', ''))))


def verified_snapshot(sync_path, notes_dir, xml_path):
    import pandas as pd
    df = pd.read_excel(sync_path)
    rows = []
    for raw in df.to_dict('records'):
        title = TITLE_MAP.get(text(raw.get('Championship')), text(raw.get('Championship')))
        if title not in TITLES or not decisive(raw):
            continue
        date = dated(raw.get('Datum'))
        if date:
            rows.append(dict(title=title, date=date, new=holder(raw['Winner'], title),
                             loser=holder(raw['Loser'], title), show=text(raw.get('Show'))))
    rows.sort(key=lambda r: r['date'])
    xml_rows = []
    for card in ET.parse(xml_path).getroot().findall('./Cards/Card'):
        date = dated(card.findtext('Date'))
        for match in card.findall('.//Match'):
            title = TITLE_MAP.get(match.findtext('TitleName'), match.findtext('TitleName'))
            if title not in TITLES:
                continue
            slots = {w.findtext('Slot'): w.findtext('Name') for w in match.findall('.//WrestlerInfo')}
            winner = ', '.join(slots[n.text] for n in match.findall('./Winners/int') if n.text in slots)
            loser = ', '.join(slots[n.text] for n in match.findall('./Losers/int') if n.text in slots)
            if not decisive(dict(IsChampionship=True, Winner=winner, Loser=loser, Finish=match.findtext('FinishString') or '')):
                continue
            xml_rows.append(dict(title=title, date=date, new=holder(winner, title),
                                 loser=holder(loser, title), show=(card.findtext('Name') or '').replace('#', '').strip()))
    champions, starts, evidence = {}, {}, {}
    for title in sorted(TITLES):
        path = Path(notes_dir) / (title + '.md')
        if not path.exists():
            # Only titles in this dataset are required (isolated fixture support).
            if any(r['title'] == title for r in rows + xml_rows):
                raise ValueError(f'Missing canonical championship note: {title}')
            continue
        note = path.read_text(encoding='utf-8')
        current = re.findall(r'^Current Champion: \*\*\[\[([^\]]+)\]\]\*\*', note, re.M)
        history_section = note.split('## History', 1)[-1].split('\n## ', 1)[0]
        history = re.findall(r'^\| \[\[([^\]]+)\]\] \| (\d{4}-\d{2}-\d{2}) \| ([^|]+) \|', history_section, re.M)
        active = [(h, d) for h, d, end in history if end.strip() == 'Current']
        if len(current) != 1 or len(active) != 1 or active[0][0] != current[0]:
            raise ValueError(f'Ambiguous canonical current reign: {title}')
        champion, start = active[0]
        candidates = [r for r in rows if r['title'] == title and r['date'] == start and r['new'] == champion and r in xml_rows]
        unique = {tuple(sorted(r.items())) for r in candidates}
        if len(unique) != 1:
            raise ValueError(f'Current reign lacks unique Sync/XML acquisition evidence: {title}')
        event = dict(next(iter(unique)))
        prior = [h for h, d, end in history if end.strip() == start and d <= start]
        if len(prior) == 1 and event['loser'] == prior[0]:
            event['previous'] = prior[0]
            evidence[title] = event
        champions[title], starts[title] = champion, start
    if not champions:
        raise ValueError('No independently verified current championships')
    return dict(schema_version=2, champions=champions, reign_starts=starts,
                source='canonical-history+xml+sync', updated=datetime.now().isoformat()), evidence


def detect(before, sync_path, notes_dir, xml_path):
    snapshot, evidence = verified_snapshot(sync_path, notes_dir, xml_path)
    changes = []
    if before.get('schema_version') == 2 and before.get('source') == snapshot['source']:
        for title, event in evidence.items():
            old = before.get('champions', {}).get(title)
            old_start = dated(before.get('reign_starts', {}).get(title))
            if (old and old != event['new'] and old == event['previous']
                    and old_start and old_start < event['date']):
                changes.append(event)
    return changes, snapshot
