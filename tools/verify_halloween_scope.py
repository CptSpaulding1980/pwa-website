"""Byte and DOM scope gate against an independent Git archive of Landfall."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
PREFIX = '/pwa-website/'
EVENTS = {'events/2019-10-15-pwa-tuesday-night-action-297-you-can-call-mal-al/index.html',
          'events/2019-10-19-pwa-halloween-nightmare-2019/index.html'}
BELTS = {'championships/pwa-'+name+'-championship/index.html'
         for name in ('world-heavyweight','junior-heavyweight','international','world-tag-team')}
PROFILES = {'wrestlers/'+person+'/index.html' for person in
            ('walter','pete-dunne','ox-hemlock','zack-sabre-jr','lex-rider','cobra-iii','macho-especial')}
STATS = {'rankings/'+kind+'-25-matches/index.html' for kind in ('top','worst','longest','shortest')}
CHANGED = BELTS | PROFILES | STATS | {'index.html','events/index.html','events.json','statistics.json'}


def files(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def dom(root, relative):
    return BeautifulSoup((root/relative).read_text(), 'html.parser')


def broken(soup, path, tree):
    result = set()
    document = PREFIX+path
    for tag in soup.select('a[href], img[src], source[src], video[src], iframe[src], link[href], script[src]'):
        value = tag.get('href', tag.get('src', ''))
        if not value:
            continue
        url = urlsplit(urljoin(document, value))
        if url.netloc or url.scheme:
            continue
        target = unquote(url.path)
        if not target.startswith(PREFIX):
            result.add((tag.name, target))
            continue
        relative = target[len(PREFIX):]
        if relative not in tree and relative.rstrip('/')+'/index.html' not in tree and not (not relative and 'index.html' in tree):
            result.add((tag.name, target))
        if url.fragment and value.startswith('#') and not soup.find(id=unquote(url.fragment)):
            result.add((tag.name, value))
    return result


def region(soup, heading):
    h = soup.find('h2', string=heading)
    return h.find_next_sibling() if h else None


def trim_table(soup, heading, count, remove_section=False):
    table = region(soup, heading)
    if remove_section:
        if table:
            soup.find('h2', string=heading).decompose()
            table.decompose()
    else:
        for row in table.select('tbody tr')[:count]:
            row.decompose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path, help='Untouched docs directory extracted with git archive 46442dac... docs')
    args = parser.parse_args()
    old_root, new_root = args.before, ROOT/'docs'
    old, new = files(old_root), files(new_root)
    assert set(old) <= set(new), set(old)-set(new)
    assert set(new)-set(old) == EVENTS
    changed = {k for k in old if old[k]!=new[k]}
    assert changed == CHANGED, (changed-CHANGED, CHANGED-changed)
    existing_media = sorted(k for k in old if k.startswith(('img/','video/','styles/')))
    html_changed = {p for p in changed if p.endswith('.html')}
    for path in sorted(html_changed | EVENTS):
        current = dom(new_root,path)
        previous = dom(old_root,path) if path in old else None
        remaining = broken(current,path,new) - (broken(previous,path,old) if previous else set())
        assert not remaining, (path, remaining)
        if not previous:
            continue
        for selector in ('header.site-header','.nav-links','footer','script','link[rel=stylesheet]'):
            assert current.select(selector)==previous.select(selector), (path, selector)
        if path in BELTS:
            for doc, history_n, matches_n in ((previous,1,0),(current,2 if 'heavyweight' in path else 1,1)):
                trim_table(doc,'📊 Statistiken',0,remove_section=True)
                trim_table(doc,'History',history_n)
                trim_table(doc,'Title Matches',matches_n)
                for block in (x for x in doc.main.find_all('p') if x.text.startswith('Current Champion:')):
                    block.find_next_sibling('ul').decompose()
                    block.decompose()
            assert re.sub(r'>\s+<','><',str(previous.main)) == re.sub(r'>\s+<','><',str(current.main)), path
        elif path in PROFILES:
            for doc in (previous,current):
                trim_table(doc,'Championship History',0 if doc is previous and 'walter' in path else 1,
                           remove_section='pete-dunne' in path)
            assert re.sub(r'>\s+<','><',str(previous.main))==re.sub(r'>\s+<','><',str(current.main)), path
        elif path=='events/index.html':
            assert current.select('.event-list .event-link')[2:]==previous.select('.event-list .event-link'), path
        elif path=='index.html':
            for selector in ('.home-promo','.ranking-panel','.archive-feature'):
                assert current.select(selector)==previous.select(selector), selector
    result = {'existing_files':len(old),'unchanged_files':len(old)-len(changed),
              'unchanged_html':sum(k.endswith('.html') and k not in changed for k in old),
              'unchanged_media_css_files':len(existing_media),
              'css_sha256':old['styles/main.css'],'video_sha256':{k:old[k] for k in existing_media if k.startswith('video/')},
              'changed':sorted(changed),'added':sorted(EVENTS),'new_broken_links':[], 'historical_urls_lost':[]}
    out = ROOT/'evidence/halloween2019'
    out.mkdir(parents=True,exist_ok=True)
    (out/'byte-diff.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
