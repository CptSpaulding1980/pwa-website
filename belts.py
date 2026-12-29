"""Small belt pictures next to every title name: event cards, title lists, wrestler profiles, rankings, Other Leagues.

Icons: assets/belts/<icon>.png (60 px high, shown at 22 px). The PWA World title has two generations: the classic
belt until 1992 and the modern one since 1993, so its icon depends on the date of the match or reign."""
import re
from html import escape

PREFIX = '/pwa-website'
WORLD = 'PWA World Heavyweight Championship'
CLASSIC_IMAGE = WORLD + ' (Classic).png'
MODERN_SINCE = '1993'
ICONS = {
    WORLD: 'pwa-world', 'PWA International Championship': 'pwa-international',
    'PWA Junior Heavyweight Championship': 'pwa-junior', 'PWA World Tag Team Championship': 'pwa-tag',
    'PNCW Pacific Heavyweight Championship': 'pncw-pacific', 'PNCW United National Championship': 'pncw-national',
    'PNCW Tag Team Championship': 'pncw-tag', 'CWC Heavyweight Championship': 'cwc-heavy',
    'CWC Light Heavyweight Championship': 'cwc-light', 'CWC Tag Team Championship': 'cwc-tag',
    'AULL World Championship': 'aull-world', 'AULL Light Heavyweight Championship': 'aull-light',
    'AULL Tag Team Championship': 'aull-tag', 'AULL Trios Championship': 'aull-trios',
    'SPW World Heavyweight Championship': 'spw-world', 'SPW Junior Heavyweight Championship': 'spw-junior',
    'SPW Tag Team Championship': 'spw-tag', 'European Heavyweight Championship': 'ewf-european',
    'EWF European Mid-Heavyweight Championship': 'ewf-mid', 'EWF European Tag Team Championship': 'ewf-tag'}
FILES = sorted(set(ICONS.values()) | {'pwa-world-classic'})
ALIASES = {'PWA World Championship': WORLD}
TITLE = re.compile(r'(?<![\w-])(' + '|'.join(sorted(map(re.escape, [*ICONS, *ALIASES]), key=len, reverse=True)) + r')(?!\w)')
DATE = re.compile(r'(\d{4})-\d\d-\d\d|\b\d\d\.\d\d\.(\d{4}|\d\d)\b')
# One table row, one match line or one entry of a "best matches" list: the places where a title is named in a list
BLOCK = re.compile(r'<tr\b.*?</tr>|<div class="match-name">.*?</div>|(?<=<section class="league-best">)<h2>.*?</ol>', re.S)


def icon(title, date=''):
    title = ALIASES.get(title, title)
    if title == WORLD and date and date[:4] < MODERN_SINCE:
        return 'pwa-world-classic'
    return ICONS.get(title)


def image(title, date='', prefix=PREFIX):
    """The name stands next to the picture, so the picture itself stays silent for screen readers."""
    name = icon(title, date)
    return '<img class="belt-mini" src="{}/img/belts/{}.png" alt="" height="22" loading="lazy">'.format(prefix, name) if name else ''


def year(text):
    hit = DATE.search(text)
    if not hit:
        return ''
    if hit[1]:
        return hit[1]
    return hit[2] if len(hit[2]) == 4 else ('19' if int(hit[2]) > 60 else '20') + hit[2]


def decorate(body, prefix=PREFIX):
    """Put the matching belt in front of every title named in a list. Text only, never inside attributes."""
    page = re.search(r'<strong>(?:Date|Datum):</strong>\s*([\d.-]+)', body)
    page = year(page[1]) if page else ''

    def block(m):
        out = []
        for line in re.split(r'(<br\s*/?>|</li>)', m[0]):
            date = year(re.sub(r'<[^>]+>', ' ', line)) or page
            parts = re.split(r'(<[^>]+>)', line)
            for i in range(0, len(parts), 2):
                parts[i] = TITLE.sub(lambda t: image(t[1], date, prefix) + t[0], parts[i])
            out.append(''.join(parts))
        return ''.join(out)
    return BLOCK.sub(block, body) if 'belt-mini' not in body else body


def reign_icons(body, title, prefix=PREFIX):
    """Title history: show which belt each champion wore (only where a title had more than one)."""
    if title != WORLD:
        return body
    return re.sub(r'(<tr><td>)(?!<span>Vacant)(.*?</td><td>)(\d{4}-\d\d-\d\d)(</td><td>(?:Current|\?|\d{4}-\d\d-\d\d)</td>)',
                  lambda m: m[1] + image(title, m[3], prefix) + m[2] + m[3] + m[4], body)


def showcase(title, source, classic='', prefix=PREFIX):
    """Large belt picture(s) at the top of a title page."""
    def figure(src, text, alt):
        return '<figure class="title-belt"><img src="{}" alt="{}">{}</figure>'.format(
            escape(src), escape(alt), '<figcaption>{}</figcaption>'.format(text) if text else '')
    if not classic:
        return '<div class="title-belts">' + figure(source, '', title) + '</div>'
    return '<div class="title-belts title-belts--two">' + figure(source, 'Seit ' + MODERN_SINCE, title) + figure(
        classic, 'Classic · bis {}'.format(int(MODERN_SINCE) - 1), title + ' (Classic)') + '</div>'
