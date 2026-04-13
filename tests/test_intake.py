"""Tests für den IntakeAgent und den Freitext-Parser."""

from datetime import date

from app.agents.intake import IntakeAgent
from app.agents.intake_parser import parse_freitext
from app.models.schemas import AgentContext


# ------------------------------------------------------------------
# Parser-Tests
# ------------------------------------------------------------------


class TestParseFreitext:

    def test_extract_startort_ab(self):
        result = parse_freitext("Wandern ab Oldenburg")
        assert result.startort == "Oldenburg"

    def test_extract_startort_von(self):
        result = parse_freitext("von Berlin aus wandern")
        assert result.startort == "Berlin"

    def test_extract_dauer_tage(self):
        result = parse_freitext("5 Tage wandern")
        assert result.reisedauer_tage == 5

    def test_extract_dauer_woche(self):
        result = parse_freitext("eine Woche unterwegs")
        assert result.reisedauer_tage == 7

    def test_extract_dauer_wochen(self):
        result = parse_freitext("2 Wochen Trekking")
        assert result.reisedauer_tage == 14

    def test_extract_relative_zeit_ende(self):
        result = parse_freitext("Ende Juni wandern")
        assert result.reisezeitraum_von is not None
        assert result.reisezeitraum_von.month == 6
        assert result.reisezeitraum_von.day == 25

    def test_extract_relative_zeit_anfang(self):
        result = parse_freitext("Anfang August los")
        assert result.reisezeitraum_von is not None
        assert result.reisezeitraum_von.month == 8
        assert result.reisezeitraum_von.day == 5

    def test_extract_combined(self):
        result = parse_freitext("Wandern ab Oldenburg, Ende Juni, 5 Tage")
        assert result.startort == "Oldenburg"
        assert result.reisedauer_tage == 5
        assert result.reisezeitraum_von is not None
        assert result.reisezeitraum_von.month == 6

    def test_no_match_returns_none(self):
        result = parse_freitext("irgendwas ohne relevante Infos")
        assert result.startort is None
        assert result.reisedauer_tage is None
        assert result.reisezeitraum_von is None

    def test_dauer_fills_end_date(self):
        result = parse_freitext("Anfang August, 5 Tage")
        assert result.reisezeitraum_von is not None
        assert result.reisezeitraum_bis is not None
        diff = (result.reisezeitraum_bis - result.reisezeitraum_von).days
        assert diff == 5


# ------------------------------------------------------------------
# IntakeAgent-Tests
# ------------------------------------------------------------------


class TestIntakeAgent:

    async def test_complete_input_creates_session_request(self):
        agent = IntakeAgent()
        context = AgentContext(
            raw_input={
                "freitext": "Wandern ab Oldenburg, Ende Juni, 5 Tage",
                "modus": "planung",
            }
        )

        result = await agent.run(context)

        assert result.session_request is not None
        assert result.session_request.startort == "Oldenburg"
        assert result.session_request.reisedauer_tage == 5
        assert not result.follow_up_questions

    async def test_missing_startort_generates_question(self):
        agent = IntakeAgent()
        context = AgentContext(
            raw_input={"freitext": "Ende Juni, 5 Tage", "modus": "planung"}
        )

        result = await agent.run(context)

        assert result.session_request is None
        assert any("Reise" in q for q in result.follow_up_questions)

    async def test_missing_zeitraum_generates_question(self):
        agent = IntakeAgent()
        context = AgentContext(
            raw_input={"freitext": "ab Oldenburg, 5 Tage", "modus": "planung"}
        )

        result = await agent.run(context)

        assert result.session_request is None
        assert any("reisen" in q.lower() for q in result.follow_up_questions)

    async def test_structured_input_overrides_freitext(self):
        agent = IntakeAgent()
        context = AgentContext(
            raw_input={
                "startort": "Hamburg",
                "reisezeitraum_von": "2026-07-01",
                "reisedauer_tage": "10",
                "freitext": "ab Berlin wandern",
                "modus": "planung",
            }
        )

        result = await agent.run(context)

        assert result.session_request is not None
        # Strukturierte Eingabe hat Vorrang
        assert result.session_request.startort == "Hamburg"
        assert result.session_request.reisedauer_tage == 10

    async def test_existing_session_request_is_kept(self):
        """Wenn bereits ein SessionRequest vorliegt, wird er nicht überschrieben."""
        from app.models.schemas import SessionRequest

        agent = IntakeAgent()
        existing = SessionRequest(startort="München")
        context = AgentContext(
            session_request=existing,
            raw_input={"freitext": "ab Berlin", "modus": "planung"},
        )

        result = await agent.run(context)
        assert result.session_request.startort == "München"
