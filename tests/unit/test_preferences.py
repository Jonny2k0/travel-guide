"""Unit-Tests für preferences.py."""

from __future__ import annotations

from datetime import date

import pytest

from app.models.schemas import PlanningMode, PreferenceRule, SessionRequest
from app.planner.preferences import (
    extract_session_wishes,
    generate_learning_suggestions,
    load_preferences,
)


class TestExtractSessionWishes:
    def test_none_session_returns_empty(self):
        assert extract_session_wishes(None) == {}

    def test_minimal_session_captures_modus(self):
        session = SessionRequest(startort="Berlin")
        assert extract_session_wishes(session) == {"modus": "planung"}

    def test_freitext_captured(self):
        session = SessionRequest(startort="Berlin", freitext="Gebirge")
        assert extract_session_wishes(session)["freitext"] == "Gebirge"

    def test_reisedauer_formatted(self):
        session = SessionRequest(startort="Berlin", reisedauer_tage=7)
        assert extract_session_wishes(session)["reisedauer"] == "7 Tage"

    def test_extras_merged(self):
        session = SessionRequest(startort="Berlin", extras={"wasser": "wichtig"})
        wishes = extract_session_wishes(session)
        assert wishes["wasser"] == "wichtig"

    def test_buchung_modus_reflected(self):
        session = SessionRequest(startort="Berlin", modus=PlanningMode.BUCHUNG)
        assert extract_session_wishes(session)["modus"] == "buchung"


class TestGenerateLearningSuggestions:
    def test_short_tour_no_suggestion(self):
        suggestions = generate_learning_suggestions([], {"reisedauer": "3 Tage"})
        assert suggestions == []

    def test_long_tour_suggests_preference(self):
        suggestions = generate_learning_suggestions([], {"reisedauer": "10 Tage"})
        assert len(suggestions) == 1
        assert "längere Touren" in suggestions[0]

    def test_existing_lang_rule_suppresses_suggestion(self):
        rules = [
            PreferenceRule(regel="Bevorzugt lange Touren", begruendung="...")
        ]
        suggestions = generate_learning_suggestions(rules, {"reisedauer": "10 Tage"})
        assert suggestions == []

    def test_malformed_reisedauer_no_crash(self):
        assert generate_learning_suggestions([], {"reisedauer": ""}) == []
        assert generate_learning_suggestions([], {"reisedauer": "foo"}) == []

    def test_empty_wishes_no_suggestion(self):
        assert generate_learning_suggestions([], {}) == []


class TestLoadPreferences:
    async def test_no_storage_returns_empty_prefs(self):
        prefs = await load_preferences(None, None)
        assert prefs.dauerhafte_regeln == []
        assert prefs.session_wuensche == {}
        assert prefs.lernvorschlaege == []

    async def test_loads_rules_from_storage(self, fake_storage):
        await fake_storage.write_json(
            "profile",
            "user_profile",
            {
                "dauerhafte_regeln": [
                    {"regel": "Keine Städte", "begruendung": "nicht mein Ding"}
                ]
            },
        )
        prefs = await load_preferences(fake_storage, None)
        assert len(prefs.dauerhafte_regeln) == 1
        assert prefs.dauerhafte_regeln[0].regel == "Keine Städte"

    async def test_empty_profile_returns_empty_rules(self, fake_storage):
        await fake_storage.write_json("profile", "user_profile", {})
        prefs = await load_preferences(fake_storage, None)
        assert prefs.dauerhafte_regeln == []

    async def test_combines_storage_and_session(self, fake_storage):
        await fake_storage.write_json(
            "profile",
            "user_profile",
            {
                "dauerhafte_regeln": [
                    {"regel": "Langstrecke OK", "begruendung": "..."}
                ]
            },
        )
        session = SessionRequest(
            startort="Berlin",
            reisezeitraum_von=date(2026, 7, 1),
            reisedauer_tage=7,
            freitext="Alpen",
        )
        prefs = await load_preferences(fake_storage, session)
        assert prefs.dauerhafte_regeln[0].regel == "Langstrecke OK"
        assert prefs.session_wuensche["freitext"] == "Alpen"
        # Rule enthält "lang" → keine Lernvorschlag
        assert prefs.lernvorschlaege == []
