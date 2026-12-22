#!/usr/bin/env python3
"""CSW/PWA pipeline runner on PC-HS. Called by n8n (SSH, forced command) or by hand.

Trigger rule: a pipeline runs when the save contains a new or changed Card with
Status "Finished". Running cards (mid-show saves) never trigger and are never
exported. Manual commands run regardless.

  check         run CSW/PWA data pipelines if new Finished cards exist; after new PWA data
                the PWA website is built and pushed too (retried on the next check if it failed)
  status        show the Finished-card state of both saves (read-only)
  csw-website   CSW: XML -> Excel -> notes -> website build -> git push
  csw-twitch    CSW: Twitch VODs -> releases -> event pages
  csw-poster    CSW: missing event posters (OpenAI image API)
  csw-images    CSW: Nextcloud Bilder-Eingang -> release assets
  pwa-data      PWA: XML -> Excel -> Obsidian notes
  pwa-site      PWA: website build -> git push
"""
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = str(ROOT / 'venv/bin/python')
NEXTCLOUD = Path('/data/nextcloud')
GAME = Path('/home/hendrik/Games/FPWW-x64/game')
SAVES = {
    'csw': 'MotW_Data/SaveGames/ChokeSlam/Choke_Slam_Wrestling.xml',
    'pwa': 'MotW_Data/SaveGames/MainSave/Professional_Wrestling_Association.xml',
}
REPOS = ROOT / 'repos'
CSW_REPO = REPOS / 'choke-slam-wrestling'
PWA_REPO = REPOS / 'pwa-website'
DATA = ROOT / 'data'
STATE = ROOT / 'state/state.json'
LOGS = ROOT / 'logs'
GITHUB = {'choke-slam-wrestling': 'CptSpaulding1980/choke-slam-wrestling', 'pwa-website': 'CptSpaulding1980/pwa-website'}


def emit(payload, code=0):
    print(json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
    raise SystemExit(code)


def token():
    return json.loads((DATA / 'twitch_config.json').read_text())['github_token']


def env(**extra):
    base = {
        'HOME': str(Path.home()), 'LANG': 'de_DE.UTF-8', 'TZ': 'Europe/Berlin', 'MPLBACKEND': 'Agg',
        'PATH': f'{ROOT}/venv/bin:/usr/local/bin:/usr/bin:/bin', 'PYTHONUNBUFFERED': '1', 'PYTHONDONTWRITEBYTECODE': '1',
        'GITHUB_TOKEN': token(),
        # git push with the pipeline's own GitHub token (approved by Hendrik).
        'GIT_CONFIG_COUNT': '3',
        'GIT_CONFIG_KEY_0': 'credential.helper', 'GIT_CONFIG_VALUE_0': '',
        'GIT_CONFIG_KEY_1': 'credential.https://github.com.helper',
        'GIT_CONFIG_VALUE_1': '!f() { test "$1" = get && printf "username=x-access-token\\npassword=%s\\n" "$GITHUB_TOKEN"; }; f',
        'GIT_CONFIG_KEY_2': 'user.name', 'GIT_CONFIG_VALUE_2': 'hendrik',
        'GIT_AUTHOR_EMAIL': 'hendrik_schuett@icloud.com', 'GIT_COMMITTER_EMAIL': 'hendrik_schuett@icloud.com',
    }
    base.update({k: str(v) for k, v in extra.items()})
    return base


# ---------------------------------------------------------------- saves ----
def save_path(promotion):
    """Newest copy of the save: the game folder first, Nextcloud as fallback."""
    candidates = [p for p in (GAME / SAVES[promotion], NEXTCLOUD / 'Fire Prowrestling World' / SAVES[promotion]) if p.is_file()]
    if not candidates:
        raise FileNotFoundError(f'{promotion}: kein Spielstand gefunden')
    return max(candidates, key=lambda p: p.stat().st_mtime)


def league_files(promotion):
    """PWA: the 2019 league plus every other MotW league of the MainSave (PWA Classic and the 80s leagues,
    whose cards named "Professional Wrestling ..." belong to PWA shows). CSW: its one save."""
    path = save_path(promotion)
    if promotion != 'pwa':
        return path, [path]
    return path, [path] + sorted(p for p in path.parent.glob('*.xml') if p != path)


def finished_cards(promotion):
    """Identity + content digest of every Card with Status Finished."""
    path, files = league_files(promotion)
    cards, running = [], []
    for file in files:
        text = file.read_text(encoding='utf-8', errors='replace')
        text = re.sub(r'&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)', '&amp;', text)
        root = ET.fromstring(text)
        prefix = '' if file == path else f'{file.stem}: '  # PWA 2019 keys stay as before
        for card in root.iter('Card'):
            status = (card.findtext('Status') or '').strip()
            name = prefix + (card.findtext('Name') or '').strip()
            if status == 'Finished':
                cards.append((name, (card.findtext('Date') or '').strip(), hashlib.sha256(ET.tostring(card)).hexdigest()))
            elif status == 'Running':
                running.append(name)
    digest = hashlib.sha256(json.dumps(sorted(cards)).encode()).hexdigest()
    return {'source': str(path), 'finished': len(cards), 'digest': digest, 'running': running,
            'cards': {f'{n}|{d}': h for n, d, h in cards}}


def load_state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save_state(state):
    STATE.parent.mkdir(exist_ok=True)
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False))
    tmp.replace(STATE)


