"""„(vacant)“ gehört zum Titel, nicht zum letzten Wrestler, und der Titel steht je Match-Karte nur einmal."""
import re
import unittest
from pathlib import Path

from leagues import Site

ROOT = Path(__file__).resolve().parents[1]


class VacantTitles(unittest.TestCase):
    def test_headline_names_title_once(self):
        cases = {
            ('X Championship', 'X Championship (vacant): A vs. B'): ('X Championship (vacant)', '', 'A vs. B'),
            ('X Championship', 'Cage Match - X Championship: A vs. B'): ('X Championship', 'Cage Match', 'A vs. B'),
            ('X Championship', 'X Championship Tournament Final: A vs. B'): ('X Championship', 'Tournament Final', 'A vs. B'),
            ('X Championship', 'A vs. B'): ('X Championship', '', 'A vs. B'),
            ('', 'X Championship (vacant): A vs. B'): ('', 'X Championship (vacant)', 'A vs. B'),
        }
        for (title, name), expected in cases.items():
            self.assertEqual(Site.headline({'title': title, 'name': name}), expected)

    def test_published_cards(self):
        for page in (ROOT / 'docs/other-leagues').glob('*/events/*/index.html'):
            for card in page.read_text(encoding='utf-8').split('<div class="match-card">')[1:]:
                belt = re.search(r'class="league-belt">([^<]*)', card)
                title = belt[1].split(' · ')[0].replace(' (vacant)', '') if belt else None
                name = card.split('<div class="match-name">')[1].split('</div>')[0]
                self.assertFalse(title and title in name, page)
                self.assertNotRegex(name.split('match-side', 1)[-1], r'(?i)\(va[ck]ant\)', page)


if __name__ == '__main__':
    unittest.main()
