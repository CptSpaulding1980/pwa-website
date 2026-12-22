#!/bin/bash
# Schriften für AULL, CWC, EWF und PNCW als kleine lateinische Teilmengen (leagues/<slug>/*.woff2), samt Lizenztext.
# Quelle: github.com/google/fonts, alle SIL Open Font License. SPW hat ein eigenes Skript (spw_fonts.sh).
set -e
cd "$(dirname "$0")/../leagues"
B=https://raw.githubusercontent.com/google/fonts/main/ofl
T=$(mktemp -d); trap 'rm -r "$T"' EXIT
command -v pyftsubset >/dev/null || pyftsubset() { python3 -m fontTools.subset "$@"; }
rm -f {aull,cwc,ewf,pncw}/fonts-LICENSE.txt
font() { # liga, ordner bei google/fonts, datei, zielname
  curl -sfL -o "$T/f.ttf" "$B/$2/$3"
  pyftsubset "$T/f.ttf" --flavor=woff2 --layout-features='kern,liga,tnum,lnum' --output-file="$1/$4.woff2" \
    --unicodes='U+0020-017F,U+2010-2026,U+203A,U+2192,U+2605,U+00BC-00BE'
  { echo "== $4.woff2 ($3) =="; curl -sfL "$B/$2/OFL.txt"; echo; } >> "$1/fonts-LICENSE.txt"
}
font aull leaguegothic 'LeagueGothic%5Bwdth%5D.ttf' gothic
font aull archivonarrow 'ArchivoNarrow%5Bwght%5D.ttf' text
font cwc righteous Righteous-Regular.ttf display
font cwc jost 'Jost%5Bwght%5D.ttf' text
font ewf jost 'Jost%5Bwght%5D.ttf' text
font pncw sancreek Sancreek-Regular.ttf display
font pncw alegreya 'Alegreya%5Bwght%5D.ttf' text
ls -la ./{aull,cwc,ewf,pncw}/*.woff2
