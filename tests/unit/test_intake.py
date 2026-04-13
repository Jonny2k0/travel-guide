"""Unit-Tests für intake.py (neu in app/planner/)."""

from __future__ import annotations

from datetime import date

import pytest

from app.agents.intake_parser import ParseResult
from app.models.schemas import PlanningMode
from app.planner import intake


@pytest.fixture(autouse=True)
def disable_llm(monkeypatch):
    """Default: LLM aus → Regex-Fallback. Einzelne Tests können überschreiben."""

    async def _none(text: str):
        return None

    monkeypatch.setattr(intake, "parse_freitext_llm", _none)


class TestStructuredFields:
    async def test_all_fields_structured(self):
        raw = {
            "startort": "Berlin",
            "reisezeitraum_von": "2026-07-01",
            "reisezeitraum_bis": "2026-07-10",
            "reisedauer_tage": "10",
        }
        session, follow_ups = await intake.parse_intake(raw)
        assert follow_ups == []
        assert session.startort == "Berlin"
        assert session.reisezeitraum_von == date(2026, 7, 1)
        assert session.reisezeitraum_bis == date(2026, 7, 10)
        assert session.reisedauer_tage == 10
        assert session.modus == PlanningMode.PLANUNG

    async def test_default_mode_is_planung(self):
        raw = {"startort": "Berlin", "reisezeitraum_von": "2026-07-01"}
        session, _ = await intake.parse_intake(raw)
        assert session.modus == PlanningMode.PLANUNG

    async def test_explicit_mode_buchung(self):
        raw = {
            "startort": "Berlin",
            "reisezeitraum_von": "2026-07-01",
            "modus": "buchung",
        }
        session, _ = await intake.parse_intake(raw)
        assert session.modus == PlanningMode.BUCHUNG

    async def test_invalid_date_ignored(self):
        raw = {"startort": "Berlin", "reisezeitraum_von": "not-a-date"}
        session, follow_ups = await intake.parse_intake(raw)
        # Kein gültiges Datum → follow-up statt Crash
        assert session is None
        assert any("Wann" in q for q in follow_ups)

    async def test_invalid_dauer_ignored(self):
        raw = {
            "startort": "Berlin",
            "reisezeitraum_von": "2026-07-01",
            "reisedauer_tage": "abc",
        }
        session, _ = await intake.parse_intake(raw)
        assert session.reisedauer_tage is None


class TestFollowUps:
    async def test_empty_input_both_questions(self):
        session, follow_ups = await intake.parse_intake({})
        assert session is None
        assert len(follow_ups) == 2

    async def test_missing_startort_only(self):
        raw = {"reisezeitraum_von": "2026-07-01"}
        session, follow_ups = await intake.parse_intake(raw)
        assert session is None
        assert len(follow_ups) == 1
        assert "startest" in follow_ups[0]

    async def test_missing_time_only(self):
        raw = {"startort": "Berlin"}
        session, follow_ups = await intake.parse_intake(raw)
        assert session is None
        assert len(follow_ups) == 1
        assert "reisen" in follow_ups[0].lower()


class TestFreitextRegexFallback:
    async def test_regex_fills_gaps(self):
        raw = {"freitext": "5 Tage ab Berlin im Juli"}
        session, follow_ups = await intake.parse_intake(raw)
        assert follow_ups == []
        assert session.startort == "Berlin"
        assert session.reisezeitraum_von is not None
        assert session.reisedauer_tage == 5

    async def test_structured_fields_override_freitext(self):
        raw = {
            "startort": "Hamburg",
            "freitext": "5 Tage ab Berlin im Juli",
        }
        session, follow_ups = await intake.parse_intake(raw)
        assert follow_ups == []
        assert session.startort == "Hamburg"  # structured hat Vorrang

    async def test_freitext_skipped_if_already_complete(self, monkeypatch):
        # Wenn startort + von schon da sind, wird parse_freitext nicht gerufen
        called = {"n": 0}

        async def spy(text):
            called["n"] += 1
            return None

        monkeypatch.setattr(intake, "parse_freitext_llm", spy)

        raw = {
            "startort": "Berlin",
            "reisezeitraum_von": "2026-07-01",
            "freitext": "irgendwas",
        }
        session, _ = await intake.parse_intake(raw)
        assert session is not None
        assert called["n"] == 0


class TestLlmPath:
    async def test_llm_result_used_when_available(self, monkeypatch):
        async def fake_llm(text: str):
            return ParseResult(
                startort="München",
                reisezeitraum_von=date(2026, 8, 1),
                reisedauer_tage=7,
            )

        monkeypatch.setattr(intake, "parse_freitext_llm", fake_llm)

        raw = {"freitext": "irgendwas"}
        session, follow_ups = await intake.parse_intake(raw)
        assert follow_ups == []
        assert session.startort == "München"
        assert session.reisedauer_tage == 7

    async def test_llm_none_falls_back_to_regex(self, monkeypatch):
        async def fake_llm(text: str):
            return None

        monkeypatch.setattr(intake, "parse_freitext_llm", fake_llm)

        raw = {"freitext": "7 Tage ab Hamburg im Juni"}
        session, _ = await intake.parse_intake(raw)
        assert session.startort == "Hamburg"
