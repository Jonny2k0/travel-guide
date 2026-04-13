"""Regelbasierter Parser für deutsche Freitext-Reiseanfragen.

Extrahiert strukturierte Felder aus natürlichsprachigem Text.
Dieses Modul ist bewusst als separates Modul angelegt, damit es
später durch LLM-basiertes Parsing ersetzt werden kann.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from dataclasses import dataclass


@dataclass
class ParseResult:
    """Ergebnis des Freitext-Parsings."""
    startort: str | None = None
    reisezeitraum_von: date | None = None
    reisezeitraum_bis: date | None = None
    reisedauer_tage: int | None = None


# Aktuelles Jahr für relative Datumsangaben
_CURRENT_YEAR = date.today().year

# Monatsnamen → Monatsnummer
_MONATE = {
    "januar": 1, "februar": 2, "märz": 3, "april": 4,
    "mai": 5, "juni": 6, "juli": 7, "august": 8,
    "september": 9, "oktober": 10, "november": 11, "dezember": 12,
    "jan": 1, "feb": 2, "mär": 3, "apr": 4,
    "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dez": 12,
}

# Relative Zeitangaben → (Tag im Monat)
_RELATIVE_ZEIT = {
    "anfang": 5,
    "mitte": 15,
    "ende": 25,
}


def parse_freitext(text: str) -> ParseResult:
    """Extrahiert Reiseparameter aus deutschem Freitext."""
    result = ParseResult()
    lower = text.lower()

    result.startort = _extract_startort(lower)
    result.reisedauer_tage = _extract_dauer(lower)

    von, bis = _extract_zeitraum(lower)
    result.reisezeitraum_von = von
    result.reisezeitraum_bis = bis

    # Wenn nur Startdatum und Dauer, Enddatum ableiten
    if result.reisezeitraum_von and not result.reisezeitraum_bis and result.reisedauer_tage:
        result.reisezeitraum_bis = result.reisezeitraum_von + timedelta(days=result.reisedauer_tage)

    return result


def _extract_startort(text: str) -> str | None:
    """Erkennt Startort-Angaben: 'ab Oldenburg', 'von Berlin', 'Start München'."""
    # Stopwörter, die nicht zum Ortsnamen gehören
    _stop = {"aus", "nach", "wandern", "los", "und", "im", "in", "am", "zum"}
    pattern = r"(?:ab|von|aus|start(?:ort)?[\s:]*)\s+([a-zäöüß]+(?:\s+[a-zäöüß]+)?)"
    match = re.search(pattern, text)
    if match:
        words = match.group(1).split()
        # Nur Wörter bis zum ersten Stopwort nehmen
        clean: list[str] = []
        for w in words:
            if w in _stop:
                break
            clean.append(w)
        if clean:
            return " ".join(clean).title()
    return None


def _extract_dauer(text: str) -> int | None:
    """Erkennt Dauerangaben: '5 Tage', 'eine Woche', '2 Wochen'."""
    # "X Tage"
    match = re.search(r"(\d+)\s*tage?", text)
    if match:
        return int(match.group(1))

    # "eine Woche"
    if "eine woche" in text or "1 woche" in text:
        return 7

    # "X Wochen"
    match = re.search(r"(\d+)\s*wochen?", text)
    if match:
        return int(match.group(1)) * 7

    return None


def _extract_zeitraum(text: str) -> tuple[date | None, date | None]:
    """Erkennt Zeitraumangaben aus dem Text.

    Unterstützt:
    - "Ende Juni" → 25.06
    - "Anfang August" → 05.08
    - "15. Juli bis 25. Juli" → exaktes Datum
    - "15.-25. Juli" → Kurzform
    - "Juni" → 01.06 - 30.06
    """
    # Exakte Daten: "15. Juli bis 25. Juli" oder "15.07. bis 25.07."
    pattern_range = (
        r"(\d{1,2})\.\s*(?:(\w+)|(\d{1,2})\.)?\s*"
        r"(?:bis|[-–])\s*"
        r"(\d{1,2})\.\s*(\w+|\d{1,2}\.?)"
    )
    match = re.search(pattern_range, text)
    if match:
        tag_von = int(match.group(1))
        tag_bis = int(match.group(4))
        # Monat aus dem letzten Teil nehmen
        monat_str = match.group(5).rstrip(".")
        monat = _parse_monat(monat_str)
        if monat:
            von = _safe_date(tag_von, monat)
            bis = _safe_date(tag_bis, monat)
            if von and bis:
                return von, bis

    # "Ende Juni", "Anfang August", "Mitte September"
    for prefix, tag in _RELATIVE_ZEIT.items():
        pattern = rf"{prefix}\s+(\w+)"
        match = re.search(pattern, text)
        if match:
            monat = _parse_monat(match.group(1))
            if monat:
                d = _safe_date(tag, monat)
                if d:
                    return d, None

    # Nur Monatsname: "im Juni", "Juni"
    for name, monat_nr in _MONATE.items():
        if re.search(rf"\b{name}\b", text):
            von = _safe_date(1, monat_nr)
            bis = _safe_date(28, monat_nr)  # Konservativ
            if von and bis:
                return von, bis

    return None, None


def _parse_monat(text: str) -> int | None:
    """Wandelt einen Monatsnamen oder eine Zahl in eine Monatsnummer um."""
    text = text.strip().lower().rstrip(".")
    if text in _MONATE:
        return _MONATE[text]
    try:
        n = int(text)
        if 1 <= n <= 12:
            return n
    except ValueError:
        pass
    return None


def _safe_date(tag: int, monat: int) -> date | None:
    """Erstellt ein Datum, gibt None bei ungültigen Werten zurück."""
    year = _CURRENT_YEAR
    # Wenn der Monat in der Vergangenheit liegt, nächstes Jahr nehmen
    if monat < date.today().month:
        year += 1
    elif monat == date.today().month and tag < date.today().day:
        year += 1
    try:
        return date(year, monat, min(tag, 28))
    except ValueError:
        return None
