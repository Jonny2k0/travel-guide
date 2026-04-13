"""LLM-basierter Freitext-Parser für den IntakeAgent.

Nutzt Claude API um aus natürlichem Text strukturierte Reise-Parameter
zu extrahieren. Deutlich flexibler als der Regex-Parser, aber benötigt
einen ANTHROPIC_API_KEY.

Fallback: Wenn kein API-Key oder LLM-Fehler → None zurückgeben,
IntakeAgent nutzt dann den Regex-Parser.
"""

from __future__ import annotations

import json
import logging
from datetime import date

from app.agents.intake_parser import ParseResult
from app.llm.client import llm_complete

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
Du bist ein Parser für Reiseanfragen. Extrahiere strukturierte Daten aus dem Freitext.

Antworte NUR mit einem JSON-Objekt mit diesen Feldern:
{{
  "startort": "Name der Stadt oder null",
  "reisezeitraum_von": "YYYY-MM-DD oder null",
  "reisezeitraum_bis": "YYYY-MM-DD oder null",
  "reisedauer_tage": Zahl oder null,
  "zusammenfassung": "Kurze Zusammenfassung der Wünsche"
}}

Regeln:
- Relative Datumsangaben wie "Ende Juni" in konkrete Daten umrechnen (aktuelles Jahr: {year})
- "Ende Juni" = ca. 25.06, "Anfang August" = ca. 05.08, "Mitte Juli" = ca. 15.07
- Wenn nur ein Monat genannt wird ohne Präzisierung, nimm den 1. bis letzten Tag
- "eine Woche" = 7, "verlängertes Wochenende" = 4
- Startort: nur den Stadtnamen extrahieren, "ab Oldenburg" → "Oldenburg"
- Wenn etwas nicht im Text steht → null setzen
- Antworte ausschließlich mit dem JSON, kein weiterer Text"""


async def parse_freitext_llm(text: str) -> ParseResult | None:
    """Parst Freitext via Claude API.

    Returns:
        ParseResult bei Erfolg, None bei Fehler oder fehlendem API-Key.
    """
    system = _SYSTEM_PROMPT.format(year=date.today().year)

    response = await llm_complete(
        system=system,
        user_message=text,
        max_tokens=256,
        temperature=0.0,
    )

    if response is None:
        return None

    try:
        # Manchmal kommt JSON in Markdown-Codeblöcken
        cleaned = response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()

        data = json.loads(cleaned)

        return ParseResult(
            startort=data.get("startort"),
            reisezeitraum_von=_parse_date(data.get("reisezeitraum_von")),
            reisezeitraum_bis=_parse_date(data.get("reisezeitraum_bis")),
            reisedauer_tage=data.get("reisedauer_tage"),
        )
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        logger.warning("LLM-Parser: Antwort nicht parsbar: %s — %s", response[:200], exc)
        return None


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None
