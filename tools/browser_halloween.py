"""Exercise the two added event routes and champion links from Home."""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright
from browser_audit import Handler

ROOT = Path(__file__).resolve().parents[1]
EVENTS = [('2019-10-19-pwa-halloween-nightmare-2019', 'PWA Halloween Nightmare 2019', 7),
          ('2019-10-15-pwa-tuesday-night-action-297-you-can-call-mal-al',
           'PWA Tuesday Night Action #297 - You can call mal Al', 3)]
CHAMPS = ['Lex Rider', 'Pete Dunne', 'WALTER', 'Masked Lucha Alliance']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    parser.add_argument('--base-url')
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = args.base_url or f'http://127.0.0.1:{server.server_port}/pwa-website/'
    out = ROOT/'evidence/halloween2019'/args.label
    out.mkdir(parents=True,exist_ok=True)
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width, mobile in ((375,True), (1440,False)):
            page = browser.new_page(viewport={'width':width,'height':900}, is_mobile=mobile, has_touch=mobile,
                                    device_scale_factor=1, reduced_motion='reduce')
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('response', lambda r: errors.append(f'{r.status}: {r.url}') if r.status >= 400 else None)
            def check(label):
                assert not errors, errors
                assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
                assert page.locator('header.site-header').count() == 1
                assert page.locator('h1').count() == 1
                page.locator('.skip-link').focus()
                page.keyboard.press('Enter')
                assert page.evaluate('document.activeElement.id') == 'main-content'
                page.screenshot(path=str(out/f'{label}-{width}.png'))
                results.append(dict(width=width, mobile=mobile, browser=browser.version, url=page.url, errors=[]))
            assert page.goto(base, wait_until='networkidle').status == 200
            assert page.locator('.archive-status strong').inner_text() == '19.10.19'
            assert page.locator('.champion-name').all_text_contents() == CHAMPS
            assert page.locator('.home-promo video').count() == 1
            check('home')
            for i, (slug,title,count) in enumerate(EVENTS):
                # Click the actual Home entry; do not jump directly to the result.
                link = page.locator('.latest-panel .event-link').nth(i)
                assert link.get_attribute('href').endswith('/events/'+slug+'/')
                link.click()
                page.wait_for_load_state('networkidle')
                assert page.url == base+'events/'+slug+'/'
                assert page.locator('h1').text_content() == title
                assert page.locator('.match-number').all_text_contents() == [f'#{i}' for i in range(1,count+1)]
                assert 'PWA Capcom Arena' in page.locator('.event-meta').text_content()
                check(f'card-{count}')
                assert page.goto(base, wait_until='networkidle').status == 200
            for belt, champion in [('junior-heavyweight','Pete Dunne'),('world-heavyweight','WALTER')]:
                page.locator(f'.champions-panel a.title-link[href$="/pwa-{belt}-championship/"]').click()
                page.wait_for_load_state('networkidle')
                assert page.get_by_text('Current Champion: '+champion, exact=True).count() == 1
                check(belt)
                page.goto(base, wait_until='networkidle')
            page.close()
        browser.close()
    server.shutdown()
    (out/'browser.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
    print(json.dumps({'checks':len(results), 'evidence':str(out), 'errors':[]}))


if __name__ == '__main__':
    main()
