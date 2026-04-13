"""Season-Scoring als pure function.

Eine Region ist saisonal gut geeignet wenn der Reisezeitraum in ihren
``beste_monate`` liegt, akzeptabel bei ``akzeptable_monate``, sonst
ungeeignet. Ausgabe ist ein ``SeasonAssessment`` mit Eignungswert [0..1]
und textueller Begründung.

Reine Funktion — kein I/O, keine Seiteneffekte — damit gut testbar.
"""

from __future__ import annotations

from datetime import date

from app.models.schemas import SeasonAssessment
from app.planner.catalog import CatalogEntry

_MONATSNAMEN = [
    "", "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]

# Bewertungsgewichte pro Monat
_BEST_SCORE = 1.0
_OK_SCORE = 0.6
_BAD_SCORE = 0.15
_NEUTRAL_SCORE = 0.5  # Fallback bei fehlenden Daten


def months_in_range(von: date, bis: date) -> list[int]:
    """Alle Monate die der Zeitraum berührt (inklusive)."""
    if bis < von:
        return [von.month]
    monate: list[int] = []
    y, m = von.year, von.month
    while (y, m) <= (bis.year, bis.month):
        monate.append(m)
        m += 1
        if m > 12:
            m = 1
            y += 1
    return monate


def score_season(
    region_name: str,
    von: date,
    bis: date,
    entry: CatalogEntry | None,
) -> SeasonAssessment:
    """Bewertet saisonale Eignung einer Region für einen Zeitraum.

    ``entry`` ist None wenn die Region nicht im Katalog ist (z.B. LLM-Vorschlag).
    Dann neutrale Bewertung 0.5.
    """
    if not entry:
        return SeasonAssessment(
            region=region_name,
            zeitraum_von=von,
            zeitraum_bis=bis,
            eignung=_NEUTRAL_SCORE,
            warum_jetzt="Keine Katalogdaten vorhanden — Eignung unklar.",
            warum_nicht_jetzt="Ohne Klimadaten keine Einschätzung möglich.",
        )

    monate = months_in_range(von, bis)
    beste = set(entry.beste_monate)
    akzeptabel = set(entry.akzeptable_monate)

    if not monate:
        eignung = _NEUTRAL_SCORE
    else:
        per_month = [
            _BEST_SCORE if m in beste else _OK_SCORE if m in akzeptabel else _BAD_SCORE
            for m in monate
        ]
        eignung = round(sum(per_month) / len(per_month), 2)

    return SeasonAssessment(
        region=region_name,
        zeitraum_von=von,
        zeitraum_bis=bis,
        eignung=eignung,
        warum_jetzt=_warum_jetzt(monate, beste, akzeptabel, entry),
        warum_nicht_jetzt=_warum_nicht_jetzt(monate, beste, akzeptabel, entry),
        offseason_chancen=_offseason_chancen(monate, beste | akzeptabel, entry),
        alternatives_fenster=_alternatives_fenster(monate, beste, entry),
    )


def _warum_jetzt(
    monate: list[int], beste: set[int], akzeptabel: set[int], entry: CatalogEntry
) -> str:
    in_bester = [m for m in monate if m in beste]
    if in_bester and len(in_bester) == len(monate):
        return f"Optimaler Zeitraum für {entry.name} — beste Saison."
    if in_bester:
        namen = ", ".join(_MONATSNAMEN[m] for m in in_bester)
        verb = "ist" if len(in_bester) == 1 else "sind"
        return f"{namen} {verb} in der besten Saison für {entry.name}."
    if any(m in akzeptabel for m in monate):
        return f"Akzeptabler Zeitraum — nicht optimal, aber machbar für {entry.name}."
    return f"Keine besonders gute Saison für {entry.name} im gewählten Zeitraum."


def _warum_nicht_jetzt(
    monate: list[int], beste: set[int], akzeptabel: set[int], entry: CatalogEntry
) -> str:
    schlecht = [m for m in monate if m not in beste and m not in akzeptabel]
    if not schlecht:
        return "Keine wesentlichen saisonalen Einschränkungen."
    namen = ", ".join(_MONATSNAMEN[m] for m in schlecht)
    return (
        f"{namen}: außerhalb der empfohlenen Saison für {entry.name}. "
        f"Mögliche Risiken: Kälte, Schnee, gesperrte Wege oder eingeschränkte Infrastruktur."
    )


def _offseason_chancen(
    monate: list[int], alle_ok: set[int], entry: CatalogEntry
) -> str | None:
    if all(m in alle_ok for m in monate):
        return None
    vorteile = []
    if "günstig" in entry.tags:
        vorteile.append("günstigere Preise")
    vorteile.extend(["weniger Touristen", "mehr Einsamkeit"])
    return f"Offseason-Chancen: {', '.join(vorteile)}. Aber Wetter-Risiko beachten."


def _alternatives_fenster(
    monate: list[int], beste: set[int], entry: CatalogEntry
) -> str | None:
    if not beste or all(m in beste for m in monate):
        return None
    namen = ", ".join(_MONATSNAMEN[m] for m in sorted(beste))
    return f"Optimales Fenster für {entry.name}: {namen}."
