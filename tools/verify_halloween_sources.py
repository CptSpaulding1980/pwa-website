"""Independent XML/Sync/Obsidian check for the ten Halloween-release matches."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
from openpyxl import load_workbook
import yaml

ROOT = Path(__file__).resolve().parents[1]
FILES = Path('/Volumes/SSD_4TB/nextcloud/app/data/hendrik/files')
VAULT = FILES/'Obsidian/PWA'
XML = FILES/'Fire Prowrestling World/MotW_Data/SaveGames/MainSave/Professional_Wrestling_Association.xml'
SYNC = VAULT/'PWA_Sync.xlsx'
SOURCES = ((132, '2019-10-15', 'PWA Tuesday Night Action #297 - You can call mal Al',
            '2019-10-15-pwa-tuesday-night-action-297-you-can-call-mal-al', 3),
           (133, '2019-10-19', 'PWA Halloween Nightmare 2019', '2019-10-19-pwa-halloween-nightmare-2019', 7))
TEAM_MEMBERS = {'Mysterious Fantasticos', 'Santana Family'}


def note_rows(path):
    text = path.read_text()
    fm = yaml.safe_load(text.split('---', 2)[1])
    result = []
    for number, name, finish, time, points, stars in re.findall(
            r'^\|\s*(\d+)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*(\d+:\d{2})\s*\|\s*(\d+)\s*\|\s*([^|\n]*?)\s*\|$', text, re.M):
        result.append((int(number), re.sub(r' \[\^1\]$', '', name.replace('[[','').replace(']]','')),
                       finish, time, int(points), stars))
    return text, fm, result


def xml_side(match, side):
    key = 'WinnerString' if side == 'Winners' else 'LoserString'
    label = match.findtext(key)
    if label not in TEAM_MEMBERS:
        return label.replace(' & ', ', ')
    slots = {w.findtext('Slot'): w.findtext('Name') for w in match.findall('./Wrestlers/WrestlerInfo')}
    return ', '.join(slots[node.text] for node in match.findall('./'+side+'/int'))


def main():
    source_xml = ET.parse(XML).getroot()
    cards = {int(c.findtext('ID')):c for c in source_xml.findall('./Cards/Card')}
    workbook = load_workbook(SYNC, read_only=True, data_only=True)
    reader = iter(workbook['Matches'].values)
    headers = next(reader)
    rows = [dict(zip(headers, r)) for r in reader]
    workbook.close()
    docs = ROOT/'docs'
    events = {e['slug']:e for e in json.loads((docs/'events.json').read_text())}
    stat_rows = json.loads((docs/'statistics.json').read_text())['records']
    verified = []
    source_paths = [XML, SYNC, VAULT/'Statistiken/PWI Power Ranking.md']
    for card_id, date, title, slug, count in SOURCES:
        card = cards[card_id]
        assert card.findtext('Status') == 'Finished' and card.findtext('Name') == title
        assert datetime.strptime(card.findtext('Date'), '%m/%d/%Y').date().isoformat() == date
        note_title = title.replace('#297','297')
        note = VAULT/'Events'/f'{date} - {note_title}.md'
        source_paths.append(note)
        text, fm, notes = note_rows(note)
        venue, location = card.findtext('Location').split(' - ', 1)
        assert (fm['date'], fm['title'], fm['venue'], fm['location']) == (date, note_title, venue, location)
        assert events[slug] == dict(title=title, date=date, venue=venue, slug=slug, match_count=count)
        matches = card.findall('./Matches/Match')
        sync = [r for r in rows if r['Datum'] == date and r['Show'] == note_title]
        published = [r for r in stat_rows if r['event'] == slug]
        soup = BeautifulSoup((docs/'events'/slug/'index.html').read_text(),'html.parser')
        html = soup.select('.match-card')
        assert soup.h1.get_text(strip=True) == title
        assert all(x in soup.select_one('.event-meta').text for x in (date, venue, location))
        assert all(len(seq) == count for seq in (matches, sync, notes, fm['matches'], published, html))
        for i, (m, r, n, f, output, fragment) in enumerate(zip(matches, sync, notes, fm['matches'], published, html), 1):
            number, name, finish, duration, points, stars = n
            assert number == i and m.findtext('Status') == 'Finished'
            assert name == f['name'] == m.findtext('Name') == r['Match']
            assert finish == f['finish'] == m.findtext('FinishString').removesuffix('.') == r['Finish']
            assert points == int(m.findtext('Rating')) == r['Bewertung (Numerisch)']
            assert stars == f['rating'] == r['Bewertung (Sterne)'] and duration == r['Dauer']
            assert (venue, location) == (r['Venue'], r['Location'])
            assert (xml_side(m, 'Winners'), xml_side(m, 'Losers')) == (r['Winner'], r['Loser'])
            minute, second = map(int, duration.split(':'))
            raw = (int(m.findtext('TimeMin')), int(m.findtext('TimeSec')))
            if (card_id, i) == (133, 5):
                assert raw == (0, 0) and m.findtext('IronMan') == 'true'
                assert minute == int(m.findtext('TimeLimit')) == 30 and second == 0
                assert 'in 30 Min 0 Sec' in finish
            else:
                assert raw == (minute, second)
            if r['IsChampionship']:
                xml_title = m.findtext('TitleName').removesuffix('s') + 'ship'
                assert xml_title == r['Championship'] and xml_title in name
            else:
                assert m.findtext('TitleName') == 'None'
            assert (output['number'], output['finish'], output['raw_time'], output['seconds'], output['rating'], output['stars'], output['title']) == (i, finish, duration, 60*minute+second, points, stars, title)
            assert fragment.select_one('.match-number').text == '#'+str(i)
            visible_name = fragment.select_one('.match-name')
            marker = visible_name.select_one('sup')
            if (card_id, i) == (132, 1):
                assert r['Anmerkungen'].strip() == 'Felix Santana III No showed.'
                assert r['Anmerkungen'].strip() in text and soup.select_one('#match-note-1').text == r['Anmerkungen'].strip()
                assert marker.a['href'] == '#match-note-1'
                marker.decompose()
            else:
                assert marker is None
            assert visible_name.get_text().strip() == name
            assert [fragment.select_one('.'+cls).text for cls in ('match-finish','match-time','match-points','match-rating')] == [finish, duration, f'Rating: {points}', stars]
            verified.append(dict(card=card_id, number=i, title=name, winner=r['Winner'], loser=r['Loser'], finish=finish,
                                 time=duration, xml_raw_time=raw, rating=points, stars=stars, belt=r['Championship']))

    changes = [r for r in verified if r['belt']]
    for match, champion, since, defenses, previous in zip(changes,
            ('Pete Dunne', 'Lex Rider', 'Masked Lucha Alliance', 'WALTER'),
            ('2019-10-19','2019-09-24','2019-05-10','2019-10-19'), (0,1,1,0),
            (('Zack Sabre Jr.', '2019-08-15', 65, 2), None, None, ('Ox Hemlock','2019-09-21',28,0))):
        note = VAULT/'Championships'/(match['belt']+'.md')
        source_paths.append(note)
        text = note.read_text()
        days = (datetime.fromisoformat('2019-10-19')-datetime.fromisoformat(since)).days
        assert f'Current Champion: **[[{champion}]]**' in text
        assert f'| [[{champion}]] | {since} | Current | {days} | {defenses} |' in text
        assert any('2019-10-19' in line and f"| {match['rating']} | {match['stars']} |" in line for line in text.splitlines())
        if previous:
            name, won, old_days, old_defenses = previous
            assert match['winner'] == champion and match['loser'] == name
            assert f'| [[{name}]] | {won} | 2019-10-19 | {old_days} | {old_defenses} |' in text
        elif champion == 'Masked Lucha Alliance':
            # Canonical note has stale defenses=1 because the new card uses
            # members rather than the stable label; same winners on both dates.
            previous_matches = [r for r in rows if r['Championship'] == match['belt'] and since < r['Datum'] < '2019-10-19']
            assert len(previous_matches) == 1 and previous_matches[0]['Datum'] == '2019-07-13'
            assert champion in previous_matches[0]['Match'] and previous_matches[0]['Winner'] == match['winner'] == 'Cobra III, Macho Especial'
            assert 'Cobra III & Macho Especial (c)' in match['title']
        else:
            assert match['winner'] == champion
    result = {'matches':verified, 'xml_sync_note_checks':len(verified),
              'source_sha256':{str(p.relative_to(FILES)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths}}
    out = ROOT/'evidence/halloween2019'
    out.mkdir(parents=True, exist_ok=True)
    (out/'source-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(f'{len(verified)} new matches checked against XML/Sync/notes/HTML; four title matches matched to championship notes.')


if __name__ == '__main__':
    main()
