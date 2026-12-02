"""Release acceptance checks derived from cards 132 and 133."""
import unittest
from bs4 import BeautifulSoup
import build
import scoped_refresh


class HalloweenReleaseTests(unittest.TestCase):
    def test_scoped_statistics_add_both_cards(self):
        rows = [r for r in scoped_refresh.statistics()['records'] if r['date'] > '2019-10-08']
        self.assertEqual([(r['date'], r['number'], r['seconds'], r['rating']) for r in rows], [
            ('2019-10-15', 1, 1352, 86), ('2019-10-15', 2, 292, 58), ('2019-10-15', 3, 1369, 73),
            ('2019-10-19', 1, 868, 74), ('2019-10-19', 2, 1539, 83), ('2019-10-19', 3, 1795, 90),
            ('2019-10-19', 4, 1602, 83), ('2019-10-19', 5, 1800, 98), ('2019-10-19', 6, 1980, 79),
            ('2019-10-19', 7, 1127, 64),
        ])

    def test_title_and_profile_pages_update_only_audited_reigns(self):
        expected = {
            'pwa-world-heavyweight-championship': ('WALTER', '2019-10-19', '0', '0'),
            'pwa-junior-heavyweight-championship': ('Pete Dunne', '2019-10-19', '0', '0'),
            'pwa-international-championship': ('Lex Rider', '2019-09-24', '25', '1'),
            'pwa-world-tag-team-championship': ('Masked Lucha Alliance', '2019-05-10', '162', '2'),
        }
        for slug, (name, won, days, defenses) in expected.items():
            with self.subTest(slug=slug):
                soup = BeautifulSoup((build.DOCS/'championships'/slug/'index.html').read_text(), 'html.parser')
                self.assertEqual(list(soup.find('h2', string='History').find_next('tbody').tr.stripped_strings), [name, won, 'Current', days, defenses])
                self.assertEqual(soup.find('h2', string='Title Matches').find_next('tbody').tr.td.text, '2019-10-19')
        for slug, title, won, lost, days, defenses in [
            ('walter', 'PWA World Heavyweight Championship', '2019-10-19', 'Current', '0', '0'),
            ('ox-hemlock', 'PWA World Heavyweight Championship', '2019-09-21', '2019-10-19', '28', '0'),
            ('pete-dunne', 'PWA Junior Heavyweight Championship', '2019-10-19', 'Current', '0', '0'),
            ('zack-sabre-jr', 'PWA Junior Heavyweight Championship', '2019-08-15', '2019-10-19', '65', '2'),
            ('lex-rider', 'PWA International Championship', '2019-09-24', 'Current', '25', '1'),
            ('cobra-iii', 'PWA World Tag Team Championship', '2019-05-10', 'Current', '162', '2'),
            ('macho-especial', 'PWA World Tag Team Championship', '2019-05-10', 'Current', '162', '2'),
        ]:
            with self.subTest(slug=slug):
                soup = BeautifulSoup((build.DOCS/'wrestlers'/slug/'index.html').read_text(), 'html.parser')
                heading = soup.find('h2', string='Championship History')
                self.assertIsNotNone(heading)
                self.assertEqual(list(heading.find_next('tbody').tr.stripped_strings), [title, won, lost, days, defenses])

    def test_home_and_new_event_pages(self):
        home = BeautifulSoup((build.DOCS/'index.html').read_text(), 'html.parser')
        self.assertEqual(home.select_one('.archive-status strong').text, '19.10.19')
        self.assertEqual([x.get_text(strip=True) for x in home.select('.champion-name')], ['Lex Rider', 'Pete Dunne', 'WALTER', 'Masked Lucha Alliance'])
        for slug, count in [('2019-10-19-pwa-halloween-nightmare-2019', 7), ('2019-10-15-pwa-tuesday-night-action-297-you-can-call-mal-al', 3)]:
            with self.subTest(slug=slug):
                path = build.DOCS/'events'/slug/'index.html'
                self.assertTrue(path.is_file())
                soup = BeautifulSoup(path.read_text(), 'html.parser')
                self.assertEqual([x.text for x in soup.select('.match-number')], [f'#{i}' for i in range(1, count+1)])
                self.assertIn('PWA Capcom Arena', soup.select_one('.event-meta').text)
                if count == 3:
                    self.assertIn('Felix Santana III No showed.', soup.main.text)
                    self.assertIn('Tetsuya Naito', soup.select('.match-name')[-1].text)
                    self.assertFalse(soup.select('a[href$="/tetsuya-naito/"]'))
