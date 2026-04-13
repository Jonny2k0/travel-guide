"""Unit-Tests für persistence.py — pure Builder + Markdown-Renderer."""

from __future__ import annotations

from datetime import date

import pytest

from app.models.schemas import (
    BookingAssessment,
    BookingStatus,
    PreferenceRule,
    RankedProposal,
    RegionCandidate,
    SeasonAssessment,
    SessionRequest,
    TransportOption,
    TravelProposal,
    UserPreferences,
)
from app.planner.persistence import (
    build_session_log,
    render_session_markdown,
    save_session,
)


def _region(name: str) -> RegionCandidate:
    return RegionCandidate(name=name, land="X", beschreibung="", tourcharakter="")


def _season(name: str, eignung: float = 0.9) -> SeasonAssessment:
    return SeasonAssessment(
        region=name,
        zeitraum_von=date(2026, 7, 1),
        zeitraum_bis=date(2026, 7, 10),
        eignung=eignung,
        warum_jetzt="Beste Saison",
        warum_nicht_jetzt="",
    )


def _proposal(name: str, rang: int) -> RankedProposal:
    region = _region(name)
    return RankedProposal(
        rang=rang,
        vorschlag=TravelProposal(
            titel=f"Trekking {name}",
            region=region,
            saison=_season(name),
            buchbarkeit=BookingAssessment(
                region=name,
                status=BookingStatus.JA,
                begruendung="robust",
                hinreise_robust=True,
                rueckreise_robust=True,
            ),
            vor_und_nachteile=["+ Optimale Saison"],
        ),
        punktzahl=8.0,
        begruendung=f"Top-{rang}",
    )


@pytest.fixture
def session() -> SessionRequest:
    return SessionRequest(
        startort="Berlin",
        reisezeitraum_von=date(2026, 7, 1),
        reisezeitraum_bis=date(2026, 7, 10),
        reisedauer_tage=10,
        freitext="Alpen",
    )


class TestBuildSessionLog:
    def test_rejected_candidates_collected(self, session):
        candidates = [_region("A"), _region("B"), _region("C")]
        ranked = [_proposal("A", 1), _proposal("B", 2)]
        log = build_session_log(session, candidates, ranked, None)
        assert "C" in log.verworfene

    def test_no_rejected_when_all_ranked(self, session):
        candidates = [_region("A")]
        ranked = [_proposal("A", 1)]
        log = build_session_log(session, candidates, ranked, None)
        assert log.verworfene == []

    def test_lernvorschlaege_flow_into_lernpunkte(self, session):
        prefs = UserPreferences(
            dauerhafte_regeln=[],
            session_wuensche={},
            lernvorschlaege=["Vorschlag 1"],
        )
        log = build_session_log(session, [], [], prefs)
        assert "Vorschlag 1" in log.lernpunkte

    def test_request_preserved(self, session):
        log = build_session_log(session, [], [], None)
        assert log.request.startort == "Berlin"


class TestRenderSessionMarkdown:
    def test_contains_basic_sections(self, session):
        log = build_session_log(
            session, [_region("A")], [_proposal("A", 1)], None
        )
        md = render_session_markdown(log)
        assert "# Session" in md
        assert "## Anfrage" in md
        assert "## Top-Vorschläge" in md
        assert "Berlin" in md
        assert "Trekking A" in md

    def test_top3_section_only_if_top3_exists(self, session):
        log = build_session_log(session, [], [], None)
        md = render_session_markdown(log)
        assert "## Top-Vorschläge" not in md

    def test_further_options_section(self, session):
        ranked = [_proposal("A", 1), _proposal("B", 4)]
        log = build_session_log(session, [_region("A"), _region("B")], ranked, None)
        md = render_session_markdown(log)
        assert "## Weitere Optionen" in md
        assert "Trekking B" in md

    def test_verworfene_section(self, session):
        candidates = [_region("A"), _region("Discarded")]
        ranked = [_proposal("A", 1)]
        log = build_session_log(session, candidates, ranked, None)
        md = render_session_markdown(log)
        assert "## Verworfene Kandidaten" in md
        assert "Discarded" in md

    def test_lernpunkte_section(self, session):
        prefs = UserPreferences(lernvorschlaege=["Lerne X"])
        log = build_session_log(session, [], [], prefs)
        md = render_session_markdown(log)
        assert "## Lernpunkte" in md
        assert "Lerne X" in md


class TestSaveSession:
    async def test_writes_json_and_markdown(self, session, fake_storage):
        log = build_session_log(session, [_region("A")], [_proposal("A", 1)], None)
        await save_session(fake_storage, "sess-1", log)
        # JSON
        data = await fake_storage.read_json("sessions", "sess-1")
        assert data is not None
        assert data["request"]["startort"] == "Berlin"
        # Markdown
        md = await fake_storage.read_markdown("sessions", "sess-1")
        assert md is not None
        assert "# Session" in md

    async def test_no_storage_is_noop(self, session):
        log = build_session_log(session, [], [], None)
        # Darf nicht crashen
        await save_session(None, "sess", log)
