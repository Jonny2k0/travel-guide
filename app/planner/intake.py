"""Freitext-Intake: strukturierte Eingabefelder + Freitext → SessionRequest.

Parsing-Strategie:
  1. Strukturierte Felder aus ``raw`` direkt übernehmen
  2. Freitext parsen: LLM (Claude API) zuerst, Regex als Fallback
  3. Nur Lücken füllen — bestehende strukturierte Werte haben Vorrang
  4. Pflichtfelder prüfen → bei Lücken Rückfragen zurückgeben

Rückgabe: ``(SessionRequest, [])`` oder ``(None, follow_ups)``.
"""

from __future__ import annotations

import logging
from datetime import date

from app.agents.intake_llm import parse_freitext_llm
from app.agents.intake_parser import ParseResult, parse_freitext
from app.models.schemas import PlanningMode, SessionRequest

logger = logging.getLogger(__name__)

# Rückfragen für fehlende Pflichtfelder (gleiche Texte wie vorher, damit die
# Frontend-Mapping-Logik weiter funktioniert)
FOLLOW_UP_QUESTIONS = {
    "startort": "Von wo startest du deine Reise? (z.B. 'Oldenburg', 'Berlin')",
    "reisezeitraum": "Wann möchtest du ungefähr reisen? (z.B. 'Ende Juni', '15.-25. Juli')",
}


async def parse_intake(
    raw: dict[str, str],
) -> tuple[SessionRequest | None, list[str]]:
    """Parst Roh-Input zu einem SessionRequest.

    Gibt ``(None, [...Fragen])`` zurück wenn Pflichtfelder (``startort`` +
    mindestens ein Datum) fehlen und auch Freitext sie nicht liefern konnte.
    """
    startort = raw.get("startort")
    reisezeitraum_von = _iso_date(raw.get("reisezeitraum_von"))
    reisezeitraum_bis = _iso_date(raw.get("reisezeitraum_bis"))
    reisedauer_tage = _int_or_none(raw.get("reisedauer_tage"))
    modus = PlanningMode(raw.get("modus", "planung"))
    freitext = raw.get("freitext")

    # Freitext nur parsen wenn vorhanden UND mindestens ein Feld fehlt
    if freitext and not (startort and reisezeitraum_von):
        parsed = await _parse_freitext(freitext)
        startort = startort or parsed.startort
        reisezeitraum_von = reisezeitraum_von or parsed.reisezeitraum_von
        reisezeitraum_bis = reisezeitraum_bis or parsed.reisezeitraum_bis
        reisedauer_tage = reisedauer_tage or parsed.reisedauer_tage

    missing: list[str] = []
    if not startort:
        missing.append("startort")
    if not reisezeitraum_von and not reisezeitraum_bis:
        missing.append("reisezeitraum")

    if missing:
        return None, [FOLLOW_UP_QUESTIONS[f] for f in missing]

    return (
        SessionRequest(
            startort=startort,
            reisezeitraum_von=reisezeitraum_von,
            reisezeitraum_bis=reisezeitraum_bis,
            reisedauer_tage=reisedauer_tage,
            freitext=freitext,
            modus=modus,
        ),
        [],
    )


async def _parse_freitext(text: str) -> ParseResult:
    """LLM zuerst, Regex als Fallback. LLM-Fehler oder fehlender Key → Regex."""
    llm_result = await parse_freitext_llm(text)
    if llm_result is not None:
        logger.info("intake: LLM-Parser genutzt")
        return llm_result
    logger.info("intake: Regex-Fallback genutzt")
    return parse_freitext(text)


def _iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _int_or_none(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None
