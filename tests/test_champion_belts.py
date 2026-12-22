import tempfile
import unittest
from pathlib import Path

import build
from bs4 import BeautifulSoup


class ChampionBeltTests(unittest.TestCase):
    def vault(self, champions, pwi=''):
        root = Path(tempfile.mkdtemp())
        for folder in ('Championships', 'Wrestler', 'Statistiken'):
            (root / folder).mkdir()
        for title, name in champions.items():
            (root / 'Championships' / (title + '.md')).write_text('Current Champion: **[[{}]]**\n'.format(name))
        (root / 'Wrestler' / 'WALTER.md').write_text('')
        (root / 'Statistiken' / 'PWI Power Ranking.md').write_text(pwi)
        return root

    def test_team_resolves_to_title_holders_and_vacant_has_none(self):
        vault = self.vault({'PWA World Heavyweight Championship': 'WALTER',
                            'PWA International Championship': 'Vacant',
                            'PWA World Tag Team Championship': 'Masked Lucha Alliance'},
                           '| World Tag Team Championship | [[Cobra III, Macho Especial]] | +8 |\n')
        self.assertEqual(build.current_champions(vault), {
            'walter': ['PWA World Heavyweight Championship'],
            'cobra-iii': ['PWA World Tag Team Championship'],
            'macho-especial': ['PWA World Tag Team Championship']})

    def test_ranking_shows_belt_instead_of_trophy(self):
        tables = [('Top', [['1', build.convert_wikilinks('[[WALTER]] 🏆')] + ['1'] * 6,
                           ['2', build.convert_wikilinks('[[Roadkill]]')] + ['1'] * 6])]
        soup = BeautifulSoup(build.render_pwi(tables, {'walter': ['PWA World Heavyweight Championship']}), 'html.parser')
        first, second = soup.select('.pwi-name')
        self.assertEqual(first.text, 'WALTER')
        self.assertEqual(first.select_one('.belt')['data-tip'], 'PWA World Heavyweight Champion')
        self.assertIsNone(second.select_one('.belt'))

    def test_every_icon_exists(self):
        for icon in build.BELT_ICONS.values():
            self.assertTrue((build.REPO / 'assets/belts' / (icon + '.png')).exists())


if __name__ == '__main__':
    unittest.main()
