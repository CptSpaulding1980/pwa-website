import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import event_archive as ea


class EventArchiveTests(unittest.TestCase):
    def test_names_and_ratings(self):
        self.assertEqual(ea.series('PWA Tuesday Night Action 296 - Landfall'), 'PWA Tuesday Night Action')
        self.assertEqual(ea.series('PWA Clash of Honor  IV'), 'PWA Clash of Honor')
        self.assertEqual(ea.series('PWA Heat Wave 1995'), 'PWA Heat Wave')
        self.assertEqual(ea.plain('[[PWA World Title]]: [[A|B]] vs. C [^1]'), 'PWA World Title: B vs. C')
        self.assertEqual(ea.fold('Shōwa  Asociación'), 'showa asociacion')
        self.assertEqual((ea.stars(100), ea.stars(83.9), ea.stars(49)), ('★★★★★', '★★★¾', 'DUD'))
        self.assertEqual([ea.era_logo(d) for d in ('1989-10-21', '1990-03-07', '2018-12-24', '2019-01-01')],
                         ['PWA_1982-1989.png', 'PWA_1990-2018.png', 'PWA_1990-2018.png', 'PWA_2019-ff.png'])
        self.assertIsNone(ea.average([None, 0]))
        self.assertEqual(ea.iso('9/7/2018'), '2018-09-07')

    def test_page_lists_every_show_once_newest_first(self):
        page = (ROOT / 'docs/events/index.html').read_text(encoding='utf-8')
        rows = re.findall(r'<a class="event-link" href="/pwa-website/([^"]+)" data-liga="[^"]+" data-date="([^"]+)"', page)
        self.assertEqual([d for _, d in rows], sorted((d for _, d in rows), reverse=True))
        urls = [u for u, _ in rows]
        self.assertEqual(len(urls), len(set(urls)))
        expected = {'events/{}/'.format(e['slug']) for e in json.loads((ROOT / 'docs/events.json').read_text(encoding='utf-8'))}
        self.assertLessEqual(expected, set(urls))
        for url in urls:
            self.assertTrue((ROOT / 'docs' / url / 'index.html').is_file(), url)


if __name__ == '__main__':
    unittest.main()
