"""Unit-Tests für die pure ranking function."""

from __future__ import annotations

from datetime import date

import pytest

from app.models.schemas import (
    BookingAssessment,
    BookingStatus,
    RegionCandidate,
    SeasonAssessment,
    SessionRequest,
    TransportOption,
)
from app.planner.ranking import RefinementHints, rank_proposals


def _region(name: str, land: str = "DE") -> RegionCandidate:
    return RegionCandidate(
        name=name,
        land=land,
        beschreibung="",
        tourcharakter="",
    )


def _season(name: str, eignung: float) -> SeasonAssessment:
    return SeasonAssessment(
        region=name,
        zeitraum_von=date(2026, 7, 1),
        zeitraum_bis=date(2026, 7, 10),
        eignung=eignung,
        warum_jetzt="",
        warum_nicht_jetzt="",
    )


def _booking(
    name: str,
    status: BookingStatus = BookingStatus.JA,
    *,
    hin: bool = True,
    rueck: bool = True,
) -> BookingAssessment:
    return BookingAssessment(
        region=name,
        status=status,
        begruendung="",
        hinreise_robust=hin,
        rueckreise_robust=rueck,
    )


def _transport(dauer: float = 6.0) -> list[TransportOption]:
    return [
        TransportOption(
            typ="IC",
            route="A → B",
            dauer_stunden=dauer,
            umstiege=1,
            alternative_am_selben_tag=True,
            hinreise=True,
        ),
        TransportOption(
            typ="IC",
            route="B → A",
            dauer_stunden=dauer,
            umstiege=1,
            alternative_am_selben_tag=True,
            hinreise=False,
        ),
    ]


@pytest.fixture
def session() -> SessionRequest:
    return SessionRequest(
        startort="Berlin",
        reisezeitraum_von=date(2026, 7, 1),
        reisezeitraum_bis=date(2026, 7, 10),
        reisedauer_tage=10,
    )


class TestDiscardRules:
    def test_booking_nein_discarded(self, session):
        candidates = [_region("A"), _region("B")]
        seasons = {"A": _season("A", 0.9), "B": _season("B", 0.9)}
        transports = {"A": _transport(), "B": _transport()}
        bookings = {
            "A": _booking("A", BookingStatus.JA),
            "B": _booking("B", BookingStatus.NEIN),
        }

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        assert [r.vorschlag.region.name for r in ranked] == ["A"]

    def test_low_season_discarded(self, session):
        candidates = [_region("A"), _region("B")]
        seasons = {"A": _season("A", 0.9), "B": _season("B", 0.1)}
        transports = {"A": _transport(), "B": _transport()}
        bookings = {"A": _booking("A"), "B": _booking("B")}

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        assert [r.vorschlag.region.name for r in ranked] == ["A"]

    def test_no_robust_direction_discarded(self, session):
        candidates = [_region("A")]
        seasons = {"A": _season("A", 0.9)}
        transports = {"A": _transport()}
        bookings = {
            "A": _booking(
                "A", BookingStatus.UNSICHER, hin=False, rueck=False
            )
        }

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        assert ranked == []


class TestScoring:
    def test_higher_season_ranks_higher(self, session):
        candidates = [_region("A"), _region("B")]
        seasons = {"A": _season("A", 0.5), "B": _season("B", 1.0)}
        transports = {"A": _transport(), "B": _transport()}
        bookings = {"A": _booking("A"), "B": _booking("B")}

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        assert ranked[0].vorschlag.region.name == "B"
        assert ranked[1].vorschlag.region.name == "A"
        assert ranked[0].punktzahl > ranked[1].punktzahl

    def test_shorter_transport_ranks_higher(self, session):
        candidates = [_region("Fern"), _region("Nah")]
        seasons = {"Fern": _season("Fern", 1.0), "Nah": _season("Nah", 1.0)}
        transports = {"Fern": _transport(dauer=30.0), "Nah": _transport(dauer=4.0)}
        bookings = {"Fern": _booking("Fern"), "Nah": _booking("Nah")}

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        assert ranked[0].vorschlag.region.name == "Nah"

    def test_unsicher_booking_scores_lower_than_ja(self, session):
        candidates = [_region("Sicher"), _region("Unsicher")]
        seasons = {
            "Sicher": _season("Sicher", 1.0),
            "Unsicher": _season("Unsicher", 1.0),
        }
        transports = {"Sicher": _transport(), "Unsicher": _transport()}
        bookings = {
            "Sicher": _booking("Sicher", BookingStatus.JA),
            "Unsicher": _booking("Unsicher", BookingStatus.UNSICHER),
        }

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        assert ranked[0].vorschlag.region.name == "Sicher"
        assert ranked[0].punktzahl > ranked[1].punktzahl


