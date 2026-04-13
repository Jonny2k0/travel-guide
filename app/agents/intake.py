"""IntakeAgent – Nutzer interviewen und Session-Wünsche extrahieren.

Verantwortung:
  - Nutzer interviewen
  - Session-Wünsche extrahieren
  - fehlende Informationen erkennen
  - aus freiem Text strukturierte Parameter machen

Parsing-Strategie:
  1. Strukturierte Felder aus raw_input übernehmen
  2. Freitext parsen: LLM (Claude API) → Fallback Regex
  3. Pflichtfelder prüfen → bei Lücken follow_up_questions setzen
"""

from __future__ import annotations

import logging
from datetime import date

from app.agents.base import BaseAgent
from app.agents.intake_llm import parse_freitext_llm
from app.agents.intake_parser import parse_freitext
from app.models.schemas import AgentContext, PlanningMode, SessionRequest

logger = logging.getLogger(__name__)


# Rückfragen für fehlende Pflichtfelder
_QUESTIONS = {
    "startort": "Von wo startest du deine Reise? (z.B. 'Oldenburg', 'Berlin')",
    "reisezeitraum": "Wann möchtest du ungefähr reisen? (z.B. 'Ende Juni', '15.-25. Juli')",
}


class IntakeAgent(BaseAgent):

    name = "IntakeAgent"

    async def run(self, context: AgentContext) -> AgentContext:
        # Wenn bereits ein vollständiger SessionRequest vorliegt, nichts tun
        if context.session_request and context.session_request.startort:
            return context

        raw = context.raw_input

        # --- Felder aus strukturierten Eingaben ---
        startort = raw.get("startort")
        reisezeitraum_von: date | None = None
        reisezeitraum_bis: date | None = None
        reisedauer_tage: int | None = None

        if raw.get("reisezeitraum_von"):
            reisezeitraum_von = date.fromisoformat(raw["reisezeitraum_von"])
        if raw.get("reisezeitraum_bis"):
            reisezeitraum_bis = date.fromisoformat(raw["reisezeitraum_bis"])
        if raw.get("reisedauer_tage"):
            reisedauer_tage = int(raw["reisedauer_tage"])

        modus = PlanningMode(raw.get("modus", "planung"))
        freitext = raw.get("freitext")

        # --- Freitext parsen: LLM zuerst, Regex als Fallback ---
        if freitext:
            parsed = await self._parse_freitext(freitext)
            if not startort and parsed.startort:
                startort = parsed.startort
            if not reisezeitraum_von and parsed.reisezeitraum_von:
                reisezeitraum_von = parsed.reisezeitraum_von
            if not reisezeitraum_bis and parsed.reisezeitraum_bis:
                reisezeitraum_bis = parsed.reisezeitraum_bis
            if not reisedauer_tage and parsed.reisedauer_tage:
                reisedauer_tage = parsed.reisedauer_tage

        # --- Pflichtfelder prüfen ---
        missing: list[str] = []
        if not startort:
            missing.append("startort")
        if not reisezeitraum_von and not reisezeitraum_bis:
            missing.append("reisezeitraum")

        if missing:
            context.follow_up_questions = [_QUESTIONS[f] for f in missing]
            return context

        # --- SessionRequest bauen ---
        context.session_request = SessionRequest(
            startort=startort,
            reisezeitraum_von=reisezeitraum_von,
            reisezeitraum_bis=reisezeitraum_bis,
            reisedauer_tage=reisedauer_tage,
            freitext=freitext,
            modus=modus,
        )
        return context

    @staticmethod
    async def _parse_freitext(text: str):
        """Parst Freitext: LLM wenn verfügbar, sonst Regex."""
        from app.agents.intake_parser import ParseResult

        llm_result = await parse_freitext_llm(text)
        if llm_result is not None:
            logger.info("IntakeAgent: LLM-Parser genutzt")
            return llm_result

        logger.info("IntakeAgent: Regex-Fallback genutzt")
        return parse_freitext(text)
