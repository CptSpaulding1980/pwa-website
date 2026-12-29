"""Seite /events/: alle Shows des PWA-Kosmos (PWA aktuell, PWA History, PWA Classic, Other Leagues) in einer filterbaren Liste.

Die Zeilen stehen fertig im HTML; assets/scripts/event-archive.js blendet nur ein, aus und sortiert um.
Kartenbewertung = Durchschnitt der numerischen Matchratings einer Show (Segmente und Matches ohne Rating zählen nicht).
"""
from collections import Counter
from html import escape
import re
import unicodedata

from leagues import german, number

# Herkunft einer PWA-Show: in welcher Excel-Datei der Pipeline sie steht. Alles Übrige ist PWA_History (von Hand gepflegt).
EXPORTS = {'pwa': 'PWA_Export.xlsx', 'classic': 'PWA_Classic_Export.xlsx'}
PWA_SOURCES = [('pwa', 'PWA', 'PWA_2019-ff.png'), ('history', 'PWA History', 'PWA_1990-2018.png'), ('classic', 'PWA Classic', 'PWA_1982-1989.png')]
QUALITY = [(92, '★★★★½ und besser'), (84, '★★★★ und besser'), (76, '★★★½ und besser'), (68, '★★★ und besser')]
SORTS = [('new', 'Neueste zuerst'), ('old', 'Älteste zuerst'), ('best', 'Beste Karte zuerst'), ('worst', 'Schwächste Karte zuerst'), ('long', 'Meiste Matches zuerst')]
# Untergrenzen wie STAR_MAP in scripts/pwa/pwa_manager_part1.py
STARS = [(107, '★★★★★★'), (106, '★★★★★¾'), (105, '★★★★★½'), (104, '★★★★★¼'), (100, '★★★★★'), (96, '★★★★¾'), (92, '★★★★½'), (88, '★★★★¼'),
         (84, '★★★★'), (80, '★★★¾'), (76, '★★★½'), (72, '★★★¼'), (68, '★★★'), (64, '★★½'), (60, '★★'), (56, '★½'), (50, '★')]


def stars(rating):
    return next((s for limit, s in STARS if rating >= limit), 'DUD')


def squash(text):
    return re.sub(r'\s+', ' ', str(text)).strip()


def fold(text):
    """Suchtext: klein, ohne Akzente (event-archive.js behandelt die Eingabe genauso)."""
    return squash(''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c)).lower())


def plain(text):
    """Matchname ohne Wikilinks, Fußnoten und HTML."""
    text = re.sub(r'\[\^\w+\]', '', text)
    text = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]+)\]\]', r'\1', text)
    return squash(re.sub(r'<[^>]+>', '', text))


def series(title):
    """„PWA Tuesday Night Action 296 - Landfall“ -> „PWA Tuesday Night Action“ (ohne Nummer, Jahr und Untertitel)."""
    base = re.split(r'\s+[-–(]|\s+#?\d', squash(title))[0]
    return re.sub(r'\s+[IVXL]+$', '', base)


def average(ratings):
    ratings = [r for r in ratings if r]
    return sum(ratings) / len(ratings) if ratings else None


def read_sheet(path):
    """Excel-Datei der Pipeline -> {(Datum, Show): [Zeile, ...]}"""
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    lines = book.worksheets[0].iter_rows(values_only=True)
    head = next(lines)
    shows = {}
    for line in lines:
        row = dict(zip(head, line))
        if row.get('Datum') and row.get('Show'):
            shows.setdefault((iso(row['Datum']), squash(row['Show'])), []).append(row)
    book.close()
    return shows


def iso(value):
    if hasattr(value, 'strftime'):
        return value.strftime('%Y-%m-%d')
    text = str(value).strip()[:10]
    us = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', text)
    return '{2}-{0:0>2}-{1:0>2}'.format(*us.groups()) if us else text


def collect(vault, events, records, leagues, site):
    """Alle Shows als einheitliche Datensätze, neueste zuerst. Shows, die eine Liga für die PWA austrägt, stehen nur einmal drin (als PWA-Show)."""
    origin = {key: source for source, name in EXPORTS.items() for key in read_sheet(vault / name)}
    sheet = read_sheet(vault / 'PWA_Sync.xlsx')
    cards = {}
    for r in records:
        cards.setdefault(r['event'], []).append(r)
    shows = []
    for e in events:
        key = (e['date'], squash(e['title']))
        card = sorted(cards.get(e['slug'], []), key=lambda r: r['number'])
        rows = sheet.get(key, [])
        shows.append(dict(
            source=origin.get(key, 'history'), date=e['date'], title=squash(e['title']), url='{}/events/{}/'.format(site.prefix, e['slug']),
            venue='' if e['venue'] == 'Unknown' else e['venue'] or '', location=e.get('location') or '', matches=e['match_count'],
            rating=average([r['rating'] for r in card if r.get('kind', 'match') == 'match']),
            main=plain(card[-1]['name']) if card else '',
            championship=any(str(r.get('IsChampionship')) == 'True' for r in rows),
            search=[plain(r['name']) for r in card] + [str(r.get('Teilnehmer') or '') for r in rows]))
    known = {(e['date'], e['title']) for e in events}
    for l in leagues:
        for e in l['events']:
            if e['pwa'] and (e['date'], e['name']) in known:
                continue
            if e['pwa']:
                print('  !! {} {} ({}) hat keine PWA-Eventseite und fehlt in der Liste'.format(e['date'], e['name'], l['short']))
                continue
            shows.append(dict(
                source=l['slug'], date=e['date'], title=squash(e['name']), url=site.event_url(l, e), venue=e['venue'], location=e['location'],
                matches=len(e['matches']), rating=average([m['rating'] for m in e['matches']]),
                main=e['matches'][-1]['name'] if e['matches'] else '', championship=any(m['title'] for m in e['matches']),
                search=[l['name']] + [x for m in e['matches'] for x in [m['name']] + m['participants']]))
    # stabil: bei gleichem Datum bleibt die spätere Show der Quelle oben
    return sorted(reversed(shows), key=lambda s: s['date'], reverse=True)


