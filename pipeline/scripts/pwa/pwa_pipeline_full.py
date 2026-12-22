#!/usr/bin/env python3
"""
PWA Pipeline Full Orchestrator — Ein Kommando macht alles.
===========================================================
PWA-XML + PWA-Classic-XML (MotW) → Merge → Obsidian → Championship-Poster → Report

Schritte:
  1. FPWW XML → PWA_Export.xlsx          (pwa_manager_part1.py)
  2. PWA Classic (MotW) → PWA_Classic_Export.xlsx (pwa_classic_export.py)
     (seit 21.12.2026; ersetzt NAWA-Cards und records.dat – beide Skripte bleiben liegen, laufen aber nicht mehr)
  4. MERGE SYNC → PWA_Sync.xlsx           (pwa_merge_sync.py)
  5. PWA_Sync → Obsidian Notes            (pwa_manager_part2.py)
  6. Championship-Änderungen → Poster     (championship_poster.py)
  7. PWI 500 Power Rankings               (pwa_pwi500.py)
  8. Other Leagues (PNCW, CWC, AULL, SPW, EWF) → Obsidian „Other Leagues“ + Wrestler-Profile (other_leagues.py)
  9. Nextcloud Scan + Report

Usage:
  python3 pwa_pipeline_full.py              # Full run
  python3 pwa_pipeline_full.py --dry-run    # Check without changes
  python3 pwa_pipeline_full.py --force      # Force all steps even if unchanged
"""

import os
import sys
import json
import subprocess
import hashlib
import shutil
from datetime import datetime
from pathlib import Path

# ─── Paths ───────────────────────────────────────────────────────────────────
SCRIPTS_DIR = Path(__file__).parent if '__file__' in dir() else Path(
    os.path.expanduser("/home/hendrik/Projekte/cswpwa-pipeline/scripts/pwa")
)
# When running from the workspace, use the pwa scripts directory
PWA_SCRIPTS = Path(os.path.expanduser("/home/hendrik/Projekte/cswpwa-pipeline/scripts/pwa"))

BASE_DIR = "/data/nextcloud"
OBSIDIAN_PWA = os.path.join(BASE_DIR, "Obsidian/PWA")
XML_PWA = os.environ.get("PWA_XML") or os.path.join(BASE_DIR, "Fire Prowrestling World/MotW_Data/SaveGames/MainSave/Professional_Wrestling_Association.xml")
MOTW_DIR = os.environ.get("PWA_MOTW_DIR") or os.path.dirname(XML_PWA)
XML_CLASSIC = os.path.join(MOTW_DIR, "Professional_Wrestling_Association_Classic.xml")

PWA_EXPORT = os.path.join(OBSIDIAN_PWA, "PWA_Export.xlsx")
CLASSIC_EXPORT = os.path.join(OBSIDIAN_PWA, "PWA_Classic_Export.xlsx")
PWA_HISTORY = os.path.join(OBSIDIAN_PWA, "PWA_History.xlsx")
PWA_SYNC = os.path.join(OBSIDIAN_PWA, "PWA_Sync.xlsx")
STATE_FILE = PWA_SCRIPTS / "pwa_pipeline_state.json"
ERROR_LOG = PWA_SCRIPTS / "pwa_pipeline_errors.log"
REPORT_FILE = os.path.join(OBSIDIAN_PWA, "Pipeline_Report.md")
CHAMP_STATE_FILE = PWA_SCRIPTS / "pwa_championship_state.json"

# Python interpreter — use the same python3 that runs this script
PYTHON = sys.executable


def log(msg, level="INFO"):
    """Print timestamped log message."""
    ts = datetime.now().strftime("%H:%M:%S")
    prefix = {"INFO": "ℹ️", "OK": "✅", "WARN": "⚠️", "ERROR": "❌", "STEP": "🔹", "REPORT": "📊"}
    print(f"[{ts}] {prefix.get(level, '•')} {msg}")