def new_cards(promotion, info, state):
    known = state.get(promotion, {}).get('cards', {})
    return sorted(key.split('|')[0] for key, digest in info['cards'].items() if known.get(key) != digest)


def card_labels(info, state, promotion):
    """What the Telegram message shows: for the other leagues also where the card ends up."""
    known = state.get(promotion, {}).get('cards', {})
    try:
        leagues = json.loads((ROOT / 'scripts/pwa/leagues.json').read_text(encoding='utf-8')) if promotion == 'pwa' else {}
    except (OSError, ValueError):
        leagues = {}
    labels = []
    for key in sorted(k for k, digest in info['cards'].items() if known.get(k) != digest):
        name, _, date = key.rpartition('|')
        stem, _, show = name.partition(': ')
        if stem == 'Professional_Wrestling_Association_Classic':
            name = f'PWA Classic: {show}'
        elif stem in leagues:
            m, d, y = (date.split('/') + ['', '', ''])[:3]
            target = 'PWA-Show' if show.startswith('Professional Wrestling') else 'Other Leagues'
            name = f"{leagues[stem]['short']} → {target}: {show} ({d.zfill(2)}.{m.zfill(2)}.{y})"
        labels.append(name)
    return labels


# ----------------------------------------------------------------- jobs ----
def run(job, steps, timeout=6 * 3600):
    """Run shell steps in order under a per-job lock; full log on disk, tail in the result."""
    LOGS.mkdir(exist_ok=True)
    lock = open(ROOT / f'state/{job}.lock', 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return 0, {'job': job, 'status': 'busy'}
    log = LOGS / f'{time.strftime("%Y%m%d-%H%M%S")}-{job}.log'
    started, code, stage = time.time(), 0, ''
    with open(log, 'w') as out:
        for stage, argv, cwd, extra, fatal in steps:
            out.write(f'\n[stage] {stage}\n'); out.flush()
            try:
                rc = subprocess.run(argv, cwd=cwd, env=env(**extra), stdout=out, stderr=subprocess.STDOUT,
                                    timeout=max(60, timeout - (time.time() - started))).returncode
            except subprocess.TimeoutExpired:
                rc = 124
            if rc and fatal:
                code = rc
                break
            if rc:
                out.write(f'[stage] {stage}: übersprungen (Exit {rc})\n')
    for old in sorted(LOGS.glob(f'*-{job}.log'))[:-40]:
        old.unlink()
    tail = [l for l in log.read_text(errors='replace').splitlines() if l.strip()][-20:]
    return code, {'job': job, 'status': 'completed' if code == 0 else 'failed', 'exit_code': code,
                  'stage': stage, 'seconds': int(time.time() - started), 'log': str(log), 'tail': tail}


def ensure_repo(name):
    """One step: clone once, afterwards always reset to origin/main (never keeps local drift)."""
    url = f'https://github.com/{GITHUB[name]}.git'
    return ['/bin/bash', '-c', f'set -e; mkdir -p "{REPOS}"; cd "{REPOS}"; test -d "{name}/.git" || git clone -q "{url}" "{name}"; '
            f'cd "{name}"; git fetch -q origin; git reset -q --hard origin/main; git clean -qfd -e node_modules']


def csw_website():
    xml = save_path('csw')
    nc = NEXTCLOUD / 'Fire Prowrestling World'
    repo = str(CSW_REPO)
    manager_env = {'CHOKE_SLAM_XML': xml, 'CHOKE_SLAM_EDITS': nc / 'MotW_Data/SaveGames/ChokeSlam/Edits.csv',
                   'CHOKE_SLAM_NEXTCLOUD_EXPORT': nc / 'Choke_Slam_export.xlsx', 'CHOKE_SLAM_REPO': repo,
                   'CHOKE_SLAM_SKIP_PUSH': '1'}
    media = ROOT / 'state/event-media.json'
    sync = ['python3', 'scripts/csw_site_sync.py']
    publish = ('git add src docs data scripts package.json package-lock.json .eleventy.js .last_run 2>/dev/null; '
               'if [ -n "$(git status --porcelain -- src docs data scripts package.json package-lock.json .eleventy.js .last_run)" ]; then '
               'git commit -q -m "Auto-Update: Wrestling Ergebnisse $(date "+%Y-%m-%d %H:%M")" && '
               'for i in 1 2 3 4; do git push -q origin main && echo "Website aktualisiert und gepusht." && exit 0; sleep $((i*5)); git pull -q --rebase origin main; done; exit 1; '
               'else echo "Keine Änderungen an der Website."; fi')
    return run('csw-website', [
        ('Repository', ensure_repo('choke-slam-wrestling'), str(ROOT), {}, True),
        ('Pakete', ['/bin/bash', '-c', 'cmp -s package-lock.json node_modules/.lock-ok 2>/dev/null || (npm ci --no-audit --no-fund --loglevel=error && cp package-lock.json node_modules/.lock-ok)'], repo, {}, True),
        ('Medien sichern', sync + ['capture-media', '--repo', repo, '--snapshot', str(media)], repo, {}, True),
        ('Manager (XML → Excel → Notes)', ['python3', 'scripts/result_pipeline/choke_slam_manager.py'], repo, manager_env, True),
        ('Poster', [PY, str(ROOT / 'scripts/csw/generate_posters.py')], repo, {'REPO_PATH': repo}, False),
        ('Medien zurück', sync + ['restore-media', '--repo', repo, '--snapshot', str(media)], repo, {}, True),
        ('Sync', sync + ['sync', '--repo', repo, '--credentials', str(DATA / 'google-key.json')], repo, {}, True),
        ('Profile', ['python3', 'scripts/csw_wrestler_profiles.py', '--repo', repo, '--limit', '40', '--workers', '2'], repo, {}, False),
        ('Videolängen', ['python3', 'scripts/csw_video_durations.py', '--repo', repo], repo, {}, False),
        ('Sass', ['npm', 'run', '-s', 'build:sass'], repo, {}, True),
        ('Eleventy', ['npx', '@11ty/eleventy', '--quiet'], repo, {}, True),
        ('Validierung', sync + ['validate-built', '--repo', repo], repo, {}, True),
        ('Übertragung', ['/bin/bash', '-c', publish], repo, {}, True),
    ])


def pwa_data():
    # Since 21.12.2026 all data comes from MotW (PWA 2019 + PWA Classic + PWA shows in the 80s leagues); records.dat is no longer read.
    xml = save_path('pwa')
    extra = {'PWA_XML': xml, 'PWA_MOTW_DIR': xml.parent}
    return run('pwa-data', [('PWA-Pipeline', [PY, 'pwa_pipeline_full.py'], str(ROOT / 'scripts/pwa'), extra, True)])


def pwa_site():
    repo = str(PWA_REPO)
    publish = ('git add -A docs; if git diff --cached --quiet; then echo "Keine Änderungen an der PWA-Website."; else '
               'git commit -q -m "Auto-Update: PWA Website $(date "+%F %H:%M")" && git push -q origin main && echo "PWA-Website gepusht."; fi')
    return run('pwa-site', [
        ('Repository', ensure_repo('pwa-website'), str(ROOT), {}, True),
        ('Build', [PY, 'build.py'], repo, {'PWA_NEXTCLOUD_FILES': NEXTCLOUD}, True),
        ('Übertragung', ['/bin/bash', '-c', publish], repo, {}, True),
    ], timeout=3600)


def csw_twitch():
    cache = ROOT / 'cache/twitch-multipart'
    # Provision explicitly; the Twitch preflight rejects missing or redirected caches.
    return run('csw-twitch', [
        ('Repository', ensure_repo('choke-slam-wrestling'), str(ROOT), {}, True),
        ('Twitch', [PY, str(ROOT / 'scripts/csw/twitch_vod_pipeline.py'), '--cron'], str(CSW_REPO),
         {'MULTIPART_CACHE': cache, 'CHOKE_SLAM_REPO_PATH': CSW_REPO}, True),
    ], timeout=10 * 3600)


def csw_poster():
    return run('csw-poster', [
        ('Repository', ensure_repo('choke-slam-wrestling'), str(ROOT), {}, True),
        ('Poster', [PY, str(ROOT / 'scripts/csw/generate_posters.py')], str(CSW_REPO), {'REPO_PATH': CSW_REPO}, True),
    ], timeout=2 * 3600)


def csw_images():
    return run('csw-images', [
        ('Repository', ensure_repo('choke-slam-wrestling'), str(ROOT), {}, True),
        ('Bilder-Eingang', [PY, 'scripts/csw_image_inbox.py'], str(CSW_REPO),
         {'CSW_NEXTCLOUD_FILES': NEXTCLOUD, 'CSW_TWITCH_CONFIG': DATA / 'twitch_config.json'}, True),
    ], timeout=1800)


JOBS = {'csw-website': csw_website, 'pwa-data': pwa_data, 'pwa-site': pwa_site,
        'csw-twitch': csw_twitch, 'csw-poster': csw_poster, 'csw-images': csw_images}
DATA_JOB = {'csw': 'csw-website', 'pwa': 'pwa-data'}


def site_repo_in_use():
    """Hand-made work in the website repo that ensure_repo would throw away (built docs and own auto commits do not count)."""
    if not (PWA_REPO / '.git').is_dir():
        return False
    git = lambda *a: subprocess.run(['git', *a], cwd=PWA_REPO, capture_output=True, text=True, check=True).stdout.splitlines()
    return bool(git('status', '--porcelain', '--', '.', ':!docs')
                or [l for l in git('log', '--format=%s', 'origin/main..HEAD') if not l.startswith('Auto-Update:')])


def publish_pwa_site(result):
    """Website step after PWA data. Stays pending in the state until it succeeded. Returns False on failure."""
    if site_repo_in_use():
        result['website'] = {'status': 'postponed', 'reason': 'ungesicherte Änderungen in repos/pwa-website'}
        return True
    code, site = pwa_site()
    result['website'] = {k: site[k] for k in ('status', 'exit_code', 'stage', 'log') if k in site}
    if code:
        result.update(status='failed', exit_code=code, stage=f"Website: {site['stage']}", log=site['log'], tail=site['tail'])
        return False
    if site['status'] == 'completed':
        state = load_state()
        state['pwa'].pop('site_pending', None)
        save_state(state)
    return True


def check(only=None):
    """Run each data pipeline whose save holds new/changed Finished cards."""
    state, results, failed = load_state(), [], False
    for promotion in ([only] if only else ['csw', 'pwa']):
        info = finished_cards(promotion)
        fresh = new_cards(promotion, info, state)
        if not fresh:
            result = {'job': DATA_JOB[promotion], 'status': 'no_change', 'finished': info['finished'], 'running': info['running']}
            if promotion == 'pwa' and state.get('pwa', {}).get('site_pending'):
                failed |= not publish_pwa_site(result)
            results.append(result)
            continue
        labels = card_labels(info, state, promotion)
        code, result = JOBS[DATA_JOB[promotion]]()
        result.update(trigger='new_finished_cards', cards=labels[:10], running=info['running'])
        if code == 0 and result['status'] == 'completed':
            state = load_state()
            state[promotion] = {k: info[k] for k in ('digest', 'finished', 'cards', 'source')}
            state[promotion]['processed_at'] = time.strftime('%Y-%m-%dT%H:%M:%S')
            if promotion == 'pwa':
                state[promotion]['site_pending'] = True
            save_state(state)
            if promotion == 'pwa':
                failed |= not publish_pwa_site(result)
        failed |= code != 0
        results.append(result)
    emit({'job': 'check', 'status': 'failed' if failed else 'completed', 'results': results}, 1 if failed else 0)


def main():
    raw = (os.environ.get('SSH_ORIGINAL_COMMAND') or ' '.join(sys.argv[1:])).strip()
    if raw.startswith('cd / ;'):  # the n8n SSH node prefixes every command
        raw = raw[len('cd / ;'):].strip()
    args = raw.split()
    command = args[0] if args else ''
    if command == 'status':
        state = load_state()
        out = {}
        for promotion in ('csw', 'pwa'):
            info = finished_cards(promotion)
            out[promotion] = {'source': info['source'], 'finished': info['finished'], 'running': info['running'],
                              'new_finished': new_cards(promotion, info, state),
                              'processed_at': state.get(promotion, {}).get('processed_at')}
        emit({'job': 'status', 'status': 'completed', **out})
    if command == 'check' and len(args) <= 2 and (len(args) == 1 or args[1] in DATA_JOB):
        check(args[1] if len(args) == 2 else None)
    if command == 'baseline' and len(args) == 2 and args[1] in DATA_JOB and not os.environ.get('SSH_ORIGINAL_COMMAND'):
        state = load_state()
        info = finished_cards(args[1])
        state[args[1]] = {k: info[k] for k in ('digest', 'finished', 'cards', 'source')}
        state[args[1]]['processed_at'] = time.strftime('%Y-%m-%dT%H:%M:%S') + ' (Baseline)'
        save_state(state)
        emit({'job': 'baseline', 'status': 'completed', 'promotion': args[1], 'finished': info['finished']})
    if command in JOBS and len(args) == 1:
        code, result = JOBS[command]()
        if code == 0 and command in DATA_JOB.values():
            promotion = next(k for k, v in DATA_JOB.items() if v == command)
            info, state = finished_cards(promotion), load_state()
            state[promotion] = {k: info[k] for k in ('digest', 'finished', 'cards', 'source')}
            state[promotion]['processed_at'] = time.strftime('%Y-%m-%dT%H:%M:%S') + ' (manuell)'
            save_state(state)
        emit(result, 0 if code == 0 else 1)
    emit({'status': 'error', 'error': 'command_not_allowed', 'allowed': ['check', 'status', *JOBS]}, 64)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ET.ParseError, ValueError, KeyError) as error:
        emit({'job': 'runner', 'status': 'failed', 'error': f'{type(error).__name__}: {error}'}, 2)
