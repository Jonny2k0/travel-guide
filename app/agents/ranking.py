"""RankingAgent – Agentenergebnisse zusammenführen und Top-3 erstellen.

Verantwortung:
  - alle Agentenergebnisse zusammenführen
  - TravelProposals bauen
  - Verwerfungsregeln anwenden
  - Top-3 plus weitere Optionen erstellen
  - reizvolle Außenseiter optional markieren

Verwerfungsregeln (04_planning_and_ranking_logic.md):
  - Buchbarkeitsstatus = nein → verwerfen
  - Saison-Fit klar schlecht (< 0.2) → verwerfen
  - Rückreise praktisch nicht belastbar → verwerfen

Bewertungsfaktoren (01_product_requirements.md):
  Hoch: Saison-Eignung, reale Anreise, Robustheit, Reisefenster-Qualität
  Mittel: Preis, Abgeschiedenheit, Wasserzugang
"""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.models.schemas import (
    AgentContext,
    BookingAssessment,
    BookingStatus,
    RankedProposal,
    SeasonAssessment,
    TransportOption,
    TravelProposal,
)


# Schwellenwerte für Verwerfung
_MIN_SAISON_EIGNUNG = 0.2


class RankingAgent(BaseAgent):

    name = "RankingAgent"

    async def run(self, context: AgentContext) -> AgentContext:
        # Lookup-Dicts für schnellen Zugriff
        season_map: dict[str, SeasonAssessment] = {
            s.region: s for s in context.season_assessments
        }
        booking_map: dict[str, BookingAssessment] = {
            b.region: b for b in context.booking_assessments
        }

        proposals: list[tuple[float, TravelProposal, list[str]]] = []

        # Discard-Liste aus vorheriger Iteration
        discarded_names: set[str] = set()
        if context.discarded_proposals and context.iteration > 0:
            # Ränge → Regionsnamen auflösen (aus vorherigen ranked_proposals)
            for rp in context.ranked_proposals:
                if rp.rang in context.discarded_proposals:
                    discarded_names.add(rp.vorschlag.region.name)

        for region in context.region_candidates:
            name = region.name

            # Vom Nutzer verworfene Regionen überspringen
            if name in discarded_names:
                continue

            saison = season_map.get(name)
            booking = booking_map.get(name)
            transport = context.transport_options.get(name, [])

            # --- Verwerfungsregeln ---
            verwerfung = self._check_verwerfung(saison, booking)
            if verwerfung:
                continue

            # --- TravelProposal zusammenbauen ---
            vor_und_nachteile = self._generate_pros_cons(saison, booking, transport)

            proposal = TravelProposal(
                titel=f"Trekking {region.name} ({region.land})",
                region=region,
                saison=saison or SeasonAssessment(
                    region=name,
                    zeitraum_von=context.session_request.reisezeitraum_von,
                    zeitraum_bis=context.session_request.reisezeitraum_bis or context.session_request.reisezeitraum_von,
                    eignung=0.5,
                    warum_jetzt="Keine Saisondaten",
                    warum_nicht_jetzt="Keine Saisondaten",
                ),
                transport_optionen=transport,
                buchbarkeit=booking,
                reisedauer_tage=context.session_request.reisedauer_tage,
                vor_und_nachteile=vor_und_nachteile,
            )

            score = self._calculate_score(saison, booking, transport)

            # Bonus für vom Nutzer behaltene Vorschläge
            if context.kept_proposals and context.iteration > 0:
                kept_names = set()
                for rp in context.ranked_proposals:
                    if rp.rang in context.kept_proposals:
                        kept_names.add(rp.vorschlag.region.name)
                if name in kept_names:
                    score += 2.0

            proposals.append((score, proposal, vor_und_nachteile))

        # --- Ranking ---
        proposals.sort(key=lambda x: x[0], reverse=True)

        ranked: list[RankedProposal] = []
        for i, (score, proposal, _) in enumerate(proposals):
            ranked.append(RankedProposal(
                rang=i + 1,
                vorschlag=proposal,
                punktzahl=round(score, 2),
                begruendung=self._ranking_reason(i, proposal),
                aussenseiter=i >= 3,  # Ab Rang 4 = Außenseiter
            ))

        context.ranked_proposals = ranked
        return context

    # ------------------------------------------------------------------
    # Verwerfungsregeln
    # ------------------------------------------------------------------

    def _check_verwerfung(
        self,
        saison: SeasonAssessment | None,
        booking: BookingAssessment | None,
    ) -> str | None:
        """Gibt den Verwerfungsgrund zurück oder None."""
        if booking and booking.status == BookingStatus.NEIN:
            return f"Buchbarkeit = nein: {booking.begruendung}"
        if saison and saison.eignung < _MIN_SAISON_EIGNUNG:
            return f"Saison-Eignung zu niedrig ({saison.eignung})"
        if booking and not booking.rueckreise_robust and not booking.hinreise_robust:
            return "Weder Hin- noch Rückreise robust"
        return None

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------

    def _calculate_score(
        self,
        saison: SeasonAssessment | None,
        booking: BookingAssessment | None,
        transport: list[TransportOption],
    ) -> float:
        """Mehrkriterieller Score (0-10)."""
        score = 0.0

        # Saison-Eignung (Gewicht: 3)
        if saison:
            score += saison.eignung * 3.0

        # Buchbarkeit (Gewicht: 3)
        if booking:
            if booking.status == BookingStatus.JA:
                score += 3.0
            elif booking.status == BookingStatus.UNSICHER:
                score += 1.5

        # Transport-Qualität (Gewicht: 2)
        if transport:
            hin = [o for o in transport if o.hinreise]
            # Kürzeste Hinreise bevorzugen
            if hin:
                min_dauer = min((o.dauer_stunden for o in hin if o.dauer_stunden), default=24)
                # < 8h = 2.0, 8-16h = 1.5, 16-24h = 1.0, > 24h = 0.5
                if min_dauer < 8:
                    score += 2.0
                elif min_dauer < 16:
                    score += 1.5
                elif min_dauer < 24:
                    score += 1.0
                else:
                    score += 0.5

        # Robustheit-Bonus (Gewicht: 2)
        if booking:
            if booking.hinreise_robust:
                score += 1.0
            if booking.rueckreise_robust:
                score += 1.0

        return score

    # ------------------------------------------------------------------
    # Textgenerierung
    # ------------------------------------------------------------------

    def _generate_pros_cons(
        self,
        saison: SeasonAssessment | None,
        booking: BookingAssessment | None,
        transport: list[TransportOption],
    ) -> list[str]:
        items: list[str] = []

        if saison:
            if saison.eignung >= 0.8:
                items.append("+ Optimale Saison")
            elif saison.eignung >= 0.5:
                items.append("~ Akzeptable Saison")
            else:
                items.append("- Ungünstige Saison")

        if booking:
            if booking.status == BookingStatus.JA:
                items.append("+ Robuste Anreise")
            elif booking.status == BookingStatus.UNSICHER:
                items.append("~ Anreise unsicher")

            if booking.hinreise_robust and booking.rueckreise_robust:
                items.append("+ Hin- und Rückreise abgesichert")
            elif not booking.rueckreise_robust:
                items.append("- Rückreise fragil")

        if transport:
            hin = [o for o in transport if o.hinreise]
            if hin:
                min_dauer = min((o.dauer_stunden for o in hin if o.dauer_stunden), default=None)
                if min_dauer and min_dauer <= 8:
                    items.append("+ Kurze Anreise")
                elif min_dauer and min_dauer > 24:
                    items.append("- Sehr lange Anreise")

            nachtzug = any("nachtzug" in o.typ.lower() for o in hin)
            if nachtzug:
                items.append("+ Nachtzug-Option verfügbar")

        return items

    def _ranking_reason(self, index: int, proposal: TravelProposal) -> str:
        if index == 0:
            return (
                f"Bester Gesamtscore — {proposal.region.name} bietet "
                f"die beste Kombination aus Saison, Erreichbarkeit und Robustheit."
            )
        if index < 3:
            return (
                f"Top-{index + 1} — {proposal.region.name}: "
                f"starke Alternative mit eigenem Charakter."
            )
        return (
            f"Weitere Option — {proposal.region.name}: "
            f"interessant als Kontrast oder bei geänderten Präferenzen."
        )