def file_hash(path):
    """Return MD5 hash of a file, or None if missing."""
    if not os.path.exists(path):
        return None
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def motw_hash():
    """Ein Hash über alle MotW-Liga-XMLs außer der PWA 2019 (PWA Classic + PWA-Shows in Fremdligen)."""
    h = hashlib.md5()
    if not os.path.isdir(MOTW_DIR):
        return None
    for name in sorted(os.listdir(MOTW_DIR)):
        pfad = os.path.join(MOTW_DIR, name)
        if name.endswith(".xml") and pfad != XML_PWA and os.path.isfile(pfad):
            h.update(name.encode() + (file_hash(pfad) or "").encode())
    return h.hexdigest()


def load_state():
    """Load pipeline state, return dict."""
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except Exception:
            return {}
    return {}


def save_state(state):
    """Save pipeline state."""
    STATE_FILE.write_text(json.dumps(state, indent=2))


def load_champ_state():
    """Load championship state for change detection."""
    if CHAMP_STATE_FILE.exists():
        try:
            return json.loads(CHAMP_STATE_FILE.read_text())
        except Exception:
            return {}
    return {}


def save_champ_state(state):
    """Save championship state."""
    CHAMP_STATE_FILE.write_text(json.dumps(state, indent=2))


def run_script(script_name, step_label, timeout=600):
    """
    Run a PWA pipeline script via subprocess.
    Returns (success: bool, output: str).
    """
    script_path = PWA_SCRIPTS / script_name
    if not script_path.exists():
        log(f"{step_label}: Script nicht gefunden: {script_path}", "ERROR")
        return False, f"ERROR: {script_path} not found"

    log(f"Starte: {step_label} ({script_name})", "STEP")
    try:
        result = subprocess.run(
            [PYTHON, str(script_path)],
            capture_output=True, text=True, timeout=timeout,
            cwd=str(OBSIDIAN_PWA) if os.path.exists(OBSIDIAN_PWA) else None,
            env={**os.environ, "PYTHONUNBUFFERED": "1"}
        )
        output = result.stdout.strip() + "\n" + result.stderr.strip()
        if result.returncode == 0:
            log(f"{step_label}: erfolgreich", "OK")
            return True, output
        else:
            log(f"{step_label}: Fehler (Exit-Code {result.returncode})", "ERROR")
            return False, output
    except subprocess.TimeoutExpired:
        log(f"{step_label}: Timeout nach {timeout}s", "ERROR")
        return False, f"TIMEOUT after {timeout}s"
    except Exception as e:
        log(f"{step_label}: Exception: {e}", "ERROR")
        return False, str(e)


def nextcloud_scan(path="/hendrik/files/Obsidian/PWA"):
    """Trigger Nextcloud files:scan for the PWA directory."""
    cmd = (
        f'docker exec -u www-data nextcloud-app php occ files:scan hendrik '
        f'--path="{path}" 2>&1'
    )
    log(f"Nextcloud Scan: {path}", "STEP")
    # PC-HS: der Nextcloud-Client lädt die Änderungen selbst hoch, kein occ-Scan nötig.
    if not os.path.exists("/usr/local/bin/docker") and not __import__("shutil").which("docker"):
        log("Nextcloud Scan: nicht nötig (Nextcloud-Client synchronisiert)", "OK")
        return True, "client-sync"
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
        output = result.stdout.strip()
        if result.returncode == 0:
            log("Nextcloud Scan: erfolgreich", "OK")
            return True, output
        else:
            log(f"Nextcloud Scan: Fehler (Exit-Code {result.returncode})", "WARN")
            return False, output
    except Exception as e:
        log(f"Nextcloud Scan: Exception: {e}", "WARN")
        return False, str(e)


def detect_championship_changes(before_state, after_sync_path):
    """Verify current canonical reigns against independent XML and Sync results."""
    from championship_detection import detect
    changes, snapshot = detect(before_state, after_sync_path,
                               Path(OBSIDIAN_PWA) / "Championships", XML_PWA)
    save_champ_state(snapshot)
    return changes


