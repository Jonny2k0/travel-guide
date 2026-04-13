"""Vorschläge bewerten und ranken als pure function.

Verwerfungsregeln (aus ``docs/context/04_planning_and_ranking_logic.md``):
  - Buchbarkeitsstatus = nein → verwerfen
  - Saison-Eignung < 0.2 → verwerfen
  - Weder Hin- noch Rückreise robust → verwerfen

Score-Gewichte (0-10 insgesamt):
  Saison    * 3.0
  Booking   + 3.0 (ja) / 1.5 (unsicher)
  Transport + bis zu 2.0 (nach Hinreisedauer)
  Robust    + 1.0 hin + 1.0 rück
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models.schemas import (
    BookingAssessment,
    BookingStatus,
    RankedProposal,
    RegionCandidate,
    SeasonAssessment,
    SessionRequest,
    TransportOption,
    TravelProposal,
)

_MIN_SAISON_EIGNUNG = 0.2
_KEPT_BONUS = 2.0


@dataclass(frozen=True)
class RefinementHints:
    """Hinweise aus vorheriger Iteration (Behalten/Verwerfen-Buttons)."""

    kept_region_names: frozenset[str] = frozenset()
    discarded_region_names: frozenset[str] = frozenset()


def rank_proposals(
    candidates: list[RegionCandidate],
    seasons: dict[str, SeasonAssessment],
    transports: dict[str, list[TransportOption]],
    bookings: dict[str, BookingAssessment],
    session: SessionRequest,
    refinement: RefinementHints | None = None,
) -> list[RankedProposal]:
    """Alle Daten zu TravelProposals zusammenführen, verwerfen, ranken.

    Pure function — gleiche Eingaben liefern gleiche Ausgaben.
    """
    refinement = refinement or RefinementHints()
    scored: list[tuple[float, TravelProposal]] = []

    for region in candidates:
        if region.name in refinement.discarded_region_names:
            continue

        saison = seasons.get(region.name)
        booking = bookings.get(region.name)
        transport = transports.get(region.name, [])

        if _should_discard(saison, booking):
            continue

        proposal = _build_proposal(region, saison, booking, transport, session)
        score = _calculate_score(saison, booking, transport)

        if region.name in refinement.kept_region_names:
            score += _KEPT_BONUS

        scored.append((score, proposal))

    scored.sort(key=lambda x: x[0], reverse=True)

    return [
        RankedProposal(
            rang=i + 1,
            vorschlag=proposal,
            punktzahl=round(score, 2),
            begruendung=_ranking_reason(i, proposal),
            aussenseiter=i >= 3,
        )
        for i, (score, proposal) in enumerate(scored)
    ]


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _should_discard(
    saison: SeasonAssessment | None, booking: BookingAssessment | None
) -> bool:
    if booking and booking.status == BookingStatus.NEIN:
        return True
    if saison and saison.eignung < _MIN_SAISON_EIGNUNG:
        return True
    if booking and not booking.rueckreise_robust and not booking.hinreise_robust:
        return True
    return False


def _calculate_score(
    saison: SeasonAssessment | None,
    booking: BookingAssessment | None,
    transport: list[TransportOption],
) -> float:
    score = 0.0

    if saison:
        score += saison.eignung * 3.0

    if booking:
        if booking.status == BookingStatus.JA:
            score += 3.0
        elif booking.status == BookingStatus.UNSICHER:
            score += 1.5

    hin = [o for o in transport if o.hinreise]
    if hin:
        durations = [o.dauer_stunden for o in hin if o.dauer_stunden is not None]
        min_dauer = min(durations, default=24)
        if min_dauer < 8:
            score += 2.0
        elif min_dauer < 16:
            score += 1.5
        elif min_dauer < 24:
            score += 1.0
        else:
            score += 0.5

    if booking:
        if booking.hinreise_robust:
            score += 1.0
        if booking.rueckreise_robust:
            score += 1.0

    return score


def _build_proposal(
    region: RegionCandidate,
    saison: SeasonAssessment | None,
    booking: BookingAssessment | None,
    transport: list[TransportOption],
    session: SessionRequest,
) -> TravelProposal:
    from datetime import date

    if saison is None:
        # Fallback — sollte selten sein, Planner garantiert normalerweise ein Assessment
        fallback_von = session.reisezeitraum_von or date.today()
        fallback_bis = session.reisezeitraum_bis or fallback_von
        saison = SeasonAssessment(
            region=region.name,
            zeitraum_von=fallback_von,
            zeitraum_bis=fallback_bis,
            eignung=0.5,
            warum_jetzt="Keine Saisondaten",
            warum_nicht_jetzt="Keine Saisondaten",
        )

    return TravelProposal(
        titel=f"Trekking {region.name} ({region.land})",
        region=region,
        saison=saison,
        transport_optionen=transport,
        buchbarkeit=booking,
        reisedauer_tage=session.reisedauer_tage,
        vor_und_nachteile=_pros_cons(saison, booking, transport),
    )


def _pros_cons(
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

    hin = [o for o in transport if o.hinreise]
    if hin:
        durations = [o.dauer_stunden for o in hin if o.dauer_stunden is not None]
        if durations:
            min_dauer = min(durations)
            if min_dauer <= 8:
                items.append("+ Kurze Anreise")
            elif min_dauer > 24:
                items.append("- Sehr lange Anreise")
        if any("nachtzug" in o.typ.lower() for o in hin):
            items.append("+ Nachtzug-Option verfügbar")

    return items


def _ranking_reason(index: int, proposal: TravelProposal) -> str:
    name = proposal.region.name
    if index == 0:
        return (
            f"Bester Gesamtscore — {name} bietet die beste Kombination "
            f"aus Saison, Erreichbarkeit und Robustheit."
        )
    if index < 3:
        return f"Top-{index + 1} — {name}: starke Alternative mit eigenem Charakter."
    return (
        f"Weitere Option — {name}: interessant als Kontrast oder bei geänderten Präferenzen."
    )
