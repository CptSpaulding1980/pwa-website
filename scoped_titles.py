"""Audited 19.10.2019 title deltas, applied to the protected published pages.

Only the affected latest reign and Halloween match are taken into the title
history. All other rows are the original HTML; title summaries are calculated
from that updated, protected table, never from regenerated vault history.
"""
from dataclasses import dataclass
from datetime import date
from html import escape
import re


@dataclass(frozen=True)
class TitleDelta:
    title: str
    match: int
    incumbent: str
    won: str
    previous_defenses: int
    winner: str = ''  # Empty for a defense.
    incumbent_members: tuple = ()  # Team alias resolves to these profiles.


DELTAS = (
    TitleDelta('PWA World Heavyweight Championship', 7, 'Ox Hemlock', '2019-09-21', 0, 'WALTER'),
    TitleDelta('PWA Junior Heavyweight Championship', 2, 'Zack Sabre Jr.', '2019-08-15', 2, 'Pete Dunne'),
    TitleDelta('PWA International Championship', 3, 'Lex Rider', '2019-09-24', 0),
    TitleDelta('PWA World Tag Team Championship', 4, 'Masked Lucha Alliance', '2019-05-10', 1,
               incumbent_members=('Cobra III', 'Macho Especial')),
)


def route(section, name):
    from build import slugify
    return f'{section}/{slugify(name)}/index.html'


def changed_routes():
    return {route('championships', d.title) for d in DELTAS} | {
        route('wrestlers', person) for d in DELTAS
        for person in (d.incumbent_members or (d.incumbent,)) + ((d.winner,) if d.winner else ())
    }


def unique(pattern, source):
    matches = list(re.finditer(pattern, source, re.S))
    if len(matches) != 1:
        raise ValueError(f'Expected exactly one protected fragment: {pattern}')
    return matches[0]


def replace_fragment(source, match, replacement, group=0):
    start, end = match.span(group)
    return source[:start] + replacement + source[end:]


def table_body(source, heading):
    return unique(r'<h2>'+re.escape(heading)+r'</h2>\s*<div class="table-scroll"[^>]*><table[^>]*>(?:(?!</table>).)*?<tbody>(.*?)</tbody>', source)


def audit_current(body, label, won, defenses):
    first = re.match(r'\s*<tr><td>'+re.escape(label)+r'</td><td>'+won+r'</td><td>Current</td><td>\d+</td><td>'+str(defenses)+r'</td></tr>', body)
    if first is None:
        raise ValueError('Protected incumbent reign differs from the audited starting point: ' + label)
    return first


def row(*cells):
    return '<tr>' + ''.join(f'<td>{value}</td>' for value in cells) + '</tr>'


def wrestler_link(name):
    from build import PREFIX, slugify
    return f'<a href="{PREFIX}/wrestlers/{slugify(name)}/">{escape(name)}</a>'


def update_profile(source, belt, delta, day, days, new_champion=False):
    heading = '<h2>Championship History</h2>'
    new_row = row(belt, day, 'Current', 0, 0)
    if new_champion and heading not in source:
        anchor = unique('<h2>Top 5 Matches</h2>', source)
        columns = ''.join(f'<th scope="col">{col}</th>' for col in ('Title', 'Won', 'Lost', 'Days', 'Defenses'))
        section = (heading + '\n<div class="table-scroll" role="region" tabindex="0" '
                   'aria-label="Datentabelle – horizontal scrollbar"><table><thead><tr>'
                   + columns + '</tr></thead><tbody>\n' + new_row + '\n</tbody></table></div>\n')
        return replace_fragment(source, anchor, section + anchor[0])
    history = table_body(source, 'Championship History')
    if new_champion:
        body = '\n' + new_row + history[1]
    else:
        first = audit_current(history[1], belt, delta.won, delta.previous_defenses)
        current = row(belt, delta.won, day if delta.winner else 'Current', days,
                      delta.previous_defenses + (0 if delta.winner else 1))
        body = replace_fragment(history[1], first, '\n' + current)
    return replace_fragment(source, history, body, 1)


