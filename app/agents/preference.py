"""PreferenceAgent – Dauerpräferenzen und Session-Wünsche verwalten.

Verantwortung:
  - dauerhafte Präferenzen aus Storage laden
  - Session-Wünsche aus dem SessionRequest extrahieren
  - beides in context.preferences zusammenführen
  - Lernvorschläge aus Gesprächen ableiten (später LLM-gestützt)

Grundregel: Keine stillen Profiländerungen — Lernvorschläge werden
nur als Vorschläge gespeichert, nicht direkt übernommen.
"""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.models.schemas import AgentContext, PreferenceRule, UserPreferences


class PreferenceAgent(BaseAgent):

    name = "PreferenceAgent"

    async def run(self, context: AgentContext) -> AgentContext:
        storage = context.storage

        # --- Dauerpräferenzen aus Storage laden ---
        dauerhafte_regeln: list[PreferenceRule] = []
        if storage:
            data = await storage.read_json("profile", "user_profile")
            if data and "dauerhafte_regeln" in data:
                dauerhafte_regeln = [
                    PreferenceRule.model_validate(r) for r in data["dauerhafte_regeln"]
                ]

        # --- Session-Wünsche aus dem Request extrahieren ---
        session_wuensche: dict[str, str] = {}
        req = context.session_request
        if req:
            if req.freitext:
                session_wuensche["freitext"] = req.freitext
            if req.modus:
                session_wuensche["modus"] = req.modus.value
            if req.reisedauer_tage:
                session_wuensche["reisedauer"] = f"{req.reisedauer_tage} Tage"
            # Extras direkt übernehmen
            session_wuensche.update(req.extras)

        # --- Lernvorschläge (heuristisch, später LLM) ---
        lernvorschlaege = _generate_learning_suggestions(
            dauerhafte_regeln, session_wuensche
        )

        context.preferences = UserPreferences(
            dauerhafte_regeln=dauerhafte_regeln,
            session_wuensche=session_wuensche,
            lernvorschlaege=lernvorschlaege,
        )
        return context


def _generate_learning_suggestions(
    regeln: list[PreferenceRule],
    session: dict[str, str],
) -> list[str]:
    """Einfache heuristische Lernvorschläge.

    Später durch LLM-basierte Mustererkennung ersetzbar.
    """
    suggestions: list[str] = []
    regel_texte = {r.regel.lower() for r in regeln}

    # Vorschlag: Wenn Session auf Langstrecke hindeutet aber keine Regel existiert
    dauer_str = session.get("reisedauer", "")
    if dauer_str:
        try:
            tage = int(dauer_str.split()[0])
            if tage >= 7 and not any("lang" in r for r in regel_texte):
                suggestions.append(
                    "Du planst eine Tour von mindestens einer Woche — "
                    "soll ich mir merken, dass du längere Touren bevorzugst?"
                )
        except (ValueError, IndexError):
            pass

    return suggestions