class TestRankingMetadata:
    def test_ranks_are_1_indexed(self, session):
        candidates = [_region(n) for n in "ABCDE"]
        seasons = {n: _season(n, 0.9) for n in "ABCDE"}
        transports = {n: _transport() for n in "ABCDE"}
        bookings = {n: _booking(n) for n in "ABCDE"}

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        assert [r.rang for r in ranked] == [1, 2, 3, 4, 5]

    def test_aussenseiter_from_rank_4(self, session):
        candidates = [_region(n) for n in "ABCDE"]
        seasons = {n: _season(n, 0.9) for n in "ABCDE"}
        transports = {n: _transport() for n in "ABCDE"}
        bookings = {n: _booking(n) for n in "ABCDE"}

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        assert [r.aussenseiter for r in ranked] == [False, False, False, True, True]


class TestRefinement:
    def test_discarded_region_excluded(self, session):
        candidates = [_region("A"), _region("B")]
        seasons = {"A": _season("A", 0.9), "B": _season("B", 0.9)}
        transports = {"A": _transport(), "B": _transport()}
        bookings = {"A": _booking("A"), "B": _booking("B")}
        refinement = RefinementHints(discarded_region_names=frozenset({"A"}))

        ranked = rank_proposals(
            candidates, seasons, transports, bookings, session, refinement
        )
        assert [r.vorschlag.region.name for r in ranked] == ["B"]

    def test_kept_region_gets_bonus(self, session):
        # A würde normalerweise schlechter ranken wegen niedrigerer Saison,
        # aber kept-Bonus zieht sie nach oben
        candidates = [_region("A"), _region("B")]
        seasons = {"A": _season("A", 0.5), "B": _season("B", 1.0)}
        transports = {"A": _transport(), "B": _transport()}
        bookings = {"A": _booking("A"), "B": _booking("B")}
        refinement = RefinementHints(kept_region_names=frozenset({"A"}))

        ranked = rank_proposals(
            candidates, seasons, transports, bookings, session, refinement
        )
        assert ranked[0].vorschlag.region.name == "A"


class TestProposalShape:
    def test_proposal_title_contains_region_and_land(self, session):
        candidates = [_region("Lofoten", "Norwegen")]
        seasons = {"Lofoten": _season("Lofoten", 0.9)}
        transports = {"Lofoten": _transport()}
        bookings = {"Lofoten": _booking("Lofoten")}

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        assert "Lofoten" in ranked[0].vorschlag.titel
        assert "Norwegen" in ranked[0].vorschlag.titel

    def test_pros_cons_include_season_verdict(self, session):
        candidates = [_region("A")]
        seasons = {"A": _season("A", 0.95)}
        transports = {"A": _transport()}
        bookings = {"A": _booking("A")}

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        pros = ranked[0].vorschlag.vor_und_nachteile
        assert any("Optimale Saison" in p for p in pros)

    def test_pros_cons_include_transport_verdict(self, session):
        candidates = [_region("A")]
        seasons = {"A": _season("A", 0.9)}
        transports = {"A": _transport(dauer=4.0)}
        bookings = {"A": _booking("A")}

        ranked = rank_proposals(candidates, seasons, transports, bookings, session)
        pros = ranked[0].vorschlag.vor_und_nachteile
        assert any("Kurze Anreise" in p for p in pros)
