"""Bereich „Other Leagues“: /other-leagues/ und je Liga eine eigene kleine Website darunter.

Daten: Obsidian/PWA/Other Leagues/other-leagues.json (schreibt die Pipeline, scripts/pwa/other_leagues.py).
Aussehen: leagues/<slug>/ – siehe leagues/README.md. Jede Liga lädt ihr eigenes style.css nach main.css.
"""
import belts
from html import escape
from pathlib import Path
import hashlib
import json
import re
import shutil
from urllib.parse import quote

BASE = '/other-leagues'
THEMES = Path(__file__).resolve().parent / 'leagues'
SUBNAV = [('Übersicht', ''), ('Shows', 'events/'), ('Titel', 'titles/'), ('Statistiken', 'statistics/'), ('Roster', 'roster/')]


def load(vault):
    source = vault / 'Other Leagues' / 'other-leagues.json'
    if not source.is_file():
        raise FileNotFoundError(f'{source} fehlt – erst die Pipeline (pwa-data) laufen lassen')
    return json.loads(source.read_text(encoding='utf-8'))['leagues']


def note_urls(leagues):
    """Obsidian-Linkziel „Other Leagues/…“ -> URL, für Links aus den Wrestler-Profilen."""
    urls = {'Other Leagues/Other Leagues': BASE + '/'}
    for l in leagues:
        note, url = 'Other Leagues/{0}/'.format(l['short']), '{}/{}/'.format(BASE, l['slug'])
        urls[note + l['short']] = url
        urls[note + l['short'] + ' Titles'] = url + 'titles/'
        urls[note + l['short'] + ' Roster'] = url + 'roster/'
        urls[note + l['short'] + ' Statistics'] = url + 'statistics/'
        for t in l['titles']:
            urls[note + 'Titles/' + t['name']] = url + 'titles/{}/'.format(t['slug'])
        for e in l['events']:
            urls[note + 'Events/' + e['note']] = url + 'events/{}/'.format(e['slug'])
    return urls


def german(iso):
    return '.'.join(reversed(iso.split('-')))


def number(n, one, many):
    return '{} {}'.format(n, one if n == 1 else many)


