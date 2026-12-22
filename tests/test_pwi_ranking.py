import unittest

import build
from bs4 import BeautifulSoup

HEAD = '| # | Wrestler | W | L | D | Win% | Ø★ | Pts |\n|:-:|---|:-:|:-:|:-:|--:|--:|--:|\n'
NOTE = ('## 🥇 Singles Top 50\n\n' + HEAD
        + '| 1 | [[Lex Rider]] 🏆 | 38 | 18 | 1 | 67% | 82 | 99 |\n'
        + '| 2 | [[Roadkill]] | 40 | 20 | 4 | 62% | 80 | 88 |\n'
        + '\n## 👥 Tag Team Top 20\n\n| # | Team | W | L | D | Win% | Pts |\n|:-:|---|:-:|:-:|:-:|--:|--:|\n'
        + '| 1 | Ringkampf | 15 | 12 | 6 | 45% | 48 |\n'
        + '\n## 📅 Top 25 pro Jahr (Singles)\n\n### 2019\n\n' + HEAD
        + '| 1 | [[Roadkill]] | 14 | 10 | 1 | 56% | 74 | 41 |\n'
        + '\n### 2018\n\n' + HEAD
        + '| 1 | [[Lex Rider]] 🏆 | 7 | 4 | 0 | 64% | 78 | 48 |\n')


class PwiRankingTests(unittest.TestCase):
    def test_yearly_tables_are_not_merged_into_overall_ranking(self):
        soup = BeautifulSoup(build.html_page('PWI Power Ranking', build.render_pwi(build.parse_pwi_tables(NOTE))), 'html.parser')
        ranks = [[td.text for td in table.select('.pwi-rank')] for table in soup.select('.pwi-table table')]
        self.assertEqual(ranks, [['1', '2'], ['1'], ['1']])
        self.assertEqual([h.text for h in soup.select('main h2')], ['Gesamtranking', 'Top 25 pro Jahr'])
        self.assertEqual([h.text for h in soup.select('main h3')], ['2019', '2018'])
        self.assertNotIn('Ringkampf', soup.select_one('main').text)


if __name__ == '__main__':
    unittest.main()
