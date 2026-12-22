#!/bin/bash
# Schriften des SPW-Programmhefts als kleine Teilmengen (leagues/spw/*.woff2). Neue Zeichen in KANJI ergänzen, dann neu ausführen.
# Quellen: Noto Serif CJK JP (Paket noto-fonts-cjk), Alfa Slab One. Beide SIL Open Font License.
set -e
cd "$(dirname "$0")/../leagues/spw"
KANJI='会昭和新日本全国大会公式記録対戦表試合第一二三四五六七八九十王者座変遷選手権名鑑勝負前後半戦最終決定開幕特別興行東京横浜大阪札幌福岡仙台広島館体育文化武道府県立民世界重量級挑防衛奪取引分反則時間無制限本若獅子正規軍維革命外人国際激突炎闘魂夏冬春秋祭超満員札止青赤隅表紙目次完年月火水木金土曜夜昼古屋蔵前九州北海沖縄巡業力道勇猛怪鬼神竜虎龍雷鉄拳王覇盟主催番組号発売場内復讐鮮血'
LATIN='U+0020-017F,U+2010-2026,U+203A,U+2192,U+2605,U+00BC-00BE'
JA='U+3000-30FF,U+FF01-FF5E,U+25CB,U+25CF,U+25B3'
sub() { pyftsubset "$1" --font-number=0 --flavor=woff2 --layout-features='kern,liga,palt,vert,vrt2,vkrn' --output-file="$2" "${@:3}"; }
command -v pyftsubset >/dev/null || pyftsubset() { python3 -m fontTools.subset "$@"; }
N=/usr/share/fonts/noto-cjk
sub $N/NotoSerifCJK-Black.ttc mincho-black.woff2 --unicodes="$JA,U+0020-007E,U+0100-017F" --text="$KANJI"
sub $N/NotoSerifCJK-Medium.ttc serif-medium.woff2 --unicodes="$LATIN"
sub $N/NotoSerifCJK-Bold.ttc serif-bold.woff2 --unicodes="$LATIN,$JA" --text="$KANJI"
sub "${ALFA:-$HOME/.local/share/fonts/AlfaSlabOne-Regular.ttf}" slab.woff2 --unicodes="$LATIN"
ls -la *.woff2
