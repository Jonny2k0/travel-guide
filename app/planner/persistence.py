"""Session-Log speichern als JSON (Source-of-Truth) + Markdown (lesbar).

Pure function ``render_session_markdown`` + async ``save_session``. Der
Markdown-Renderer ist absichtlich abgekoppelt von Storage, damit er ohne
File-I/O testbar ist.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from app.models.schemas import (
    BookingStatus,
    RankedProposal,
    RegionCandidate,
    SessionLog,
    SessionRequest,
    UserPreferences,
)

if TYPE_CHECKING:
    from app.storage.base import StorageBackend


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_session_log(
    session: SessionRequest,
    candidates: list[RegionCandidate],
    ranked: list[RankedProposal],
    preferences: UserPreferences | None,
) -> SessionLog:
    """SessionLog aus den Plan-Ergebnissen bauen. Keine Seiteneffekte."""
    ranked_names = {r.vorschlag.region.name for r in ranked}
    rejected_names = [c.name for c in candidates if c.name not in ranked_names]

    lernpunkte: list[str] = []
    if preferences and preferences.lernvorschlaege:
        lernpunkte.extend(preferences.lernvorschlaege)

    return SessionLog(
        datum=date.today(),
        request=session,
        ergebnisse=ranked,
        verworfene=rejected_names,
        lernpunkte=lernpunkte,
    )


def render_session_markdown(log: SessionLog) -> str:
    """SessionLog als menschenlesbares Markdown — pure function."""
    lines: list[str] = []
    lines.append(f"# Session {log.datum.isoformat()}")
    lines.append("")

    # Anfrage
    lines.append("## Anfrage")
    lines.append(f"- **Startort:** {log.request.startort}")
    if log.request.reisezeitraum_von:
        lines.append(f"- **Zeitraum:** {log.request.reisezeitraum_von}")
    if log.request.reisedauer_tage:
        lines.append(f"- **Dauer:** {log.request.reisedauer_tage} Tage")
    if log.request.freitext:
        lines.append(f"- **Freitext:** {log.request.freitext}")
    lines.append("")

    # Top-3
    top3 = [r for r in log.ergebnisse if r.rang <= 3]
    if top3:
        lines.append("## Top-Vorschläge")
        for r in top3:
            p = r.vorschlag
            lines.append(f"### {r.rang}. {p.titel}")
            status = p.buchbarkeit.status.value if p.buchbarkeit else "?"
            lines.append(f"**Score:** {r.punktzahl} | **Buchbarkeit:** {status}")
            lines.append(f"**Saison:** {p.saison.warum_jetzt}")
            if p.vor_und_nachteile:
                lines.append("**Vor-/Nachteile:**")
                for vn in p.vor_und_nachteile:
                    lines.append(f"  - {vn}")
            lines.append(f"*{r.begruendung}*")
            lines.append("")

    # Weitere
    weitere = [r for r in log.ergebnisse if r.rang > 3]
    if weitere:
        lines.append("## Weitere Optionen")
        for r in weitere:
            lines.append(
                f"- **{r.rang}. {r.vorschlag.titel}** (Score: {r.punktzahl})"
            )
        lines.append("")

    # Verworfene
    if log.verworfene:
        lines.append("## Verworfene Kandidaten")
        for v in log.verworfene:
            lines.append(f"- {v}")
        lines.append("")

    # Lernpunkte
    if log.lernpunkte:
        lines.append("## Lernpunkte")
        for lp in log.lernpunkte:
            lines.append(f"- {lp}")
        lines.append("")

    return "\n".join(lines)


async def save_session(
    storage: StorageBackend | None,
    session_id: str,
    log: SessionLog,
    extra: dict | None = None,
) -> None:
    """Session als JSON + Markdown ins Storage schreiben.

    ``extra`` wird in die JSON gemischt — z.B. ``raw_input`` für Re-Runs,
    ``ranked_proposals`` (Top-Level) für Frontend-Lesezugriff, ``iteration``
    für Verfeinerungs-Zählung.
    """
    if not storage:
        return
    data = log.model_dump(mode="json")
    if extra:
        data.update(extra)
    await storage.write_json("sessions", session_id, data)
    await storage.write_markdown("sessions", session_id, render_session_markdown(log))


# Kleine Helper — keep away from storage concerns, so unit-tests don't need FS.


def _format_verdict_for_booking(status: BookingStatus) -> str:
    return {
        BookingStatus.JA: "Robust",
        BookingStatus.UNSICHER: "Unsicher",
        BookingStatus.NEIN: "Nicht buchbar",
    }[status]
