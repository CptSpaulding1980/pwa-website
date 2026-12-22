#!/usr/bin/env python3
"""Other Leagues: MotW-Ligen außerhalb der PWA (PNCW, CWC, AULL, SPW, EWF …) -> Obsidian/PWA/Other Leagues (22.12.2026)

Schreibt je Liga <Kürzel>.md (Übersicht), <Kürzel> Titles.md + Titles/*.md (je Titel, aufgebaut wie die PWA-Titel),
<Kürzel> Statistics.md, <Kürzel> Roster.md und Events/*.md, dazu
other-leagues.json (Quelle der Website) und einen Abschnitt „## Other Leagues“ in vorhandene Wrestler-Profile.

  * Getrennt von der PWA: nichts davon geht in PWA_Sync, PWI 500, PWA-Bilanzen oder PWA-Titel.
  * Cards „Professional Wrestling …“ sind PWA-Shows und stehen schon unter Events/. Hier zählen sie nur für die
    Titelgeschichte der Liga (z. B. CWC-Titel auf einer PWA-Show), nicht für Shows und Bilanzen.
  * Muss nach Part 2 laufen: Part 2 schreibt die Wrestler-Profile komplett neu.
  * Löscht nichts. Notizen ohne zugehörige Card werden nur gemeldet.
Zeilen „BERICHT: …“ übernimmt pwa_pipeline_full.py in den Report (und damit in die Telegram-Meldung).
Test: PWA_VAULT=<Kopie> PWA_MOTW_DIR=<Ordner> python other_leagues.py
"""
import json
import os
import re
import shutil
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pwa_manager_part1 as part1  # noqa: E402

BASE = Path("/data/nextcloud")
VAULT = Path(os.environ.get("PWA_VAULT") or BASE / "Obsidian/PWA")
MOTW_DIR = Path(os.environ.get("PWA_MOTW_DIR") or BASE / "Fire Prowrestling World/MotW_Data/SaveGames/MainSave")
GAME_LOGOS = MOTW_DIR.parents[2] / "Logo"
CONFIG = json.loads((HERE / "leagues.json").read_text(encoding="utf-8"))
PWA_LEAGUES = {"Professional_Wrestling_Association", "Professional_Wrestling_Association_Classic"}
PWA_SHOW = "Professional Wrestling"
DQ = ("dq", "disqualification", "count out", "ring out")
HEADING = "## Other Leagues"
OUT = VAULT / "Other Leagues"


# ---------------------------------------------------------------- Hilfen ----
def ascii_slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def filename(text):
    """Dateiname, der auch als Obsidian-Link funktioniert."""
    return re.sub(r"\s+", " ", re.sub(r'[:*?"<>|\\/#^\[\]]', "-", text)).strip()


def write(path, text):
    """Nur bei Änderung schreiben (sonst lädt Nextcloud alles neu hoch)."""
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def cell(text):
    return str(text).replace("|", "\\|")


