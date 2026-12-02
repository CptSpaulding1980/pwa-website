"""Build the bounded PWA release from frozen history and audited increments."""
import copy
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from html import escape

ROOT = Path(__file__).resolve().parent
SNAPSHOT_SHA = '42eadf4da16210e55b277ae87a7ae4dd731106e76b6251fb2db8e0792a7d75d0'


@dataclass(frozen=True)
class Event:
    date: str
    note_title: str
    sha: str
    numbers: tuple
    title: str = ''
    footnote: str = ''

    @property
    def note(self):
        return f'{self.date} - {self.note_title}.md'

    @property
    def slug(self):
        from build import slugify
        return slugify(f'{self.date} - {self.note_title}')


EVENTS = (
    Event('2019-10-08', 'PWA Tuesday Night Action 296 - Landfall',
          'a58f5ae6089d3ce9731a87c7f13532a8328998e283cd9b0d483921b72aaaf4ed',
          ((78, 1200), (81, 829), (83, 1220))),
    Event('2019-10-15', 'PWA Tuesday Night Action 297 - You can call mal Al',
          '0d71f880a49ffc3f184c56317914d7dca4e3fa926db340bf4be12e64941da2f4',
          ((86, 1352), (58, 292), (73, 1369)),
          title='PWA Tuesday Night Action #297 - You can call mal Al',
          footnote='Felix Santana III No showed.'),
    Event('2019-10-19', 'PWA Halloween Nightmare 2019',
          'ffe50465e5adce5fa5e996e870fcb9335d605984d6ded7882d2d4acb8363a439',
          ((74, 868), (83, 1539), (90, 1795), (83, 1602), (98, 1800), (79, 1980), (64, 1127))),
)
# Preserve visible source labels. These four match types are not wrestlers.
STIPULATIONS = ('Falls Count Anywhere', 'Submission', 'Iron Man', 'Street Fight')
# The audited card has this exact spelling; the frozen archive has no profile
# at that canonical slug. Do not invent a URL or repoint the historical route.
TEXT_ONLY_PARTICIPANTS = ('Tetsuya Naito',)


