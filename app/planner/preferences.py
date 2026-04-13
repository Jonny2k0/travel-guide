"""Nutzerpräferenzen laden und mit Session-Wünschen kombinieren.

Reine File-I/O plus zwei pure-function-Helfer (``extract_session_wishes``,
``generate_learning_suggestions``), die ohne Storage unit-testbar sind.

Grundregel: Keine stillen Profiländerungen — ``lernvorschlaege`` sind
Vorschläge, keine Änderungen. Die Übernahme ins Profil erfolgt explizit
über den Profile-Endpunkt.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.models.schemas import PreferenceRule, SessionRequest, UserPreferences

if TYPE_CHECKING:
    from app.storage.base import StorageBackend


async def load_preferences(
    storage: StorageBackend | None, session: SessionRequest | None
) -> UserPreferences:
    """Dauerpräferenzen aus Storage laden + Session-Wünsche mergen."""
    dauerhafte = await _load_rules(storage)
    wuensche = extract_session_wishes(session)
    lernvorschlaege = generate_learning_suggestions(dauerhafte, wuensche)
    return UserPreferences(
        dauerhafte_regeln=dauerhafte,
        session_wuensche=wuensche,
        lernvorschlaege=lernvorschlaege,
    )


def extract_session_wishes(session: SessionRequest | None) -> dict[str, str]:
    """Session-Wünsche als flaches Dict — ohne Storage, ohne Seiteneffekte."""
    if session is None:
        return {}
    wuensche: dict[str, str] = {}
    if session.freitext:
        wuensche["freitext"] = session.freitext
    if session.modus:
        wuensche["modus"] = session.modus.value
    if session.reisedauer_tage:
        wuensche["reisedauer"] = f"{session.reisedauer_tage} Tage"
    wuensche.update(session.extras)
    return wuensche


def generate_learning_suggestions(
    rules: list[PreferenceRule], wishes: dict[str, str]
) -> list[str]:
    """Heuristische Vorschläge — keine stillen Profiländerungen."""
    suggestions: list[str] = []
    regel_texte = {r.regel.lower() for r in rules}

    dauer_str = wishes.get("reisedauer", "")
    if dauer_str:
        try:
            tage = int(dauer_str.split()[0])
        except (ValueError, IndexError):
            return suggestions
        if tage >= 7 and not any("lang" in r for r in regel_texte):
            suggestions.append(
                "Du planst eine Tour von mindestens einer Woche — "
                "soll ich mir merken, dass du längere Touren bevorzugst?"
            )
    return suggestions


async def _load_rules(storage: StorageBackend | None) -> list[PreferenceRule]:
    if not storage:
        return []
    data = await storage.read_json("profile", "user_profile")
    if not data or "dauerhafte_regeln" not in data:
        return []
    return [PreferenceRule.model_validate(r) for r in data["dauerhafte_regeln"]]