def count(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s" if word == "Show" else f"{n} {word}es"


def german(iso):
    return ".".join(reversed(iso.split("-")))


# ----------------------------------------------------------------- Lesen ----
def read_match(m):
    def slots(tag):
        node = m.find(tag)
        return [int(i.text) for i in node] if node is not None else []
    people, seconds = {}, []
    for w in m.iter("WrestlerInfo"):
        name = (w.findtext("Name") or "").strip()
        if not name or name.lower() == "none":
            continue
        if (w.findtext("Second") or "").strip() == "true":
            seconds.append(name)
        else:
            people[int(w.findtext("Slot"))] = name
    finish = (m.findtext("FinishString") or "").strip().rstrip(".")
    winners = [people[s] for s in slots("Winners") if s in people]
    losers = [people[s] for s in slots("Losers") if s in people]
    if any(x in finish.lower() for x in ("to a draw", "time limit", "no contest")):
        winners, losers = [], []
    rating, minutes, secs = (int(m.findtext(t) or 0) for t in ("Rating", "TimeMin", "TimeSec"))
    title = (m.findtext("TitleName") or "").strip()
    title = "" if title.lower() == "none" else re.sub(r"\bChampions?$", "Championship", title)
    notes = (m.findtext("Notes") or "").strip()
    return {
        "name": part1.vacant_to_title((m.findtext("Name") or "").strip(), title), "title": title, "finish": finish,
        "time": f"{minutes}:{secs:02d}" if minutes or secs else part1.extract_time_from_finish(finish).replace("0:00", ""),
        "rating": rating, "stars": part1.get_star_rating(rating),
        "winners": winners, "losers": losers, "participants": list(people.values()), "seconds": seconds,
        "side_a": [n for s, n in sorted(people.items()) if s < 4], "side_b": [n for s, n in sorted(people.items()) if s >= 4],
        "winner_name": (m.findtext("WinnerString") or "").strip(), "loser_name": (m.findtext("LoserString") or "").strip(),
        "notes": "" if notes.lower() == "none" else re.sub(r"\s+", " ", notes),
    }


def read_league(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    root = ET.fromstring(re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", text))
    name = (root.findtext("Name") or path.stem.replace("_", " ")).strip()
    cfg = CONFIG.get(path.stem) or {"short": filename(name), "slug": ascii_slug(name) or ascii_slug(path.stem), "name": name, "logo": ""}
    league = {**cfg, "facts": facts(cfg)}
    events, used = [], set()
    for card in root.iter("Card"):
        if (card.findtext("Status") or "").strip() != "Finished":
            continue  # laufende Shows bleiben draußen
        month, day, year = (int(x) for x in re.findall(r"\d+", card.findtext("Date") or "")[:3])
        iso = date(year, month, day).isoformat()
        show = (card.findtext("Name") or "").replace("#", "").strip()
        venue, _, location = (card.findtext("Location") or "").strip().partition(" - ")
        slug = base = f"{iso}-{ascii_slug(show)}".strip("-")
        note = base_note = f"{iso} - {filename(show)}"
        n = 2
        while slug in used:
            slug, note, n = f"{base}-{n}", f"{base_note} ({n})", n + 1
        used.add(slug)
        events.append({"id": int(card.findtext("ID") or 0), "date": iso, "name": show, "slug": slug, "note": note,
                       "venue": venue, "location": location, "pwa": show.startswith(PWA_SHOW),
                       "matches": [read_match(m) for m in card.iter("Match") if (m.findtext("Status") or "").strip() == "Finished"]})
    events.sort(key=lambda e: (e["date"], e["id"]))
    try:
        league["today"] = date(*(int(root.findtext(t)) for t in ("Year", "Month", "Day"))).isoformat()
    except (TypeError, ValueError):
        league["today"] = events[-1]["date"] if events else ""
    league["titles"] = title_histories(events, league["today"], cfg.get("titles", []))
    league["stats"] = statistics([e for e in events if not e["pwa"]])
    league["events"] = events
    league["roster"] = records([e for e in events if not e["pwa"]])
    return league


def facts(cfg):
    """Steckbrief-Tabelle aus Promotions/<Liga>.md (von Hand gepflegt, wird nur gelesen)."""
    note = VAULT / "Promotions" / (cfg.get("promotion_note", cfg["name"]) + ".md")
    if not note.is_file():
        return {}
    rows = re.findall(r"^\|\s*\*\*(.+?)\*\*\s*\|\s*(.+?)\s*\|\s*$", note.read_text(encoding="utf-8"), re.M)
    return {k: v for k, v in rows if k in ("Hauptsitz", "Gegründet", "Stil")}


# ------------------------------------------------------- Titel und Bilanz ----
def new_title(name):
    image = name + ".png"
    return {"name": name, "slug": ascii_slug(name), "reigns": [], "matches": 0, "last_defense": None,
            "image": image if (VAULT / "z_Images/Championships" / image).is_file() else ""}


def title_histories(events, today, names):
    """Titelgeschichte wie in MotW (Champion auf Seite B, sauberer Sieg von Seite A = Wechsel), zusätzlich nach Namen
    geprüft: steht der Champion doch auf Seite A, zählt der Mensch, nicht die Seite."""
    titles = {n: new_title(n) for n in names}  # Reihenfolge aus leagues.json, auch noch nie ausgekämpfte Titel
    for e in events:
        for m in e["matches"]:
            if not m["title"]:
                continue
            t = titles.setdefault(m["title"], new_title(m["title"]))
            t["matches"] += 1
            m["title_change"] = False
            reigns, champ = t["reigns"], set(t["reigns"][-1]["members"]) if t["reigns"] else set()
            won, vacant = set(m["winners"]), "(vacant)" in m["name"].lower() or "(vakant)" in m["name"].lower()
            clean = bool(won) and not any(re.search(rf"\b{x}\b", m["finish"].lower()) for x in DQ)
            if not champ or vacant:
                change = clean
            elif won & champ:
                change = False
            elif set(m["losers"]) & champ:
                change = clean
            else:  # Champion nicht im Match gefunden: Seitenregel von MotW
                change = clean and bool(won & set(m["side_a"]))
            if change:
                if reigns:
                    reigns[-1]["lost"] = e["date"]
                members = m["winners"]
                reigns.append({"champion": m["winner_name"] or " & ".join(members), "members": members, "won": e["date"], "lost": "",
                               "event": {k: e[k] for k in ("name", "date", "slug", "note", "pwa")}, "defeated": m["loser_name"], "defenses": 0})
                m["title_change"] = True
                t["last_defense"] = None
            elif reigns:
                reigns[-1]["defenses"] += 1
                t["last_defense"] = {k: e[k] for k in ("name", "date", "slug", "note", "pwa")}
    for t in titles.values():
        for r in t["reigns"]:
            r["days"] = (date.fromisoformat(r["lost"] or max(today, r["won"])) - date.fromisoformat(r["won"])).days
        t["facts"] = title_facts(t)
    return list(titles.values())


def title_facts(t):
    """Kennzahlen wie auf den PWA-Titelseiten: [Kategorie, Name(n), Zusatz]."""
    reigns = t["reigns"]
    if not reigns:
        return []
    done = [r for r in reigns if r["lost"]]
    counts = {}
    for r in reigns:
        counts.setdefault(tuple(sorted(r["members"])), []).append(r)
    most, longest = max(counts.values(), key=len), max(reigns, key=lambda r: r["days"])
    rows = [["Insgesamt Regentschaften", [], str(len(reigns))], ["Verschiedene Champions", [], str(len(counts))],
            ["Erster Champion", reigns[0]["members"], german(reigns[0]["won"])]]
    if done:
        shortest = min(done, key=lambda r: r["days"])
        rows.append(["⌀ Regentschaftsdauer", [], f"{sum(r['days'] for r in done) // len(done)} Tage"])
        rows.append(["Längste Regentschaft", longest["members"], f"{longest['days']} Tage"])
        rows.append(["Kürzeste Regentschaft", shortest["members"], f"{shortest['days']} Tage"])
    if len(most) > 1:
        rows.append(["Meiste Regentschaften", most[0]["members"], f"{len(most)}x"])
    top = max(reigns, key=lambda r: r["defenses"])
    if top["defenses"]:
        rows.append(["Meiste Verteidigungen", top["members"], str(top["defenses"])])
    defenses = sum(r["defenses"] for r in reigns)
    rows.append(["Titelmatches gesamt", [], str(t["matches"])])
    rows.append(["Erfolgreiche Verteidigungen", [], f"{defenses} ({round(100 * defenses / t['matches'])}%)"])
    rows.append(["Aktuelle Regentschaft", reigns[-1]["members"], "seit " + german(reigns[-1]["won"])])
    return rows


def seconds(m):
    parts = m["time"].split(":")
    return int(parts[0]) * 60 + int(parts[1]) if len(parts) == 2 else 0


def clock(s):
    return f"{int(s) // 60}:{int(s) % 60:02d}"


def statistics(events):
    """Kennzahlen einer Liga (nur eigene Shows). Matches als Verweis [Event-Slug, Matchnummer]."""
    rows = [(e, i, m) for e in events for i, m in enumerate(e["matches"], 1)]
    if not rows:
        return {}
    ref = lambda items: [[e["slug"], i] for e, i, _ in items]
    timed = [r for r in rows if seconds(r[2])]
    order = lambda r: (r[0]["date"], r[1])
    dq = lambda m: bool(m["winners"]) and any(re.search(rf"\b{x}\b", m["finish"].lower()) for x in DQ)
    moves, years, venues = {}, {}, {}
    for e, _, m in rows:
        hit = re.search(r" with an? (.+)$", m["finish"])
        if hit and not dq(m):
            move = hit[1].split(" → ")[0]
            moves[move] = moves.get(move, 0) + 1
    for e in events:
        y = years.setdefault(e["date"][:4], {"year": e["date"][:4], "shows": 0, "matches": 0, "ratings": []})
        y["shows"] += 1
        y["matches"] += len(e["matches"])
        y["ratings"] += [m["rating"] for m in e["matches"]]
        if e["venue"]:
            venues[e["venue"]] = venues.get(e["venue"], 0) + 1
    for y in years.values():
        ratings = y.pop("ratings")
        y["avg"] = round(sum(ratings) / len(ratings), 1) if ratings else 0
    ranked = lambda d: sorted(d.items(), key=lambda x: (-x[1], x[0]))[:10]
    people = records(events)
    for r in people:
        r["pct"] = round(100 * r["wins"] / r["matches"])
    regular = [r for r in people if r["matches"] >= 3]
    draws = sum(not m["winners"] for _, _, m in rows)
    dqs = sum(dq(m) for _, _, m in rows)
    ratings = [m["rating"] for _, _, m in rows]
    return {
        "shows": len(events), "matches": len(rows), "wrestlers": len(people), "first": events[0]["date"], "last": events[-1]["date"],
        "rating": round(sum(ratings) / len(ratings), 1),
        "duration": clock(sum(seconds(m) for _, _, m in timed) / len(timed)) if timed else "", "total": sum(seconds(m) for _, _, m in timed) // 60,
        "clean": len(rows) - draws - dqs, "dq": dqs, "draws": draws,
        "top": ref(sorted(rows, key=lambda r: (-r[2]["rating"],) + order(r))[:10]),
        "longest": ref(sorted(timed, key=lambda r: (-seconds(r[2]),) + order(r))[:5]),
        "shortest": ref(sorted(timed, key=lambda r: (seconds(r[2]),) + order(r))[:5]),
        "wins": sorted((r for r in people if r["wins"]), key=lambda r: (-r["wins"], -r["pct"], r["name"]))[:10],
        "pct": sorted((r for r in regular if r["wins"]), key=lambda r: (-r["pct"], -r["wins"], r["name"]))[:10],
        "best": sorted(regular, key=lambda r: (-r["avg"], -r["matches"], r["name"]))[:10],
        "moves": ranked(moves), "venues": ranked(venues), "years": sorted(years.values(), key=lambda y: y["year"]),
    }


def records(events):
    out = {}
    for e in events:
        for m in e["matches"]:
            for name in m["participants"]:
                r = out.setdefault(name, {"name": name, "matches": 0, "wins": 0, "losses": 0, "draws": 0, "ratings": []})
                r["matches"] += 1
                r["wins" if name in m["winners"] else "losses" if name in m["losers"] else "draws"] += 1
                r["ratings"].append(m["rating"])
    for r in out.values():
        ratings = r.pop("ratings")
        r["avg"] = round(sum(ratings) / len(ratings), 1)
    return sorted(out.values(), key=lambda r: (-r["matches"], -r["wins"], r["name"]))


# -------------------------------------------------------------- Obsidian ----
class Linker:
    """Verlinkt nur Namen, zu denen es ein PWA-Profil gibt – sonst entstünden Hunderte leere Notizen."""
    def __init__(self):
        self.profiles = {p.stem for p in (VAULT / "Wrestler").glob("*.md")}

    def name(self, name):
        return f"[[{name}]]" if filename(name) == name and name in self.profiles else name

    def text(self, text, names):
        known = sorted({n for n in names if n in self.profiles and filename(n) == n}, key=len, reverse=True)
        if not known:
            return text
        return re.sub(r"(?<!\w)(" + "|".join(map(re.escape, known)) + r")(?!\w)", r"[[\1]]", text)


def event_link(league, event, label=None):
    path = f"Events/{event['date']} - {filename(event['name'])}" if event["pwa"] else f"Other Leagues/{league['short']}/Events/{event['note']}"
    return f"[[{path}\\|{cell(label or event['name'])}]]"


def champion(link, reign):
    members = " & ".join(link.name(n) for n in reign["members"])
    return members if reign["champion"] == " & ".join(reign["members"]) else f"{cell(reign['champion'])} ({members})"


def front(**meta):
    return "---\ndg-publish: true\n" + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in meta.items()) + "---\n"


def heading(league, text):
    logo = f'<img src="/z_Images/{league["logo"]}" width="60" style="vertical-align:bottom"> ' if league["logo"] else ""
    return f"# {logo}{text}\n\n"


def match_label(m):
    return f"{m['title']}: {m['name']}" if m["title"] and m["title"].lower() not in m["name"].lower() else m["name"]


def event_note(league, e, link):
    s = front(title=e["name"], date=e["date"], league=league["short"], venue=e["venue"], location=e["location"], type="other-league-event")
    s += heading(league, e["name"])
    s += f"**Liga:** [[Other Leagues/{league['short']}/{league['short']}|{league['name']}]]  \n**Datum:** {german(e['date'])}  \n**Halle:** {e['venue']}"
    s += f"  \n**Ort:** {e['location']}\n" if e["location"] else "\n"
    s += "\n## Matches\n| # | Match | Finish | Time | Rating | Rating (★) |\n|---|---|---|---|---|---|\n"
    notes = []
    for i, m in enumerate(e["matches"], 1):
        label = cell(link.text(match_label(m), m["participants"]))
        if m["seconds"]:
            label += " · Sekundant: " + ", ".join(m["seconds"])
        if m.get("title_change"):
            label += " 🏆 **Titelwechsel**"
        if m["notes"]:
            notes.append(m["notes"])
            label += f" [^{len(notes)}]"
        s += f"| {i} | {label} | {cell(m['finish'])} | {m['time']} | {m['rating']} | {m['stars']} |\n"
    if notes:
        s += "\n## Anmerkungen\n\n" + "".join(f"[^{i}]: {n}\n" for i, n in enumerate(notes, 1))
    return s


def title_link(league, t):
    return f"[[Other Leagues/{league['short']}/Titles/{filename(t['name'])}\\|{t['name']}]]"


def table(headers, rows):
    return "| " + " | ".join(headers) + " |\n|" + "---|" * len(headers) + "\n" + "".join("| " + " | ".join(str(c) for c in r) + " |\n" for r in rows)


def match_cell(m, link):
    return cell(link.text(match_label(m), m["participants"]))


def title_note(league, t, link):
    """Aufbau wie Championships/<PWA-Titel>.md, zusätzlich mit Statistik."""
    image = f"/z_Images/Championships/{t['image']}" if t["image"] else ""
    s = front(title=t["name"], league=league["short"], type="other-league-championship", image=image)
    s += "# " + (f'<img src="{image}" width="175" style="vertical-align:bottom"> ' if image else "") + t["name"] + "\n\n"
    if t["reigns"]:
        r, last = t["reigns"][-1], t["last_defense"]
        s += f"Current Champion: **{champion(link, r)}**\n- Won: {r['won']} ({r['event']['name']}) ({r['days']} Days)\n- Defenses: {r['defenses']}\n"
        s += f"- Last Defense: {last['date'] + ' (' + last['name'] + ')' if last else 'None'}\n\n## Statistiken\n"
        s += table(("Kategorie", "Wert"), [(f"**{k}**", (" & ".join(link.name(n) for n in names) + f" ({v})") if names else v) for k, names, v in t["facts"]]) + "\n"
    else:
        s += "Vacant\n\n"
    s += "## History\n" + table(("Champion", "Won", "Lost", "Days", "Defenses"),
                                [(champion(link, r), r["won"], r["lost"] or "Current", r["days"], r["defenses"]) for r in reversed(t["reigns"])])
    s += "\n## Title Matches\n" + table(("Date", "Show", "Match", "Rating", "Rating (★)"),
                                        [(e["date"], event_link(league, e), match_cell(m, link), m["rating"], m["stars"])
                                         for e in reversed(league["events"]) for m in reversed(e["matches"]) if m["title"] == t["name"]])
    return s


def statistics_note(league, link):
    st, short = league["stats"], league["short"]
    s = front(title=f"{short} Statistics", league=short, type="other-league-statistics") + heading(league, f"{short} – Statistiken")
    if not st:
        return s + "Noch keine Show.\n"
    found = {(e["slug"], i): (e, m) for e in league["events"] for i, m in enumerate(e["matches"], 1)}
    matches = lambda refs: table(("#", "Datum", "Show", "Match", "Rating", "Rating (★)", "Dauer"), [
        (n, e["date"], event_link(league, e), match_cell(m, link), m["rating"], m["stars"], m["time"]) for n, (e, m) in enumerate((found[tuple(r)] for r in refs), 1)])
    people = lambda rows: table(("#", "Wrestler", "Matches", "W", "L", "D", "Win %", "Ø Rating"), [
        (n, link.name(r["name"]), r["matches"], r["wins"], r["losses"], r["draws"], f"{r['pct']}%", r["avg"]) for n, r in enumerate(rows, 1)])
    s += "Nur Shows dieser Liga, ohne Titelmatches auf PWA-Shows.\n\n"
    s += table(("Kennzahl", "Wert"), [("Zeitraum", f"{st['first']} bis {st['last']}"), ("Shows", st["shows"]), ("Matches", st["matches"]), ("Wrestler", st["wrestlers"]),
                                      ("Ø Rating", st["rating"]), ("Ø Matchdauer", st["duration"]), ("Saubere Siege", st["clean"]), ("DQ/Count Out", st["dq"]), ("Unentschieden", st["draws"])])
    s += "\n## Beste Matches\n" + matches(st["top"]) + "\n## Längste Matches\n" + matches(st["longest"]) + "\n## Kürzeste Matches\n" + matches(st["shortest"])
    s += "\n## Meiste Siege\n" + people(st["wins"])
    if st["pct"]:
        s += "\n## Beste Siegquote (ab 3 Matches)\n" + people(st["pct"])
    if st["best"]:
        s += "\n## Bester Matchschnitt (ab 3 Matches)\n" + people(st["best"])
    s += "\n## Häufigste Siegaktionen\n" + table(("Aktion", "Siege"), [(cell(k), v) for k, v in st["moves"]])
    s += "\n## Jahre\n" + table(("Jahr", "Shows", "Matches", "Ø Rating"), [(y["year"], y["shows"], y["matches"], y["avg"]) for y in st["years"]])
    s += "\n## Hallen\n" + table(("Halle", "Shows"), [(cell(k), v) for k, v in st["venues"]])
    return s


def league_notes(league, link):
    short, own = league["short"], [e for e in league["events"] if not e["pwa"]]
    folder = OUT / short
    s = front(title=league["name"], league=short, type="other-league") + heading(league, league["name"])
    s += "".join(f"**{k}:** {v}  \n" for k, v in league["facts"].items())
    s += f"\n**{len(own)}** Shows · **{sum(len(e['matches']) for e in own)}** Matches · [[Other Leagues/{short}/{short} Titles|Titel]] · [[Other Leagues/{short}/{short} Statistics|Statistiken]] · [[Other Leagues/{short}/{short} Roster|Roster]]\n"
    s += "\n## Champions\n"
    if league["titles"]:
        s += "| Titel | Champion | Seit | Verteidigungen |\n|---|---|---|---|\n"
        for t in league["titles"]:
            r = t["reigns"][-1] if t["reigns"] else None
            s += f"| {title_link(league, t)} | {champion(link, r)} | {r['won']} | {r['defenses']} |\n" if r else f"| {title_link(league, t)} | *vakant* | | |\n"
    else:
        s += "Noch kein Titelmatch.\n"
    s += "\n## Shows\n"
    if own:
        s += "| Datum | Show | Halle | Matches |\n|---|---|---|---|\n"
        s += "".join(f"| {e['date']} | {event_link(league, e)} | {cell(e['venue'])} | {len(e['matches'])} |\n" for e in reversed(own))
    else:
        s += "Noch keine Show.\n"
    out = {folder / f"{short}.md": s}

    s = front(title=f"{short} Titles", league=short, type="other-league-titles") + heading(league, f"{short} – Titelgeschichte")
    for t in league["titles"]:
        out[folder / "Titles" / f"{filename(t['name'])}.md"] = title_note(league, t, link)
        s += f"## {title_link(league, t).replace(chr(92), '')}\n"
        if t["reigns"]:
            s += "| # | Champion | Gewonnen | Show | Gegen | Verloren | Tage | Verteidigungen |\n|---|---|---|---|---|---|---|---|\n"
            for i, r in reversed(list(enumerate(t["reigns"], 1))):
                s += f"| {i} | {champion(link, r)} | {r['won']} | {event_link(league, r['event'])} | {cell(r['defeated'])} | {r['lost'] or 'Current'} | {r['days']} | {r['defenses']} |\n"
        else:
            s += "Vakant.\n"
        s += "\n"
    out[folder / f"{short} Titles.md"] = s if league["titles"] else s + "Noch kein Titelmatch.\n"

    s = front(title=f"{short} Roster", league=short, type="other-league-roster") + heading(league, f"{short} – Roster & Bilanzen")
    s += "Nur Matches auf Shows dieser Liga; Auftritte auf PWA-Shows stehen im PWA-Profil.\n\n"
    s += "| Wrestler | Matches | W | L | D | Ø Rating |\n|---|---|---|---|---|---|\n"
    s += "".join(f"| {link.name(r['name'])} | {r['matches']} | {r['wins']} | {r['losses']} | {r['draws']} | {r['avg']} |\n" for r in league["roster"])
    out[folder / f"{short} Roster.md"] = s
    out[folder / f"{short} Statistics.md"] = statistics_note(league, link)
    for e in own:
        out[folder / "Events" / f"{e['note']}.md"] = event_note(league, e, link)
    return out


def profile_sections(leagues, link):
    """Name -> Abschnitt „## Other Leagues“ für vorhandene Profile."""
    bilanz, titles, matches = {}, {}, {}
    for l in leagues:
        page = f"[[Other Leagues/{l['short']}/{l['short']}\\|{l['short']}]]"
        for r in l["roster"]:
            bilanz.setdefault(r["name"], []).append(f"| {page} | {r['matches']} | {r['wins']} | {r['losses']} | {r['draws']} | {r['avg']} |\n")
        for t in l["titles"]:
            for r in t["reigns"]:
                for n in r["members"]:
                    titles.setdefault(n, []).append((r["won"], f"| {title_link(l, t)} | {page} | {r['won']} | {r['lost'] or 'Current'} | {r['days']} | {r['defenses']} |\n"))
        for e in l["events"]:
            for m in e["matches"] if not e["pwa"] else []:
                for n in set(m["participants"]):
                    icon = "✅" if n in m["winners"] else "❌" if n in m["losers"] else "⚪️"
                    others = [p for p in m["participants"] if p != n]
                    matches.setdefault(n, []).append((e["date"], f"| {e['date']} | {event_link(l, e, l['short'] + ': ' + e['name'])} | {icon} {cell(link.text(match_label(m), others))} | {m['rating']} | {m['stars']} |\n"))
    out = {}
    for n in set(bilanz) | set(titles):
        s = HEADING + "\n"
        if n in bilanz:
            s += "| Liga | Matches | W | L | D | Ø Rating |\n|---|---|---|---|---|---|\n" + "".join(bilanz[n]) + "\n"
        if n in titles:
            s += "### Titel in anderen Ligen\n| Titel | Liga | Gewonnen | Verloren | Tage | Verteidigungen |\n|---|---|---|---|---|---|\n"
            s += "".join(row for _, row in sorted(titles[n], reverse=True)) + "\n"
        if n in matches:
            rows = sorted(matches[n], key=lambda x: x[0], reverse=True)
            s += f"### Letzte Matches in anderen Ligen\n| Datum | Show | Match | Rating | Star |\n|---|---|---|---|---|\n" + "".join(row for _, row in rows[:10]) + "\n"
        out[n] = s
    return out


def update_profiles(sections):
    changed = 0
    for path in sorted((VAULT / "Wrestler").glob("*.md")):
        old = path.read_text(encoding="utf-8")
        base = re.sub(rf"\n*^{HEADING}\n.*?(?=^## |\Z)", "\n", old, flags=re.M | re.S)
        section = sections.get(path.stem)
        if section is None and base == old:
            continue
        changed += write(path, base.rstrip("\n") + "\n" + ("\n" + section if section else ""))
    return changed


# ------------------------------------------------------------------ Lauf ----
def main():
    part1.load_star_ratings()
    if not (VAULT / "Wrestler").is_dir():
        print(f"❌ Vault nicht gefunden: {VAULT}")
        return 1
    files = sorted(p for p in MOTW_DIR.glob("*.xml") if p.stem not in PWA_LEAGUES)
    if not files:
        print(f"❌ keine Liga-XMLs in {MOTW_DIR}")
        return 1
    order = list(CONFIG)
    leagues = [read_league(p) for p in sorted(files, key=lambda p: (order.index(p.stem) if p.stem in order else 99, p.stem))]
    data_file = OUT / "other-leagues.json"
    before = {}
    if data_file.is_file():
        before = {l["slug"]: {e["slug"]: e for e in l["events"]} for l in json.loads(data_file.read_text(encoding="utf-8"))["leagues"]}

    link, notes = Linker(), {}
    for l in leagues:
        if l["logo"] and not (VAULT / "z_Images" / l["logo"]).is_file() and (GAME_LOGOS / l["logo"]).is_file():
            shutil.copy2(GAME_LOGOS / l["logo"], VAULT / "z_Images" / l["logo"])
        notes.update(league_notes(l, link))
    s = front(title="Other Leagues", type="index") + "# Other Leagues\n\nLigen des PWA-Kosmos neben der PWA. Eigene Bilanzen und Titel, nicht in den PWA-Statistiken.\n\n"
    s += "| Liga | Name | Shows | Matches | Letzte Show |\n|---|---|---|---|---|\n"
    for l in leagues:
        own = [e for e in l["events"] if not e["pwa"]]
        s += f"| [[Other Leagues/{l['short']}/{l['short']}\\|{l['short']}]] | {l['name']} | {len(own)} | {sum(len(e['matches']) for e in own)} | {own[-1]['date'] if own else '–'} |\n"
    notes[OUT / "Other Leagues.md"] = s

    written = sum(write(p, t) for p, t in notes.items())
    profiles = update_profiles(profile_sections(leagues, link))
    write(data_file, json.dumps({"leagues": leagues}, ensure_ascii=False, indent=1) + "\n")

    for l in leagues:
        own = [e for e in l["events"] if not e["pwa"]]
        old = before.get(l["slug"], {})
        fresh = [e for e in own if e["slug"] not in old]
        edited = [e for e in own if e["slug"] in old and old[e["slug"]] != e]
        total = f"gesamt {count(len(own), 'Show')} / {count(sum(len(e['matches']) for e in own), 'Match')}"
        if len(fresh) > 3:
            print(f"BERICHT: {l['short']}: {len(fresh)} Shows neu eingetragen ({total})")
        else:
            for e in fresh:
                print(f"BERICHT: {l['short']}: neu eingetragen {german(e['date'])} {e['name']}, {count(len(e['matches']), 'Match')} ({total})")
        if edited:
            print(f"BERICHT: {l['short']}: {count(len(edited), 'Show')} aktualisiert")
    orphans = sorted(str(p.relative_to(OUT)) for p in OUT.glob("*/Events/*.md") if p not in notes)
    if orphans:
        print(f"BERICHT: ⚠️ {len(orphans)} Notizen ohne Card (nicht gelöscht): " + ", ".join(orphans[:5]))
    print(f"✅ {len(leagues)} Ligen, {written} Notizen und {profiles} Profile geschrieben")
    return 0


if __name__ == "__main__":
    sys.exit(main())
