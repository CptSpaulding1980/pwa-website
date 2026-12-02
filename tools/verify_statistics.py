"""Independent scoped statistics audit: published Landfall + raw note tails.

Do NOT compare this limited release to contaminated regenerated historical notes.
The previously published numerical population is frozen, and the ten approved
incremental rows are checked independently of the build extractor.
"""

import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from statistics import median
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
VAULT = Path('/Volumes/SSD_4TB/nextcloud/app/data/hendrik/files/Obsidian/PWA')
BASE = '46442dac8461b31378219bd7f0197aeba8e21780'
CARDS = {
    '2019-10-15-pwa-tuesday-night-action-297-you-can-call-mal-al': (
        '2019-10-15 - PWA Tuesday Night Action 297 - You can call mal Al.md',
        [(86,1352,'★★★★'),(58,292,'★½'),(73,1369,'★★★¼')]),
    '2019-10-19-pwa-halloween-nightmare-2019': (
        '2019-10-19 - PWA Halloween Nightmare 2019.md',
        [(74,868,'★★★¼'),(83,1539,'★★★¾'),(90,1795,'★★★★¼'),(83,1602,'★★★¾'),
         (98,1800,'★★★★¾'),(79,1980,'★★★½'),(64,1127,'★★½')]),
}

def main():
    def original(path):
        return subprocess.check_output(['git','show',BASE+':docs/'+path],cwd=ROOT)
    published = json.loads((ROOT/'docs/statistics.json').read_text())
    before = json.loads(original('statistics.json'))
    old = {(r['event'],r['number']):r for r in before['records']}
    new = {(r['event'],r['number']):r for r in published['records']}
    assert len(new)==len(published['records'])==888
    assert {k:new[k] for k in old} == old
    additions = [r for k,r in new.items() if k not in old]
    assert len(additions)==10 and {r['event'] for r in additions}==set(CARDS)
    for slug, (note, expected) in CARDS.items():
        text = (VAULT/'Events'/note).read_text().split('## Matches',1)[1]
        tails = re.findall(r'^\|\s*(\d+)\s*\|.*?\|\s*(\d+):(\d{2})\s*\|\s*(\d+)\s*\|\s*([^|\n]*)\|\s*$',text,re.M)
        source = [(int(n),int(rating),int(minutes)*60+int(seconds),stars.strip()) for n,minutes,seconds,rating,stars in tails]
        assert source==[(i,*values) for i,values in enumerate(expected,1)]
        assert [(r['number'],r['rating'],r['seconds'],r['stars']) for r in additions if r['event']==slug]==source
    assert published['event_aliases']==before['event_aliases']
    assert published['excluded_alias_records']==before['excluded_alias_records']
    rows = [r for r in published['records'] if r['kind']=='match']
    rates = sorted(r['rating'] for r in rows if r['rating'] is not None)
    durations = sorted(r['seconds'] for r in rows if r['seconds'] is not None)
    s = published['summary']
    assert len(rows)==s['matches']==885
    assert len(rates)==s['rated']==876
    assert len(durations)==s['timed']==871
    assert s['events']==240 and s['event_urls']==241 and s['segments']==3
    assert sum(rates)/len(rates)==s['rating_mean']
    assert median(rates)==s['rating_median']
    assert sum(durations)/len(durations)==s['duration_mean']
    assert median(durations)==s['duration_median']
    assert dict(Counter(r['duration_status'] for r in rows))==s['duration_status']
    comparisons = []
    for kind,field,direction in [('top','rating',-1),('worst','rating',1),('longest','seconds',-1),('shortest','seconds',1)]:
        expected=sorted([r for r in rows if r[field] is not None],key=lambda r:(direction*r[field],r['date'],r['event'],r['number']))[:25]
        assert expected==published['rankings'][kind]
        soup=BeautifulSoup((ROOT/'docs/rankings'/f'{kind}-25-matches/index.html').read_text(),'html.parser')
        actual=[(r['data-event'],int(r['data-match'])) for r in soup.select('tbody tr')]
        assert actual==[(r['event'],r['number']) for r in expected]
        assert len(soup.select('thead th'))==7
        assert all(len(tr.select('td'))==7 for tr in soup.select('tbody tr'))
        comparisons.append({'kind':kind,'rows':len(actual)})
    events=json.loads((ROOT/'docs/events.json').read_text())
    baseline_events=json.loads(original('events.json'))
    assert [e for e in events if e['slug'] not in CARDS]==baseline_events
    assert len(events)==241 and [e['slug'] for e in events[:2]]==list(reversed(CARDS))
    result={'base_sha':BASE,'historical_records_identical':len(old),'new_matches_verified':len(additions),
            'summary':s,'rating_sum':sum(rates),'duration_sum_seconds':sum(durations),
            'ranking_checks':comparisons,
            'events_preserved':len(baseline_events),'event_urls':len(events),'errors':[]}
    out=ROOT/'evidence/halloween2019/independent-statistics.json'
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