class Site:
    def __init__(self, leagues, events, wrestlers, docs, prefix, render, logo):
        self.leagues, self.docs, self.prefix, self.render, self.logo = leagues, docs, prefix, render, logo
        self.profiles = {w['name']: '{}/wrestlers/{}/'.format(prefix, w['slug']) for w in wrestlers}
        self.pwa_events = {(e['date'], e['title']): '{}/events/{}/'.format(prefix, e['slug']) for e in events}

    # ------------------------------------------------------------ Bausteine
    def person(self, name):
        url = self.profiles.get(name)
        return '<a href="{}">{}</a>'.format(url, escape(name, False)) if url else escape(name, False)

    def linked(self, text, names):
        known = sorted({n for n in names if n in self.profiles}, key=len, reverse=True)
        if not known:
            return escape(text, False)
        parts = re.split(r'(?<!\w)(' + '|'.join(map(re.escape, known)) + r')(?!\w)', text)
        return ''.join(self.person(p) if i % 2 else escape(p, False) for i, p in enumerate(parts))

    @staticmethod
    def headline(m):
        """Matchname -> (Titelzeile, übriger Zusatz, Paarung). Der Titel steht auf der Karte in einer eigenen Zeile und
        wird deshalb aus dem Zusatz genommen; „(vacant)“ gehört zum Titel, nicht zu einem Wrestler."""
        prefix, _, card = m['name'].rpartition(': ')
        title = m['title']
        if title:
            hit = re.search(re.escape(title) + r'( \(vacant\))?', prefix, re.I)
            if hit:
                title += hit[1] or ''
                rest = (prefix[:hit.start()].strip(' -–:'), prefix[hit.end():].strip(' -–:'))
                prefix = ' - '.join(p for p in rest if p)
        return title, prefix, card

    def pairing(self, m):
        """„A vs. B“ in Seiten zerlegt (Sieger/Verlierer als Klasse), damit eine Liga daraus eine Fight Card gestalten kann."""
        _, prefix, card = self.headline(m)
        sides = card.split(' vs. ')
        if len(sides) != 2 or not m['side_a'] or not m['side_b']:
            return self.linked('{}: {}'.format(prefix, card) if prefix else card, m['participants'])
        won = set(m['winners'])
        html = '<span class="match-prefix">{}:</span> '.format(escape(prefix, False)) if prefix else ''
        parts = []
        for text, people, css in ((sides[0], m['side_a'], 'side-a'), (sides[1], m['side_b'], 'side-b')):
            state = 'drew' if not won else 'won' if won & set(people) else 'lost'
            parts.append('<span class="match-side {} {}"><span class="match-team">{}</span></span>'.format(css, state, self.linked(text, m['participants'])))
        return html + ' <span class="match-vs">vs.</span> '.join(parts)

    def url(self, league, path=''):
        return '{}{}/{}/{}'.format(self.prefix, BASE, league['slug'], path)

    def event_url(self, league, event):
        if event['pwa']:
            return self.pwa_events.get((event['date'], event['name']))
        return self.url(league, 'events/{}/'.format(event['slug']))

    def event_link(self, league, event):
        url = self.event_url(league, event)
        name = escape(event['name'], False)
        return '<a href="{}">{}</a>'.format(url, name) if url else name

    def champion(self, reign):
        members = ' &amp; '.join(self.person(n) for n in reign['members'])
        if reign['champion'] == ' & '.join(reign['members']):
            return members
        return '{} <small>({})</small>'.format(escape(reign['champion'], False), members)

    def show_list(self, league, events):
        if not events:
            return '<p class="league-empty">Noch keine Show im Archiv.</p>'
        return '<div class="event-list">' + ''.join(
            '<a class="event-link" href="{}"><time class="event-date" datetime="{}">{}</time><span class="event-title">{}<small>{}</small></span><span class="event-count">{}</span></a>'.format(
                self.event_url(league, e), e['date'], german(e['date']), escape(e['name'], False), escape(e['venue'], False),
                number(len(e['matches']), 'Match', 'Matches')) for e in reversed(events)) + '</div>'

    @staticmethod
    def holders(league):
        """Wrestler -> titles currently held in this league."""
        out = {}
        for t in league['titles']:
            if t['reigns'] and not t['reigns'][-1]['lost']:
                for name in t['reigns'][-1]['members']:
                    out.setdefault(name, []).append(t['name'])
        return out

    def roster_table(self, rows, holders={}):
        if not rows:
            return '<p class="league-empty">Noch keine Matches.</p>'
        return '<table class="league-roster"><thead><tr>' + ''.join('<th scope="col">{}</th>'.format(h) for h in ('Wrestler', 'Matches', 'W', 'L', 'D', 'Ø Rating')) + '</tr></thead><tbody>' + ''.join(
            '<tr><td>{}</td><td>{matches}</td><td>{wins}</td><td>{losses}</td><td>{draws}</td><td>{avg}</td></tr>'.format(self.person(r['name']) + ''.join(' ' + belts.image(t, prefix=self.prefix).replace('alt=""', 'alt="{0}" title="{0}"'.format(escape(t))) for t in holders.get(r['name'], [])), **r) for r in rows) + '</tbody></table>'

    # -------------------------------------------------------------- Seiten
    def write(self, league, path, title, body, current=None):
        """Eine Ligaseite: eigener Kopf mit Logo und Unternavigation, dann der Inhalt."""
        theme = THEMES / league['slug']
        custom = theme / 'masthead.html'
        if custom.is_file():
            masthead = custom.read_text(encoding='utf-8').replace('{prefix}', self.prefix).replace('{league}', self.url(league).rstrip('/'))
        else:
            logo = '<img class="league-logo" src="{}" alt="" width="160" height="160">'.format(self.logo(league['logo'])) if league['logo'] else ''
            facts = ' · '.join(escape(league['facts'][k], False) for k in ('Hauptsitz', 'Stil') if k in league['facts'])
            since = ' · seit {}'.format(escape(league['facts']['Gegründet'])) if 'Gegründet' in league['facts'] else ''
            masthead = '<a class="league-brand" href="{}">{}<span><strong class="league-name">{}</strong><span class="league-facts">{}{}</span></span></a>'.format(
                self.url(league), logo, escape(league['name'], False), facts, since)
        nav = ''.join('<a href="{}"{}>{}</a>'.format(self.url(league, p), ' aria-current="page"' if p == current else '', label) for label, p in SUBNAV)
        html = '<div class="league-masthead">{}</div>\n<nav class="league-nav" aria-label="{}">{}<a class="league-back" href="{}{}/">Alle Ligen</a></nav>\n<div class="league-body">\n{}\n</div>'.format(
            masthead, escape(league['short']), nav, self.prefix, BASE, body)
        # Prüfsumme in der Adresse, damit Browser nach einer Designänderung nicht das alte Stylesheet zeigen
        css = theme / 'style.css'
        head = '<link rel="stylesheet" href="{}theme/style.css?v={}">'.format(self.url(league), hashlib.md5(css.read_bytes()).hexdigest()[:8]) if css.is_file() else ''
        self.save('{}/{}'.format(league['slug'], path), '{} – {}'.format(title, league['short']) if title != league['name'] else title,
                  html, 'league league-' + league['slug'] + (' league-home' if path == '' else ''), head)

    def save(self, path, title, body, classes='', head=''):
        target = self.docs / BASE.strip('/') / path / 'index.html'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.render(title, body, family='other-leagues', classes=classes, head=head), encoding='utf-8')

    def overview(self, league, own):
        intro = THEMES / league['slug'] / 'intro.html'
        body = '<h1 class="league-title">{}</h1>\n'.format(escape(league['name'], False))
        if intro.is_file():
            body += '<div class="league-intro">{}</div>\n'.format(intro.read_text(encoding='utf-8').replace('{prefix}', self.prefix).replace('{league}', self.url(league).rstrip('/')))
        body += '<section class="league-champions"><h2>Champions</h2>{}</section>\n'.format(self.title_cards(league))
        best = sorted(((m, e) for e in own for m in e['matches']), key=lambda x: (-x[0]['rating'], x[1]['date']))[:5]
        body += '<div class="league-columns"><section class="league-shows"><h2>Letzte Shows</h2>{}</section>\n'.format(self.show_list(league, own[-8:]))
        if best:
            body += '<section class="league-best"><h2>Beste Matches</h2><ol>' + ''.join(
                '<li><a href="{}">{}</a><span>{} · <span class="stars">{}</span></span></li>'.format(self.event_url(league, e), escape(m['name'], False), german(e['date']), m['stars']) for m, e in best) + '</ol></section>'
        self.write(league, '', league['name'], body + '</div>', '')

    def title_cards(self, league):
        cards = ''
        for t in league['titles']:
            r = t['reigns'][-1] if t['reigns'] else None
            state = '<span class="league-holder">{}</span><span class="league-since">seit {} · {}</span>'.format(
                self.champion(r), german(r['won']), number(r['defenses'], 'Verteidigung', 'Verteidigungen')) if r else '<span class="league-holder">Vakant</span>'
            cards += '<article class="league-champion">{}<a class="league-title-link" href="{}">{}</a>{}</article>'.format(
                self.belt(t), self.url(league, 'titles/{}/'.format(t['slug'])), escape(t['name'], False), state)
        return '<div class="league-champion-grid">{}</div>'.format(cards) if cards else '<p class="league-empty">Noch kein Titel im Archiv.</p>'

    def belt(self, t):
        return '<img class="league-belt-image" src="{}" alt="" width="1000" height="480">'.format(
            quote(self.logo('Championships/' + t['image']), safe='/')) if t['image'] else ''

    @staticmethod
    def table(headers, rows, css=''):
        """rows: fertige HTML-Zellen"""
        return '<table{}><thead><tr>{}</tr></thead><tbody>{}</tbody></table>'.format(
            ' class="{}"'.format(css) if css else '', ''.join('<th scope="col">{}</th>'.format(h) for h in headers),
            ''.join('<tr>{}</tr>'.format(''.join('<td>{}</td>'.format(c) for c in r)) for r in rows))

    def titles(self, league):
        self.write(league, 'titles', 'Titel', '<h1>Championships</h1>\n' + self.title_cards(league), 'titles/')
        for t in league['titles']:
            self.title(league, t)

    def title(self, league, t):
        """Aufbau wie /championships/<titel>/ der PWA: Champion, Statistiken, History, Title Matches."""
        body = '<div class="league-title-head">{}<h1>{}</h1></div>\n'.format(self.belt(t), escape(t['name'], False))
        if t['reigns']:
            r, last = t['reigns'][-1], t['last_defense']
            body += '<section class="league-current"><p>Current Champion: <strong>{}</strong></p><ul><li>Won: {} ({}), {}</li><li>Defenses: {}</li><li>Last Defense: {}</li></ul></section>\n'.format(
                self.champion(r), german(r['won']), self.event_link(league, r['event']), number(r['days'], 'Tag', 'Tage'), r['defenses'],
                '{} ({})'.format(german(last['date']), self.event_link(league, last)) if last else 'keine')
            body += '<section class="league-title-facts"><h2>Statistiken</h2>' + self.table(('Kategorie', 'Wert'), [
                ('<strong>{}</strong>'.format(k), '{} ({})'.format(' &amp; '.join(map(self.person, names)), v) if names else v) for k, names, v in t['facts']]) + '</section>\n'
            body += '<section class="league-title-history"><h2>History</h2>' + self.table(('Champion', 'Won', 'Lost', 'Days', 'Defenses'), [
                (self.champion(r), german(r['won']), german(r['lost']) if r['lost'] else 'Current', r['days'], r['defenses']) for r in reversed(t['reigns'])]) + '</section>\n'
        else:
            body += '<section class="league-current"><p><strong>Vakant</strong></p></section>\n'
        bouts = [(e, i, m) for e in league['events'] for i, m in enumerate(e['matches'], 1) if m['title'] == t['name']]
        body += '<section class="league-title-matches"><h2>Title Matches</h2>{}</section>\n'.format(self.table(('Date', 'Show', 'Match', 'Rating', 'Rating (★)'), [
            (german(e['date']), self.event_link(league, e), self.linked(m['name'], m['participants']) + (' <span class="league-change">Titelwechsel</span>' if m['title_change'] else ''),
             m['rating'], '<span class="stars">{}</span>'.format(m['stars'])) for e, i, m in reversed(bouts)]) if bouts else '<p class="league-empty">Dieser Titel wurde im Archiv noch nicht ausgekämpft.</p>')
        self.write(league, 'titles/' + t['slug'], t['name'], body, 'titles/')

    def statistics(self, league):
        st = league['stats']
        body = '<h1>Statistiken</h1>\n'
        if not st:
            return self.write(league, 'statistics', 'Statistiken', body + '<p class="league-empty">Noch keine Show im Archiv.</p>', 'statistics/')
        de = lambda x: str(x).replace('.', ',')
        body += '<p>{} bis {}. Gezählt sind nur Shows dieser Liga.</p>\n'.format(german(st['first']), german(st['last']))
        cards = (('Shows', st['shows'], number(st['wrestlers'], 'Wrestler', 'Wrestler')), ('Matches', st['matches'], '{} Minuten im Ring'.format(st['total'])),
                 ('Ø Rating', de(st['rating']), 'über alle Matches'), ('Ø Matchdauer', st['duration'] or '–', 'Minuten'),
                 ('Saubere Siege', '{}%'.format(round(100 * st['clean'] / st['matches'])), '{} DQ/Count Out, {} Unentschieden'.format(st['dq'], st['draws'])))
        body += '<dl class="statistics-grid">' + ''.join('<div class="statistics-card"><dt>{}</dt><dd>{}</dd><span>{}</span></div>'.format(*c) for c in cards) + '</dl>\n'
        found = {(e['slug'], i): (e, m) for e in league['events'] for i, m in enumerate(e['matches'], 1)}

        def matches(refs):
            return self.table(('#', 'Datum', 'Show', 'Match', 'Rating', 'Sterne', 'Dauer'), [
                (n, german(e['date']), self.event_link(league, e), self.linked(m['name'], m['participants']), m['rating'], '<span class="stars">{}</span>'.format(m['stars']), m['time'])
                for n, (e, m) in enumerate((found[tuple(r)] for r in refs), 1)], 'league-numbered')

        def people(rows):
            return self.table(('#', 'Wrestler', 'Matches', 'W', 'L', 'D', 'Win %', 'Ø Rating'), [
                (n, self.person(r['name']), r['matches'], r['wins'], r['losses'], r['draws'], '{}%'.format(r['pct']), de(r['avg'])) for n, r in enumerate(rows, 1)], 'league-numbered league-figures')

        def pairs(headers, rows):
            return self.table(headers, [(escape(k, False), v) for k, v in rows], 'league-pairs')
        parts = [('stat-top', 'Beste Matches', matches(st['top']))]
        if st['matches'] > 5:  # bei wenigen Matches stünde zweimal dieselbe Liste da
            parts += [('stat-long', 'Längste Matches', matches(st['longest'])), ('stat-short', 'Kürzeste Matches', matches(st['shortest']))]
        parts.append(('stat-wins', 'Meiste Siege', people(st['wins'])))
        if st['pct']:
            parts.append(('stat-pct', 'Beste Siegquote', '<p>Ab 3 Matches.</p>' + people(st['pct'])))
        if st['best']:
            parts.append(('stat-best', 'Bester Matchschnitt', '<p>Durchschnittliches Rating der eigenen Matches, ab 3 Matches.</p>' + people(st['best'])))
        body += ''.join('<section class="league-stat {}"><h2>{}</h2>{}</section>\n'.format(*p) for p in parts)
        body += '<div class="league-columns league-even"><section class="league-stat stat-moves"><h2>Häufigste Siegaktionen</h2>{}</section>'.format(pairs(('Aktion', 'Siege'), st['moves']))
        body += '<section class="league-stat stat-venues"><h2>Hallen</h2>{}</section></div>\n'.format(pairs(('Halle', 'Shows'), st['venues']))
        body += '<section class="league-stat stat-years"><h2>Jahre</h2>{}</section>\n'.format(self.table(('Jahr', 'Shows', 'Matches', 'Ø Rating'), [(y['year'], y['shows'], y['matches'], de(y['avg'])) for y in st['years']], 'league-pairs'))
        self.write(league, 'statistics', 'Statistiken', body, 'statistics/')

    def event(self, league, e):
        body = '<h1>{}</h1>\n<div class="event-header"><div class="event-meta"><strong>Datum:</strong> {}<br><strong>Halle:</strong> {}{}</div></div>\n<h2>Matches</h2>\n'.format(
            escape(e['name'], False), german(e['date']), escape(e['venue'], False), '<br><strong>Ort:</strong> ' + escape(e['location'], False) if e['location'] else '')
        for i, m in enumerate(e['matches'], 1):
            badge = '{}<span class="league-belt">{}{}</span>'.format(belts.image(m['title'], e['date'], self.prefix), escape(self.headline(m)[0], False), ' · Titelwechsel' if m.get('title_change') else '') if m['title'] else ''
            extra = '<div class="league-note">Sekundant: {}</div>'.format(', '.join(self.person(s) for s in m['seconds'])) if m['seconds'] else ''
            extra += '<div class="league-note">{}</div>'.format(escape(m['notes'], False)) if m['notes'] else ''
            body += ('<div class="match-card"><span class="match-number">#{}</span><div class="match-details">{}<div class="match-name">{}</div><div class="match-finish">{}</div>{}'
                     '<div class="match-meta"><span class="match-time">{}</span><span class="match-rating"><span class="stars">{}</span></span></div></div></div>\n').format(
                i, badge, self.pairing(m), escape(m['finish'], False), extra, m['time'], m['stars'])
        self.write(league, 'events/' + e['slug'], e['name'], body)

    def build(self):
        pages = 0
        tiles = ''
        for l in self.leagues:
            theme = THEMES / l['slug']
            if theme.is_dir():
                shutil.copytree(theme, self.docs / BASE.strip('/') / l['slug'] / 'theme', dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns('intro.html', 'masthead.html', '*.md'))
            own = [e for e in l['events'] if not e['pwa']]
            matches = sum(len(e['matches']) for e in own)
            self.overview(l, own)
            self.write(l, 'events', 'Shows', '<h1>Alle Shows</h1>\n' + self.show_list(l, own), 'events/')
            self.titles(l)
            self.statistics(l)
            self.write(l, 'roster', 'Roster', '<h1>Roster &amp; Bilanzen</h1>\n<p>Nur Matches auf Shows dieser Liga. Auftritte auf PWA-Shows stehen im PWA-Profil.</p>\n' + self.roster_table(l['roster'], self.holders(l)), 'roster/')
            for e in own:
                self.event(l, e)
            pages += 5 + len(own) + len(l['titles'])
            tiles += '<a class="league-tile" href="{}">{}<span><strong>{}</strong><span>{}</span></span></a>'.format(
                self.url(l), '<img src="{}" alt="" width="110" height="110">'.format(self.logo(l['logo'])) if l['logo'] else '', escape(l['name'], False),
                '{} · {}'.format(number(len(own), 'Show', 'Shows'), number(matches, 'Match', 'Matches')) if own else 'Noch keine Show')
        self.save('', 'Other Leagues', '<h1>Other Leagues</h1>\n<p class="league-lead">Die Ligen neben der PWA, mit eigenen Shows, Titeln und Bilanzen. Ihre Ergebnisse zählen nicht in die PWA-Statistiken.</p>\n<div class="league-tiles">{}</div>'.format(tiles))
        return pages + 1
