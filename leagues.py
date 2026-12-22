"""Bereich „Other Leagues“: /other-leagues/ und je Liga eine eigene kleine Website darunter.

Daten: Obsidian/PWA/Other Leagues/other-leagues.json (schreibt die Pipeline, scripts/pwa/other_leagues.py).
Aussehen: leagues/<slug>/ – siehe leagues/README.md. Jede Liga lädt ihr eigenes style.css nach main.css.
"""
from html import escape
from pathlib import Path
import json
import re
import shutil

BASE = '/other-leagues'
THEMES = Path(__file__).resolve().parent / 'leagues'
SUBNAV = [('Übersicht', ''), ('Shows', 'events/'), ('Titel', 'titles/'), ('Roster', 'roster/')]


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

    def roster_table(self, rows):
        if not rows:
            return '<p class="league-empty">Noch keine Matches.</p>'
        return '<table class="league-roster"><thead><tr>' + ''.join('<th scope="col">{}</th>'.format(h) for h in ('Wrestler', 'Matches', 'W', 'L', 'D', 'Ø Rating')) + '</tr></thead><tbody>' + ''.join(
            '<tr><td>{}</td><td>{matches}</td><td>{wins}</td><td>{losses}</td><td>{draws}</td><td>{avg}</td></tr>'.format(self.person(r['name']), **r) for r in rows) + '</tbody></table>'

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
        head = '<link rel="stylesheet" href="{}theme/style.css">'.format(self.url(league)) if (theme / 'style.css').is_file() else ''
        self.save('{}/{}'.format(league['slug'], path), '{} – {}'.format(title, league['short']) if title != league['name'] else title,
                  html, 'league league-' + league['slug'], head)

    def save(self, path, title, body, classes='', head=''):
        target = self.docs / BASE.strip('/') / path / 'index.html'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.render(title, body, family='other-leagues', classes=classes, head=head), encoding='utf-8')

    def overview(self, league, own):
        intro = THEMES / league['slug'] / 'intro.html'
        body = '<h1 class="league-title">{}</h1>\n'.format(escape(league['name'], False))
        if intro.is_file():
            body += '<div class="league-intro">{}</div>\n'.format(intro.read_text(encoding='utf-8').replace('{prefix}', self.prefix).replace('{league}', self.url(league).rstrip('/')))
        cards = ''
        for t in league['titles']:
            r = t['reigns'][-1] if t['reigns'] else None
            state = '<span class="league-holder">{}</span><span class="league-since">seit {} · {}</span>'.format(
                self.champion(r), german(r['won']), number(r['defenses'], 'Verteidigung', 'Verteidigungen')) if r else '<span class="league-holder">Vakant</span>'
            cards += '<article class="league-champion"><a class="league-title-link" href="{}#{}">{}</a>{}</article>'.format(
                self.url(league, 'titles/'), t['slug'], escape(t['name'], False), state)
        body += '<section class="league-champions"><h2>Champions</h2>{}</section>\n'.format(
            '<div class="league-champion-grid">{}</div>'.format(cards) if cards else '<p class="league-empty">Noch kein Titelmatch im Archiv.</p>')
        best = sorted(((m, e) for e in own for m in e['matches']), key=lambda x: (-x[0]['rating'], x[1]['date']))[:5]
        body += '<div class="league-columns"><section class="league-shows"><h2>Letzte Shows</h2>{}</section>\n'.format(self.show_list(league, own[-8:]))
        if best:
            body += '<section class="league-best"><h2>Beste Matches</h2><ol>' + ''.join(
                '<li><a href="{}">{}</a><span>{} · <span class="stars">{}</span></span></li>'.format(self.event_url(league, e), escape(m['name'], False), german(e['date']), m['stars']) for m, e in best) + '</ol></section>'
        self.write(league, '', league['name'], body + '</div>', '')

    def titles(self, league):
        body = '<h1>Titelgeschichte</h1>\n'
        for t in league['titles']:
            body += '<section class="league-title-history" id="{}"><h2>{}</h2>'.format(t['slug'], escape(t['name'], False))
            if t['reigns']:
                body += '<table><thead><tr>' + ''.join('<th scope="col">{}</th>'.format(h) for h in ('#', 'Champion', 'Gewonnen', 'Show', 'Gegen', 'Verloren', 'Tage', 'Verteidigungen')) + '</tr></thead><tbody>'
                for i, r in reversed(list(enumerate(t['reigns'], 1))):
                    body += '<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>'.format(
                        i, self.champion(r), german(r['won']), self.event_link(league, r['event']), escape(r['defeated'], False),
                        german(r['lost']) if r['lost'] else 'Amtierend', r['days'], r['defenses'])
                body += '</tbody></table>'
            else:
                body += '<p>Vakant.</p>'
            body += '</section>\n'
        self.write(league, 'titles', 'Titel', body if league['titles'] else body + '<p class="league-empty">Noch kein Titelmatch im Archiv.</p>', 'titles/')

    def event(self, league, e):
        body = '<h1>{}</h1>\n<div class="event-header"><div class="event-meta"><strong>Datum:</strong> {}<br><strong>Halle:</strong> {}{}</div></div>\n<h2>Matches</h2>\n'.format(
            escape(e['name'], False), german(e['date']), escape(e['venue'], False), '<br><strong>Ort:</strong> ' + escape(e['location'], False) if e['location'] else '')
        for i, m in enumerate(e['matches'], 1):
            badge = '<span class="league-belt">{}{}</span>'.format(escape(m['title'], False), ' · Titelwechsel' if m.get('title_change') else '') if m['title'] else ''
            extra = '<div class="league-note">Sekundant: {}</div>'.format(', '.join(self.person(s) for s in m['seconds'])) if m['seconds'] else ''
            extra += '<div class="league-note">{}</div>'.format(escape(m['notes'], False)) if m['notes'] else ''
            body += ('<div class="match-card"><span class="match-number">#{}</span><div class="match-details">{}<div class="match-name">{}</div><div class="match-finish">{}</div>{}'
                     '<div class="match-meta"><span class="match-time">{}</span><span class="match-rating"><span class="stars">{}</span></span></div></div></div>\n').format(
                i, badge, self.linked(m['name'], m['participants']), escape(m['finish'], False), extra, m['time'], m['stars'])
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
            self.write(l, 'roster', 'Roster', '<h1>Roster &amp; Bilanzen</h1>\n<p>Nur Matches auf Shows dieser Liga. Auftritte auf PWA-Shows stehen im PWA-Profil.</p>\n' + self.roster_table(l['roster']), 'roster/')
            for e in own:
                self.event(l, e)
            pages += 4 + len(own)
            tiles += '<a class="league-tile" href="{}">{}<span><strong>{}</strong><span>{}</span></span></a>'.format(
                self.url(l), '<img src="{}" alt="" width="110" height="110">'.format(self.logo(l['logo'])) if l['logo'] else '', escape(l['name'], False),
                '{} · {}'.format(number(len(own), 'Show', 'Shows'), number(matches, 'Match', 'Matches')) if own else 'Noch keine Show')
        self.save('', 'Other Leagues', '<h1>Other Leagues</h1>\n<p class="league-lead">Die Ligen neben der PWA, mit eigenen Shows, Titeln und Bilanzen. Ihre Ergebnisse zählen nicht in die PWA-Statistiken.</p>\n<div class="league-tiles">{}</div>'.format(tiles))
        return pages + 1
