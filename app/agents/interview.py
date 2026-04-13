"""Interview-Logik — smartes regelbasiertes Gespräch vor der Pipeline.

Führt ein kurzes Interview mit dem Nutzer. Jede Frage baut auf den
bisherigen Antworten auf — nur Felder die noch fehlen werden erfragt.
Nutzt den intake_parser für Freitext-Extraktion, KEIN LLM nötig.

Flow:
  1. User gibt initialen Wunsch ein
  2. System extrahiert was es kann
  3. Nächste relevante Frage wird gestellt (keine Wiederholungen)
  4. Nach 2-4 Runden oder "los"/"fertig" → Pipeline startet
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from app.agents.intake_parser import parse_freitext


class InterviewState(BaseModel):
    """Zustand des laufenden Interviews."""
    messages: list[dict[str, str]] = Field(default_factory=list)
    extracted: dict[str, str] = Field(default_factory=dict)
    is_complete: bool = False
    turn: int = 0
    error: str | None = None


# Fragen-Pool: (feld, frage, optionen)
# Reihenfolge = Priorität. Felder die schon bekannt sind werden übersprungen.
_QUESTION_POOL: list[tuple[str, str, list[str]]] = [
    ("startort", "Von wo startest du? 📍", ["Oldenburg", "Berlin", "Hamburg", "München", "Köln"]),
    ("reisezeitraum", "Wann soll es losgehen? 📅", ["Ende Juni", "Mitte Juli", "Anfang August", "September"]),
    ("reisedauer_tage", "Wie viele Tage hast du Zeit? ⏱️", ["3-4 Tage", "Eine Woche", "10 Tage", "2 Wochen"]),
    ("stil", "Was für eine Tour schwebt dir vor? 🎯", ["Abgelegene Wildnis", "Hüttenwandern", "Küstentrek", "Alpin & Gipfel", "Wald & Mittelgebirge"]),
    ("schwierigkeit", "Wie anspruchsvoll darf es sein? 💪", ["Entspannt", "Mittel", "Sportlich", "Richtig hart"]),
    ("besondere_wuensche", "Noch besondere Wünsche? ✨", ["Nachtzug-Anreise", "Möglichst günstig", "Wenig Touristen", "Wasserzugang wichtig", "Nein, passt so"]),
]

# Keywords für Stil-Erkennung aus Freitext
_STYLE_KEYWORDS = {
    "wildnis": "Wildnis", "wild": "Wildnis", "abgelegen": "Wildnis", "einsam": "Wildnis",
    "hütte": "Hüttenwandern", "hütten": "Hüttenwandern", "einkehr": "Hüttenwandern",
    "küste": "Küste", "meer": "Küste", "strand": "Küste",
    "alpin": "Alpin", "gipfel": "Alpin", "hochgebirge": "Alpin", "berg": "Alpin",
    "wald": "Wald/Mittelgebirge", "mittelgebirge": "Wald/Mittelgebirge",
}

_DIFFICULTY_KEYWORDS = {
    "entspannt": "leicht", "leicht": "leicht", "gemütlich": "leicht", "einfach": "leicht",
    "mittel": "mittel", "moderat": "mittel",
    "sportlich": "schwer", "anspruchsvoll": "schwer", "schwer": "schwer",
    "hart": "schwer", "kraxeln": "schwer", "weglos": "schwer",
}

_DONE_TRIGGERS = {"los", "fertig", "starten", "reicht", "go", "start", "passt", "suchen", "ok", "ja"}


async def interview_step(state: InterviewState, user_message: str) -> InterviewState:
    """Führt einen Interview-Schritt durch. Rein regelbasiert, kein LLM."""
    state.messages.append({"role": "user", "text": user_message})
    state.turn += 1
    state.error = None

    lower = user_message.lower().strip()

    # User will starten?
    if lower in _DONE_TRIGGERS or (lower.startswith("nein") and state.turn > 1):
        state.is_complete = True
        return state

    # --- Kontext-basierte Extraktion: was war die letzte Frage? ---
    last_assistant = None
    for m in reversed(state.messages):
        if m["role"] == "assistant":
            last_assistant = m.get("text", "")
            break

    if last_assistant:
        la = last_assistant.lower()
        clean = user_message.strip().rstrip(".!?")
        # Startort: direkte Antwort = Stadtname
        if "startest du" in la and not state.extracted.get("startort"):
            if clean and len(clean) < 40 and not any(w in lower for w in ("woche", "tage", "juni", "juli")):
                state.extracted["startort"] = clean.title()
        # Zeitraum: direkte Antwort = Datum
        if "losgehen" in la and not state.extracted.get("reisezeitraum"):
            if clean:
                state.extracted["reisezeitraum"] = clean
        # Dauer: direkte Antwort = Tage
        if "zeit" in la and "tage" in la.lower() or "wie viele" in la:
            _match_option_answer(state, user_message)
        # Stil: direkte Antwort
        if "tour" in la and "vor" in la:
            for kw, val in _STYLE_KEYWORDS.items():
                if kw in lower:
                    state.extracted["stil"] = val
                    break
            else:
                if clean and len(clean) < 40:
                    state.extracted["stil"] = clean

    # --- Alles extrahieren was geht ---
    _extract_from_text(state, user_message)

    # --- Prüfen: genug Info? ---
    has_startort = bool(state.extracted.get("startort"))
    has_zeitraum = bool(state.extracted.get("reisezeitraum") or state.extracted.get("reisezeitraum_von"))
    has_dauer = bool(state.extracted.get("reisedauer_tage"))

    # Nach 3 Runden oder wenn Pflichtfelder da: auto-complete anbieten
    if has_startort and has_zeitraum and state.turn >= 2:
        state.is_complete = True
        return state

    # --- Nächste Frage finden die noch nicht beantwortet ist ---
    question, options = _next_question(state)

    if question:
        state.messages.append({"role": "assistant", "text": question, "options": options})
    else:
        # Alles beantwortet
        state.is_complete = True

    return state


def _extract_from_text(state: InterviewState, text: str) -> None:
    """Extrahiert alle erkennbaren Parameter aus dem Text."""
    lower = text.lower()

    # Nutze den vorhandenen intake_parser
    parsed = parse_freitext(text)
    if parsed.startort and not state.extracted.get("startort"):
        state.extracted["startort"] = parsed.startort
    if parsed.reisezeitraum_von and not state.extracted.get("reisezeitraum_von"):
        state.extracted["reisezeitraum_von"] = parsed.reisezeitraum_von.isoformat()
        state.extracted["reisezeitraum"] = text  # Roh-Text merken
    if parsed.reisezeitraum_bis and not state.extracted.get("reisezeitraum_bis"):
        state.extracted["reisezeitraum_bis"] = parsed.reisezeitraum_bis.isoformat()
    if parsed.reisedauer_tage and not state.extracted.get("reisedauer_tage"):
        state.extracted["reisedauer_tage"] = str(parsed.reisedauer_tage)

    # Stil aus Keywords
    if not state.extracted.get("stil"):
        for keyword, stil in _STYLE_KEYWORDS.items():
            if keyword in lower:
                state.extracted["stil"] = stil
                break

    # Schwierigkeit aus Keywords
    if not state.extracted.get("schwierigkeit"):
        for keyword, diff in _DIFFICULTY_KEYWORDS.items():
            if keyword in lower:
                state.extracted["schwierigkeit"] = diff
                break

    # Besondere Wünsche: Nachtzug, günstig etc.
    wuensche = []
    if "nachtzug" in lower or "nacht" in lower:
        wuensche.append("Nachtzug-Anreise")
    if "günstig" in lower or "billig" in lower or "preiswert" in lower:
        wuensche.append("Möglichst günstig")
    if "einsam" in lower or "wenig tourist" in lower or "abgelegen" in lower:
        wuensche.append("Wenig Touristen")
    if "wasser" in lower:
        wuensche.append("Wasserzugang wichtig")
    if wuensche:
        existing = state.extracted.get("besondere_wuensche", "")
        all_w = ([existing] if existing else []) + wuensche
        state.extracted["besondere_wuensche"] = ", ".join(set(all_w))

    # Direkte Antworten auf Optionen (z.B. "Entspannt", "Eine Woche")
    _match_option_answer(state, text)


def _match_option_answer(state: InterviewState, text: str) -> None:
    """Matcht direkte Antworten auf vorher gestellte Optionen."""
    lower = text.lower().strip()

    # Dauer-Antworten
    dauer_map = {"3-4 tage": "4", "eine woche": "7", "10 tage": "10", "2 wochen": "14", "wochenende": "3"}
    for key, val in dauer_map.items():
        if key in lower:
            state.extracted["reisedauer_tage"] = val
            return

    # Schwierigkeits-Antworten
    diff_map = {"entspannt": "leicht", "mittel": "mittel", "sportlich": "schwer", "richtig hart": "schwer"}
    for key, val in diff_map.items():
        if key in lower:
            state.extracted["schwierigkeit"] = val
            return

    # Stil-Antworten
    for key, val in _STYLE_KEYWORDS.items():
        if key in lower:
            state.extracted["stil"] = val
            return


def _next_question(state: InterviewState) -> tuple[str, list[str]]:
    """Findet die nächste Frage die noch nicht beantwortet ist."""
    known = state.extracted

    for field_name, question, options in _QUESTION_POOL:
        # Spezialfall: reisezeitraum wird durch reisezeitraum_von abgedeckt
        if field_name == "reisezeitraum" and (known.get("reisezeitraum") or known.get("reisezeitraum_von")):
            continue
        if field_name in known and known[field_name]:
            continue
        return question, options

    return "", []