def update_title(source, delta, event, match_name, days):
    from build import PREFIX, compute_championship_stats, slugify
    day, show = event['date'], event['title']
    history = table_body(source, 'History')
    incumbent = ('<span>'+escape(delta.incumbent)+'</span>' if delta.incumbent_members
                 else wrestler_link(delta.incumbent))
    old = audit_current(history[1], incumbent, delta.won, delta.previous_defenses)
    who = wrestler_link(delta.winner) if delta.winner else incumbent
    defenses = 0 if delta.winner else delta.previous_defenses + 1
    if delta.winner:
        latest = (row(who, day, 'Current', 0, 0) + '\n'
                  + row(incumbent, delta.won, day, days, delta.previous_defenses))
    else:
        latest = row(who, delta.won, 'Current', days, defenses)
    body = replace_fragment(history[1], old, '\n' + latest)
    source = replace_fragment(source, history, body, 1)

    # Feed the existing summary calculation only data in the updated published table.
    reigns = ['|' + '|'.join(re.findall(r'<td>(.*?)</td>', entry, re.S)) + '|'
              for entry in re.findall(r'<tr>(.*?)</tr>', body, re.S)]
    summary = table_body(source, '📊 Statistiken')
    summary_new = unique(r'<tbody>(.*?)</tbody>', compute_championship_stats(reigns))
    # Existing inert aliases (e.g. Masked Lucha Alliance) are not profile URLs.
    # The legacy summary helper links labels indiscriminately unless they are
    # already anchors, so retain the exact protected span in those cells.
    summary_body = summary_new[1]
    for label in set(re.findall(r'<tr><td>(<span>.*?</span>)</td>', body)):
        summary_body = summary_body.replace(f'<a href="{PREFIX}/wrestlers/{slugify(label)}/">{label}</a>', label)
    source = replace_fragment(source, summary, summary_body, 1)

    block = unique(r'<p>Current Champion: <strong>'+re.escape(incumbent)+r'</strong></p>\n<ul>\n'
                   r'<li>Won: '+delta.won+r' \(([^\n]+) \(\d+ Days\)</li>\n'
                   r'<li>Defenses: '+str(delta.previous_defenses)+r'</li>\n<li>Last Defense: [^\n]+</li>\n</ul>', source)
    acquired_at = show if delta.winner else block[1]
    start = day if delta.winner else delta.won
    # Keep the existing section structure and visual treatment.
    current = (f'<p>Current Champion: <strong>{who}</strong></p>\n<ul>\n'
               f'<li>Won: {start} ({escape(acquired_at)}) ({0 if delta.winner else days} Days)</li>\n'
               f'<li>Defenses: {defenses}</li>\n'
               f'<li>Last Defense: {"None" if delta.winner else day + " (" + escape(show) + ")"}</li>\n</ul>')
    source = replace_fragment(source, block, current)
    matches = table_body(source, 'Title Matches')
    name = match_name(event['name'])
    if f'{PREFIX}/championships/{slugify(delta.title)}/' not in name:
        raise ValueError('Audited title match is missing its title: ' + delta.title)
    event_link = f'<a href="{PREFIX}/events/{event["event"]}/">{escape(show)}</a>'
    added = row(day, event_link, name, f'{event["rating"]:g}', escape(event['stars']))
    return replace_fragment(source, matches, '\n' + added + matches[1], 1)


def title_pages(pages, card, match_name):
    from build import PREFIX, slugify
    changes = {}
    matches = {r['number']: r for r in card}
    for delta in DELTAS:
        event = matches[delta.match]
        if event['date'] != '2019-10-19':
            raise ValueError('Title deltas require the audited Halloween card')
        days = (date.fromisoformat(event['date']) - date.fromisoformat(delta.won)).days
        title = route('championships', delta.title)
        changes[title] = update_title(pages[title], delta, event, match_name, days)
        belt = f'<a href="{PREFIX}/championships/{slugify(delta.title)}/">{escape(delta.title)}</a>'
        for person in delta.incumbent_members or (delta.incumbent,):
            profile = route('wrestlers', person)
            changes[profile] = update_profile(pages[profile], belt, delta, event['date'], days)
        if delta.winner:
            profile = route('wrestlers', delta.winner)
            changes[profile] = update_profile(pages[profile], belt, delta, event['date'], days, new_champion=True)
    return changes
