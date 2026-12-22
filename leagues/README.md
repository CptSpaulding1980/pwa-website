# Design je Liga

**Verbindlich (vom Nutzer am 22.12.2026 freigegeben):** Jede Liga behält ihren Stil. Neue Seiten und Bausteine werden in
diesem Stil ergänzt, nicht neutral oder in einem anderen Look. Stilwechsel nur auf ausdrücklichen Wunsch.

| Liga | Stil |
|---|---|
| SPW, Yokohama | Showa-Programmheft: vergilbtes Papier, Zinnoberrot, Strahlen, Kanji-Schilder, rote gegen blaue Ecke |
| AULL, Mexiko-Stadt | Lucha-Cartel: orange-gelbes Plakatpapier, schmale Riesenlettern, Farbverlauf Blau nach Rot, spanische Zusätze |
| CWC, Toronto | TV-Sendung 1982: dunkles Studio, geschwungene rot-weiße Streifen, Ergebnistafel mit WIN/LOSS |
| EWF, Hamburg | Catch-Turnierplakat der 70er: Marineblau, rotes Band, Sternenkranz, Flaggen, „Kampf“/„Hauptkampf“ |
| PNCW, San Francisco | Konzertplakat 1968: Logo als Sonne mit Ringen, Golden Gate, Holzlettern, Matches als Tickets |

Jede Liga unter `/other-leagues/<slug>/` hat hier einen eigenen Ordner (`pncw`, `cwc`, `aull`, `spw`, `ewf`).
Änderungen wirken nur auf diese Liga, nie auf die PWA-Seiten oder andere Ligen.

| Datei | Wirkung |
|---|---|
| `style.css` | wird nach `main.css` geladen. Klein: nur die vier `--league-*`-Farben ändern. Groß: alles unter `.league-<slug>` neu gestalten. |
| `intro.html` | optional: Text/HTML oben auf der Übersichtsseite der Liga |
| `masthead.html` | optional: ersetzt den Kopf mit Logo und Name komplett |
| Bilder, Schriften | einfach dazulegen. In `style.css` relativ einbinden: `url("hintergrund.webp")`, in HTML: `{league}/theme/hintergrund.webp` |

Platzhalter in den HTML-Dateien: `{prefix}` = Website-Wurzel, `{league}` = Adresse der Liga.

Auch der PWA-Rahmen lässt sich je Liga umgestalten: `.league-spw .site-header`, `.league-spw .top-nav`,
`.league-spw .site-footer`, `.league-spw .content`, Seitenhintergrund über `body.league-spw`.
Wichtige Bausteine: `.league-masthead`, `.league-nav`, `.league-champions`, `.league-champion`, `.league-shows`,
`.league-best`, `.league-roster`, `.match-side` (`.side-a`/`.side-b`, `.won`/`.lost`/`.drew`), darin `.match-team`, `.match-vs`, `.league-title-head`, `.league-current`, `.league-title-facts`, `.league-title-history`, `.league-title-matches`,
`.league-stat` (`.stat-top`, `.stat-wins` …), `.event-header`, `.match-card`, `.league-belt`.

`body.league-home` gibt es nur auf der Übersichtsseite. Komplette Designs: `spw/` (Showa-Programmheft), `aull/` (Lucha-Cartel), `cwc/` (TV-Sendung 1982), `ewf/` (Catch-Turnierplakat), `pncw/` (Konzertplakat 1968).
Schriften über `tools/spw_fonts.sh` und `tools/league_fonts.sh`.

Neue Liga: In MotW anlegen und einen Eintrag in `scripts/pwa/leagues.json` der Pipeline ergänzen
(ohne Eintrag erscheint sie mit ihrem MotW-Namen und den Standardfarben).

Danach `python3 build.py`, ansehen, committen, pushen. Wichtig: Die Pipeline setzt den lokalen Klon vor jedem
Website-Lauf auf den Stand von GitHub zurück – nicht gepushte Änderungen gehen dabei verloren.