def snapshot():
    raw = (ROOT/'content/published-tna295.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != SNAPSHOT_SHA:
        raise ValueError('Published historical source snapshot changed')
    return json.loads(raw)


def validated_note(event=EVENTS[0]):
    import build
    raw = (build.VAULT/'Events'/event.note).read_bytes()
    if hashlib.sha256(raw).hexdigest() != event.sha:
        raise ValueError((event.title or event.note_title) + ' source changed; a fresh source audit is required')
    return raw.decode('utf-8')


def event_data(event):
    from build import parse_frontmatter
    from match_statistics import event_rows
    fm, body = parse_frontmatter(validated_note(event))
    rows = event_rows(body)
    if (str(fm['date']) != event.date or fm['title'] != event.note_title
            or tuple((r['rating'], r['seconds']) for r in rows) != event.numbers
            or [r['number'] for r in rows] != list(range(1, len(event.numbers)+1))):
        raise ValueError('Event differs from audited full-card evidence: ' + event.note)
    if event.footnote and f'[^1]: {event.footnote}' not in body.splitlines():
        raise ValueError('Missing audited event footnote')
    return fm, [dict(r, event=event.slug, date=event.date, title=event.title or fm['title'],
                     source='Events/'+event.note, name_format='wiki', kind='match') for r in rows]


def statistics():
    from match_statistics import analyze
    frozen = snapshot()
    before = frozen['statistics']
    new_rows = [r for event in EVENTS for r in event_data(event)[1]]
    # Include published empty events too, not only events represented by matches.
    events = ({r['event'] for r in before['records']} | {e.slug for e in EVENTS}
              | {r['slug'] for r in frozen['data']['events.json']}) - set(before['event_aliases'])
    result = analyze(copy.deepcopy(before['records']) + new_rows, events)
    result['event_aliases'] = before['event_aliases']
    result['excluded_alias_records'] = before['excluded_alias_records']
    result['summary']['duplicates_removed'] = before['summary']['duplicates_removed']
    result['summary']['event_urls'] = before['summary']['event_urls'] + len(EVENTS)
    return result


def match_name(value):
    from build import convert_wikilinks
    for label in STIPULATIONS + TEXT_ONLY_PARTICIPANTS:
        value = value.replace(f'[[{label}]]', label)
    return convert_wikilinks(value)


def event_source(event, fm, rows):
    import build
    title = rows[0]['title']
    body = build.breadcrumb('Events','/events/',title)
    body += '<h1>'+escape(title)+'</h1><div class="event-header"><div class="event-meta">'
    for label, value in [('Date',event.date),('Venue',fm['venue']),('Location',fm['location'])]:
        body += '<strong>'+label+':</strong> '+escape(value)+'<br>\n'
    body += '</div></div><h2>Matches</h2>\n'
    for row in rows:
        name = row['name']
        note_marker = ''
        if event.footnote and name.endswith(' [^1]'):
            name = name[:-5]
            note_marker = ' <sup><a href="#match-note-1" aria-label="Anmerkung 1">1</a></sup>'
        body += ('<div class="match-card"><span class="match-number">#{number}</span>'
                 '<div class="match-details"><div class="match-name">{name}{note_marker}</div>'
                 '<div class="match-finish">{finish}</div><div class="match-meta">'
                 '<span class="match-time">{time}</span> '
                 '<span class="match-points">Rating: {rating:g}</span> '
                 '<span class="match-rating">{stars}</span></div></div></div>\n').format(
                     number=row['number'], name=match_name(name), note_marker=note_marker,
                     finish=escape(row['finish']), time=row['raw_time'],
                     rating=row['rating'], stars=escape(row['stars']))
    if event.footnote:
        body += '<h2>Anmerkungen</h2><ol><li id="match-note-1">'+escape(event.footnote)+'</li></ol>'
    record = dict(title=title, date=event.date, venue=fm['venue'], slug=event.slug, match_count=len(rows))
    return record, build.html_page(title,body)


def event_route(event):
    return 'events/'+event.slug+'/index.html'


def render(root):
    """Render exclusively from protected archival and audited incremental sources."""
    import build
    from match_statistics import render as render_statistics, ROUTES
    from scoped_titles import title_pages
    frozen = snapshot()
    cards = {event: event_data(event) for event in EVENTS}
    pages = dict(frozen['pages'])
    # Render the HTML deltas before Home reads current champions.
    pages.update(title_pages(pages, cards[EVENTS[-1]][1], match_name))
    data = copy.deepcopy(frozen['data'])
    for event, (fm, rows) in cards.items():
        record, html = event_source(event, fm, rows)
        pages[event_route(event)] = html
        data['events.json'].append(record)
    for route, text in pages.items():
        target = root/route
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(text,encoding='utf-8')
    # Stable descending sort preserves relative order at all historical dates.
    data['events.json'].sort(key=lambda r:r['date'],reverse=True)
    for name, values in data.items():
        (root/name).write_text(json.dumps(values,indent=2,ensure_ascii=False),encoding='utf-8')
    stats = statistics()
    (root/'statistics.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf-8')
    for kind, (_, slug) in ROUTES.items():
        path = root/'rankings'/slug/'index.html'
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(build.html_page('Statistiken',render_statistics(stats,kind,build.PREFIX)),encoding='utf-8')
    build.generate_index_pages(data['events.json'],data['wrestlers.json'],data['championships.json'])
    build.generate_homepage(data['events.json'],data['wrestlers.json'],data['championships.json'])
    return data


def build_release():
    import build
    import shutil
    frozen = snapshot()
    # Never overwrite published-only media with unreviewed regenerated charts.
    for route, digest in frozen['assets'].items():
        target = build.DOCS/route
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError('Protected published asset differs: '+route)
    approved = set(frozen['pages']) | {event_route(event) for event in EVENTS}
    extra = {p.relative_to(build.DOCS).as_posix() for p in build.DOCS.rglob('*.html')} - approved
    if extra:
        raise ValueError('Unapproved generated routes must be archived outside docs: '+str(sorted(extra)))
    (build.DOCS/'styles').mkdir(parents=True,exist_ok=True)
    shutil.copy2(ROOT/'assets/styles/main.css',build.DOCS/'styles/main.css')
    data = render(build.DOCS)
    print('Scoped release through Halloween Nightmare:', {key:len(value) for key,value in data.items()})
    print('Archived history, PWI and media preserved; only audited event and title deltas.')
