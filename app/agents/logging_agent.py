"""LoggingAgent – Session-Ergebnisse dokumentieren.

Verantwortung:
  - Session-Ergebnisse dokumentieren
  - verdichtete Lernpunkte speichern
  - verworfene Kandidaten protokollieren
  - Markdown-Zusammenfassungen erzeugen

Speicherorte (03_storage_and_memory_design.md):
  - data/sessions/<datum>_session.md + .json
  - data/logs/decision_log.md
"""

from __future__ import annotations

from datetime import date

from app.agents.base import BaseAgent
from app.models.schemas import AgentContext, BookingStatus, SessionLog


class LoggingAgent(BaseAgent):

    name = "LoggingAgent"

    async def run(self, context: AgentContext) -> AgentContext:
        req = context.session_request
        if not req:
            return context

        # --- Verworfene Kandidaten sammeln ---
        verworfene = self._collect_rejected(context)

        # --- Lernpunkte verdichten ---
        lernpunkte = self._extract_learnings(context)

        # --- SessionLog bauen ---
        session_log = SessionLog(
            datum=date.today(),
            request=req,
            ergebnisse=context.ranked_proposals,
            verworfene=verworfene,
            lernpunkte=lernpunkte,
        )
        context.session_log = session_log

        # --- Speichern ---
        if context.storage:
            session_id = context.session_id

            # JSON (Source-of-Truth)
            await context.storage.write_json(
                "sessions", session_id,
                session_log.model_dump(mode="json"),
            )

            # Markdown (menschenlesbar)
            markdown = self._render_markdown(context, session_log)
            await context.storage.write_markdown("sessions", session_id, markdown)

        return context

    # ------------------------------------------------------------------
    # Verworfene Kandidaten
    # ------------------------------------------------------------------

    def _collect_rejected(self, context: AgentContext) -> list[str]:
        """Sammelt Regionen, die im Ranking verworfen wurden."""
        ranked_regions = {r.vorschlag.region.name for r in context.ranked_proposals}
        all_regions = {r.name for r in context.region_candidates}
        rejected = all_regions - ranked_regions

        reasons: list[str] = []
        for name in sorted(rejected):
            # Grund aus Booking oder Season ableiten
            booking = next(
                (b for b in context.booking_assessments if b.region == name), None
            )
            season = next(
                (s for s in context.season_assessments if s.region == name), None
            )
            reason_parts = []
            if booking and booking.status == BookingStatus.NEIN:
                reason_parts.append(f"Buchbarkeit: {booking.begruendung}")
            if season and season.eignung < 0.2:
                reason_parts.append(f"Saison-Eignung: {season.eignung}")
            reason = "; ".join(reason_parts) if reason_parts else "Score zu niedrig"
            reasons.append(f"{name}: {reason}")

        return reasons

    # ------------------------------------------------------------------
    # Lernpunkte
    # ------------------------------------------------------------------

    def _extract_learnings(self, context: AgentContext) -> list[str]:
        """Verdichtet Erkenntnisse aus der Session."""
        learnings: list[str] = []

        if context.preferences and context.preferences.lernvorschlaege:
            learnings.extend(context.preferences.lernvorschlaege)

        # Saison-Beobachtungen
        good_seasons = [
            s.region for s in context.season_assessments if s.eignung >= 0.8
        ]
        if good_seasons:
            learnings.append(
                f"Optimale Saison für: {', '.join(good_seasons)}"
            )

        bad_seasons = [
            s.region for s in context.season_assessments if s.eignung < 0.3
        ]
        if bad_seasons:
            learnings.append(
                f"Ungünstige Saison für: {', '.join(bad_seasons)}"
            )

        return learnings

    # ------------------------------------------------------------------
    # Markdown-Generierung
    # ------------------------------------------------------------------

    def _render_markdown(self, context: AgentContext, log: SessionLog) -> str:
        """Rendert eine Session-Zusammenfassung als Markdown."""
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

        # Top 3
        lines.append("## Top-Vorschläge")
        top3 = [r for r in log.ergebnisse if r.rang <= 3]
        for r in top3:
            p = r.vorschlag
            lines.append(f"### {r.rang}. {p.titel}")
            lines.append(f"**Score:** {r.punktzahl} | **Buchbarkeit:** "
                         f"{p.buchbarkeit.status.value if p.buchbarkeit else '?'}")
            lines.append(f"**Saison:** {p.saison.warum_jetzt}")
            if p.vor_und_nachteile:
                lines.append("**Vor-/Nachteile:**")
                for vn in p.vor_und_nachteile:
                    lines.append(f"  - {vn}")
            lines.append(f"*{r.begruendung}*")
            lines.append("")

        # Weitere Optionen
        weitere = [r for r in log.ergebnisse if r.rang > 3]
        if weitere:
            lines.append("## Weitere Optionen")
            for r in weitere:
                lines.append(
                    f"- **{r.rang}. {r.vorschlag.titel}** "
                    f"(Score: {r.punktzahl})"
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
            for l in log.lernpunkte:
                lines.append(f"- {l}")
            lines.append("")

        return "\n".join(lines)