def generate_champ_poster_note(changes, report_lines):
    """Generate a championship change poster note in Obsidian."""
    if not changes:
        log("Keine Championship-Änderungen erkannt", "INFO")
        return

    for change in changes:
        # Validate the entire batch before creating directories or publishable notes.
        from championship_detection import dated
        date = change.get('date', '')
        if (not isinstance(date, str) or dated(date) != date
                or not change.get('show') or change['show'] == 'Unknown Event'
                or not all(change.get(k) for k in ('title', 'previous', 'new', 'loser'))):
            raise ValueError('Unverified/unknown championship transition cannot publish')

    poster_dir = os.path.join(OBSIDIAN_PWA, "z_Images", "Poster")
    os.makedirs(poster_dir, exist_ok=True)

    for change in changes:
        title_slug = change["title"].replace(" ", "_").replace("/", "-")
        note_path = os.path.join(OBSIDIAN_PWA, "Championships", f"CHANGE_{change['date']}_{title_slug}.md")

        content = f"""---
dg-publish: true
title: "🏆 Championship Change: {change['title']}"
type: championship_change
date: {change['date']}
---

# 🏆 Championship Change!

**{change['title']}**

| | |
|---|---|
| **Date** | {change['date']} |
| **Event** | {change['show']} |
| **New Champion** | {change['new']} |
| **Previous Champion** | {change['previous']} |
| **Defeated** | {change['loser']} |

> {change['new']} defeated {change['loser']} to become the new **{change['title']}** at {change['show']} on {change['date']}.
"""
        os.makedirs(os.path.dirname(note_path), exist_ok=True)
        with open(note_path, "w", encoding="utf-8") as f:
            f.write(content)

        log(f"Championship-Poster erstellt: {os.path.basename(note_path)}", "OK")
        report_lines.append(f"- 🏆 **{change['title']}**: {change['previous']} → **{change['new']}** ({change['date']}, {change['show']})")


def check_prerequisites():
    """Verify all required paths and volumes are accessible."""
    errors = []

    # Check Nextcloud volume
    if not os.path.exists(BASE_DIR):
        errors.append(f"Nextcloud volume nicht gemountet: {BASE_DIR}")

    # Check XML
    if not os.path.exists(XML_PWA):
        errors.append(f"PWA XML nicht gefunden: {XML_PWA}")
    else:
        log(f"XML gefunden: {XML_PWA} ({os.path.getsize(XML_PWA):,} Bytes)", "INFO")

    # Check PWA_History (immutable)
    if not os.path.exists(PWA_HISTORY):
        errors.append(f"PWA_History.xlsx nicht gefunden: {PWA_HISTORY}")

    # Check scripts directory
    if not PWA_SCRIPTS.exists():
        errors.append(f"Scripts-Verzeichnis nicht gefunden: {PWA_SCRIPTS}")

    if errors:
        for e in errors:
            log(e, "ERROR")
        return False
    return True