def options(pairs, everything):
    return '<option value="">{}</option>'.format(everything) + ''.join('<option value="{}">{}</option>'.format(escape(str(v)), escape(t, False)) for v, t in pairs)


def render(shows, leagues, logo, prefix, script):
    sources = PWA_SOURCES + [(l['slug'], l['short'], l['logo']) for l in leagues]
    images = {key: escape(logo(image)) if image else '' for key, _, image in sources}
    labels = {key: label for key, label, _ in sources}
    counts = Counter(s['source'] for s in shows)
    names = Counter(series(s['title']) for s in shows)
    repeated = sorted(((n, c) for n, c in names.items() if c >= 3), key=lambda x: (-x[1], x[0]))
    years = sorted({s['date'][:4] for s in shows}, reverse=True)
    decades = sorted({y[:3] for y in years}, reverse=True)

    chips = ''.join('<label class="archive-chip"><input type="checkbox" name="liga" value="{}">{}<span>{} <small>{}</small></span></label>'.format(
        key, '<img src="{}" alt="" width="28" height="28">'.format(images[key]) if images[key] else '', escape(label, False), counts[key])
        for key, label, _ in sources if counts[key])
    select = '<label>{}<select name="{}">{}</select></label>'
    form = '<form class="archive-filter" role="search" aria-label="Events filtern" hidden>\n<fieldset><legend>Liga</legend>{}</fieldset>\n<div class="archive-fields">'.format(chips)
    form += '<label class="archive-search">Suche<input type="search" name="q" placeholder="Show, Wrestler, Match, Halle" autocomplete="off"></label>'
    form += select.format('Zeitraum', 'jahr', '<option value="">Alle Jahre</option>' + ''.join(
        '<optgroup label="{0}0er"><option value="{0}">Alle {0}0er</option>{1}</optgroup>'.format(d, ''.join('<option>{}</option>'.format(y) for y in years if y[:3] == d)) for d in decades))
    form += select.format('Show-Reihe', 'reihe', options([(n, '{} ({})'.format(n, c)) for n, c in repeated], 'Alle Reihen'))
    form += select.format('Kartenbewertung', 'wertung', options(QUALITY + [('-68', 'unter ★★★')], 'Alle Bewertungen'))
    form += select.format('Kartengröße', 'matches', options([(n, 'ab {} Matches'.format(n)) for n in (2, 3, 5)], 'Alle Größen'))
    form += select.format('Sortierung', 'sort', ''.join('<option value="{}">{}</option>'.format(*s) for s in SORTS))
    form += '<label class="archive-check"><input type="checkbox" name="titel" value="1">Nur Shows mit Titelmatch</label><button type="reset">Zurücksetzen</button></div></form>'

    rows = []
    for s in shows:
        place = ', '.join(dict.fromkeys(p for p in (s['venue'], s['location']) if p))
        rating = '<span class="stars">{}</span><small>Ø {:.1f}</small>'.format(stars(s['rating']), s['rating']).replace('.', ',') if s['rating'] else '<small>ohne Wertung</small>'
        text = fold(' '.join([s['date'], german(s['date']), s['title'], labels[s['source']], place] + s['search']))
        text = ' '.join(dict.fromkeys(re.split(r'[\s,]+', text)))  # jedes Wort nur einmal, die Suche prüft Wort für Wort
        rows.append('<a class="event-link" href="{url}" data-liga="{source}" data-date="{date}" data-rating="{rate}" data-matches="{n}" data-titel="{t}" data-reihe="{r}" data-text="{x}">'
                    '<time class="event-date" datetime="{date}">{day}</time>{img}<span class="event-title">{title}<small>{meta}</small>{main}</span>'
                    '<span class="event-count">{count}</span><span class="event-rating">{rating}</span></a>'.format(
                        url=escape(s['url']), source=s['source'], date=s['date'], rate='{:.2f}'.format(s['rating']) if s['rating'] else '', n=s['matches'], t=int(s['championship']),
                        r=escape(series(s['title'])), x=escape(text), day=german(s['date']),
                        img='<img src="{}" alt="" width="44" height="44" loading="lazy">'.format(images[s['source']]) if images[s['source']] else '<span></span>',
                        title=escape(s['title'], False), meta=' · '.join(escape(x, False) for x in (labels[s['source']], place) if x),
                        main='<small class="event-main">{}</small>'.format(escape(s['main'], False)) if s['main'] else '',
                        count=number(s['matches'], 'Match', 'Matches'), rating=rating))
    return ('<nav class="breadcrumb">\n  <a href="{p}/">Home</a> › Events\n</nav>\n<h1>Alle Events</h1>\n'
            '<p class="archive-lead">Jede Show aus PWA, PWA History, PWA Classic und den Ligen daneben. Die Kartenbewertung ist der Durchschnitt aller Matchratings einer Show.</p>\n'
            '{form}\n<p class="archive-count" role="status">{n}</p>\n<div class="event-list event-archive">\n{rows}\n</div>\n'
            '<p class="archive-empty" hidden>Keine Show passt zu diesen Filtern.</p>\n<script src="{script}" defer></script>').format(
                p=prefix, form=form, n=number(len(shows), 'Show', 'Shows'), rows='\n'.join(rows), script=script)