def main():
    """Main orchestrator."""
    print("=" * 70)
    print("🏆 PWA Pipeline Full — Complete Automation")
    print(f"   Start: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # Parse flags
    dry_run = "--dry-run" in sys.argv
    force = "--force" in sys.argv

    if dry_run:
        log("DRY-RUN Modus — keine Änderungen werden vorgenommen", "WARN")

    # ─── Prerequisites ───────────────────────────────────────────────────
    log("Prüfe Voraussetzungen...", "STEP")
    if not check_prerequisites():
        log("ABBruch: Voraussetzungen nicht erfüllt", "ERROR")
        sys.exit(1)
    log("Alle Voraussetzungen erfüllt", "OK")

    # Load state
    state = load_state()
    error_log_entries = []
    report_lines = []
    steps_ok = 0
    steps_fail = 0
    steps_skipped = 0

    # Track pre-run hashes for change detection
    xml_hash = file_hash(XML_PWA)
    classic_hash = motw_hash()
    export_hash_before = file_hash(PWA_EXPORT)
    sync_hash_before = file_hash(PWA_SYNC)

    log(f"XML Hash: {xml_hash}", "INFO")
    log(f"MotW-Ligen Hash: {classic_hash}", "INFO")

    # ─── Step 1: Part 1 (XML → PWA_Export) ──────────────────────────────
    if not force and xml_hash and xml_hash == state.get("last_xml_hash"):
        log("Step 1: XML unverändert — überspringe Part 1", "INFO")
        steps_skipped += 1
        report_lines.append("- 🔹 **Part 1** (XML → Export): übersprungen (XML unverändert)")
    elif dry_run:
        log("Step 1: [DRY-RUN] Würde Part 1 ausführen", "INFO")
        report_lines.append("- 🔹 **Part 1** (XML → Export): [dry-run]")
    else:
        ok, out = run_script("pwa_manager_part1.py", "Step 1: Part 1 (XML → PWA_Export)")
        if ok:
            steps_ok += 1
            state["last_xml_hash"] = xml_hash
            state["last_part1_ts"] = datetime.now().isoformat()
            report_lines.append(f"- ✅ **Part 1** (XML → Export): {PWA_EXPORT}")
        else:
            steps_fail += 1
            error_log_entries.append(f"[{datetime.now().isoformat()}] Part 1 FAILED:\n{out}")
            report_lines.append(f"- ❌ **Part 1** (XML → Export): FEHLER")

    # ─── Step 2: PWA Classic (MotW) → PWA_Classic_Export ─────────────────
    if not force and classic_hash == state.get("last_classic_hash") and os.path.exists(CLASSIC_EXPORT):
        log("Step 2: MotW-Ligen unverändert — überspringe Classic-Export", "INFO")
        steps_skipped += 1
        report_lines.append("- 🔹 **PWA Classic** (MotW → Export): übersprungen (unverändert)")
    elif dry_run:
        log("Step 2: [DRY-RUN] Würde Classic-Export ausführen", "INFO")
        report_lines.append("- 🔹 **PWA Classic** (MotW → Export): [dry-run]")
    else:
        ok, out = run_script("pwa_classic_export.py", "Step 2: PWA Classic (MotW → PWA_Classic_Export)")
        if ok:
            steps_ok += 1
            state["last_classic_hash"] = classic_hash
            state["last_classic_ts"] = datetime.now().isoformat()
            report_lines.append(f"- ✅ **PWA Classic** (MotW → Export): {CLASSIC_EXPORT}")
        else:
            steps_fail += 1
            error_log_entries.append(f"[{datetime.now().isoformat()}] Classic Export FAILED:\n{out}")
            report_lines.append(f"- ❌ **PWA Classic** (MotW → Export): FEHLER")

    # ─── Step 4: MERGE SYNC ──────────────────────────────────────────────
    # Always run merge if any input changed (Part 1, PWA Classic, PWA_History)
    inputs_changed = (
        force or
        xml_hash != state.get("last_xml_hash_before_merge") or
        file_hash(CLASSIC_EXPORT) != state.get("last_classic_export_hash") or
        file_hash(PWA_HISTORY) != state.get("last_history_hash")
    )

    if not inputs_changed and not dry_run:
        log("Step 4: Keine Input-Änderungen — überspringe Merge", "INFO")
        steps_skipped += 1
        report_lines.append("- 🔹 **Merge Sync**: übersprungen (keine Änderungen)")
    elif dry_run:
        log("Step 4: [DRY-RUN] Würde Merge Sync ausführen", "INFO")
        report_lines.append("- 🔹 **Merge Sync**: [dry-run]")
    else:
        # Record pre-merge hashes
        state["last_xml_hash_before_merge"] = xml_hash
        state["last_classic_export_hash"] = file_hash(CLASSIC_EXPORT)
        state["last_history_hash"] = file_hash(PWA_HISTORY)

        ok, out = run_script("pwa_merge_sync.py", "Step 4: Merge Sync")
        if ok:
            steps_ok += 1
            state["last_merge_ts"] = datetime.now().isoformat()
            report_lines.append(f"- ✅ **Merge Sync**: {PWA_SYNC}")
            # Extract merge stats from output
            for line in out.split("\n"):
                if "Gesamt:" in line or "Zeitraum:" in line:
                    report_lines.append(f"  {line.strip()}")
        else:
            steps_fail += 1
            error_log_entries.append(f"[{datetime.now().isoformat()}] Merge Sync FAILED:\n{out}")
            report_lines.append(f"- ❌ **Merge Sync**: FEHLER")

    # ─── Step 5: Part 2 (Sync → Obsidian) ───────────────────────────────
    sync_hash_after = file_hash(PWA_SYNC)
    sync_changed = force or (sync_hash_after != sync_hash_before)

    if not sync_changed and not dry_run:
        log("Step 5: PWA_Sync unverändert — überspringe Part 2", "INFO")
        steps_skipped += 1
        report_lines.append("- 🔹 **Part 2** (Sync → Obsidian): übersprungen (unverändert)")
    elif dry_run:
        log("Step 5: [DRY-RUN] Würde Part 2 ausführen", "INFO")
        report_lines.append("- 🔹 **Part 2**: [dry-run]")
    elif not os.path.exists(PWA_SYNC):
        log("Step 5: PWA_Sync.xlsx fehlt — überspringe Part 2", "WARN")
        steps_fail += 1
        error_log_entries.append(f"[{datetime.now().isoformat()}] Part 2 SKIPPED: PWA_Sync.xlsx missing")
        report_lines.append("- ❌ **Part 2** (Sync → Obsidian): PWA_Sync.xlsx fehlt")
    else:
        ok, out = run_script("pwa_manager_part2.py", "Step 5: Part 2 (Sync → Obsidian)")
        if ok:
            steps_ok += 1
            state["last_part2_ts"] = datetime.now().isoformat()
            report_lines.append("- ✅ **Part 2** (Sync → Obsidian): Notes generiert")
        else:
            steps_fail += 1
            error_log_entries.append(f"[{datetime.now().isoformat()}] Part 2 FAILED:\n{out}")
            report_lines.append(f"- ❌ **Part 2** (Sync → Obsidian): FEHLER")

    # ─── Step 6: Championship-Änderungen → Poster ────────────────────────
    if dry_run:
        log("Step 6: [DRY-RUN] Würde Championship-Detection ausführen", "INFO")
        report_lines.append("- 🔹 **Championship-Poster**: [dry-run]")
    elif not os.path.exists(PWA_SYNC):
        log("Step 6: PWA_Sync fehlt — überspringe Championship-Detection", "WARN")
        report_lines.append("- ⚠️ **Championship-Poster**: übersprungen (kein Sync)")
    else:
        log("Step 6: Championship-Änderungen prüfen...", "STEP")
        try:
            champ_before = load_champ_state()
            changes = detect_championship_changes(champ_before, PWA_SYNC)
            if changes:
                generate_champ_poster_note(changes, report_lines)
                steps_ok += 1
            else:
                log("Keine neuen Championship-Änderungen", "INFO")
                report_lines.append("- 🔹 **Championship-Poster**: keine Änderungen")
                steps_ok += 1
        except Exception as e:
            log(f"Championship-Detection Fehler: {e}", "ERROR")
            steps_fail += 1
            error_log_entries.append(f"[{datetime.now().isoformat()}] Championship FAILED: {e}")
            report_lines.append(f"- ⚠️ **Championship-Poster**: Fehler - {e}")

    # ─── Step 7: PWI 500 ──────────────────────────────────────────────────
    if dry_run:
        log("Step 7: [DRY-RUN] Würde PWI 500 ausführen", "INFO")
        report_lines.append("- 🔹 **PWI 500**: [dry-run]")
    elif not os.path.exists(PWA_SYNC):
        log("Step 7: PWA_Sync fehlt — überspringe PWI 500", "WARN")
        report_lines.append("- ⚠️ **PWI 500**: übersprungen (kein Sync)")
    else:
        ok, out = run_script("pwa_pwi500.py", "Step 7: PWI Power Rankings")
        if ok:
            steps_ok += 1
            state["last_pwi_ts"] = datetime.now().isoformat()
            report_lines.append("- ✅ **PWI 500**: Rankings aktualisiert")
        else:
            steps_fail += 1
            error_log_entries.append(f"[{datetime.now().isoformat()}] PWI 500 FAILED:\n{out}")
            report_lines.append(f"- ⚠️ **PWI 500**: Fehler (nicht kritisch)")

    # ─── Step 8: Other Leagues ────────────────────────────────────────────
    # Immer nach Part 2 (der schreibt die Profile neu); unveränderte Notizen fasst das Skript nicht an.
    if dry_run:
        log("Step 8: [DRY-RUN] Würde Other Leagues ausführen", "INFO")
        report_lines.append("- 🔹 **Other Leagues**: [dry-run]")
    else:
        os.environ["PWA_MOTW_DIR"] = MOTW_DIR
        ok, out = run_script("other_leagues.py", "Step 8: Other Leagues")
        if ok:
            steps_ok += 1
            details = [l.split("BERICHT:", 1)[1].strip() for l in out.splitlines() if l.startswith("BERICHT:")]
            report_lines.append("- ✅ **Other Leagues**: " + ("; ".join(details) if details else "keine Änderungen"))
        else:
            steps_fail += 1
            error_log_entries.append(f"[{datetime.now().isoformat()}] Other Leagues FAILED:\n{out}")
            report_lines.append("- ❌ **Other Leagues**: FEHLER")

    # ─── Step 9: Nextcloud Scan ───────────────────────────────────────────
    if dry_run:
        log("Step 9: [DRY-RUN] Würde Nextcloud Scan ausführen", "INFO")
        report_lines.append("- 🔹 **Nextcloud Scan**: [dry-run]")
    else:
        ok, out = nextcloud_scan()
        if ok:
            steps_ok += 1
            state["last_scan_ts"] = datetime.now().isoformat()
            report_lines.append("- ✅ **Nextcloud Scan**: abgeschlossen")
        else:
            # Non-critical — warn but don't fail
            report_lines.append(f"- ⚠️ **Nextcloud Scan**: Fehler (nicht kritisch)")
            if out:
                report_lines.append(f"  {out[:200]}")

    # ─── Save State ───────────────────────────────────────────────────────
    state["last_run_ts"] = datetime.now().isoformat()
    state["last_xml_hash"] = xml_hash or state.get("last_xml_hash")
    save_state(state)

    # ─── Write Error Log ──────────────────────────────────────────────────
    if error_log_entries:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n{'='*60}\n")
            f.write(f"Run: {datetime.now().isoformat()}\n")
            f.write(f"{'='*60}\n")
            for entry in error_log_entries:
                f.write(entry + "\n")
        log(f"{len(error_log_entries)} Fehler geloggt → {ERROR_LOG}", "WARN")

    # ─── Generate Report ──────────────────────────────────────────────────
    report = f"""# PWA Pipeline Report
**Datum:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Status:** {steps_ok} OK / {steps_fail} Fehler / {steps_skipped} übersprungen

## Schritte
"""
    for line in report_lines:
        report += line + "\n"

    report += f"""
## Zusammenfassung
- **Erfolgreich:** {steps_ok} Schritte
- **Fehlgeschlagen:** {steps_fail} Schritte
- **Übersprungen:** {steps_skipped} Schritte
- **Fehlerlog:** {ERROR_LOG if error_log_entries else 'keine'}
"""

    if not dry_run:
        try:
            report_dir = os.path.join(OBSIDIAN_PWA, "00_Index")
            os.makedirs(report_dir, exist_ok=True)
            with open(REPORT_FILE, "w", encoding="utf-8") as f:
                f.write(report)
            log(f"Report gespeichert: {REPORT_FILE}", "OK")
        except Exception as e:
            log(f"Report konnte nicht gespeichert werden: {e}", "WARN")

    # ─── Final Summary ─────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("📊 PIPELINE REPORT")
    print("=" * 70)
    for line in report_lines:
        print(f"  {line}")
    print(f"\n  ✅ Erfolgreich: {steps_ok}  ❌ Fehler: {steps_fail}  🔹 Übersprungen: {steps_skipped}")
    print("=" * 70)

    if steps_fail > 0 and not dry_run:
        log("Pipeline mit Fehlern abgeschlossen — siehe Error-Log", "WARN")
        sys.exit(1)
    else:
        log("Pipeline erfolgreich abgeschlossen!", "OK")


if __name__ == "__main__":
    main()
