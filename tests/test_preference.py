"""Tests für den PreferenceAgent."""

from datetime import date

from app.agents.preference import PreferenceAgent
from app.models.schemas import AgentContext, PlanningMode, SessionRequest
from app.storage.file_storage import FileStorage


async def test_loads_empty_profile(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await tmp_storage.write_json("profile", "user_profile", {
        "dauerhafte_regeln": [],
        "session_wuensche": {},
        "lernvorschlaege": [],
    })

    agent = PreferenceAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisezeitraum_von=date(2026, 6, 25),
            reisedauer_tage=5,
        ),
    )

    result = await agent.run(context)
    assert result.preferences is not None
    assert result.preferences.dauerhafte_regeln == []
    assert "modus" in result.preferences.session_wuensche


async def test_loads_existing_rules(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await tmp_storage.write_json("profile", "user_profile", {
        "dauerhafte_regeln": [
            {"regel": "Abgelegene Touren bevorzugen", "begruendung": "Interview"},
        ],
        "session_wuensche": {},
        "lernvorschlaege": [],
    })

    agent = PreferenceAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(startort="Berlin"),
    )

    result = await agent.run(context)
    assert len(result.preferences.dauerhafte_regeln) == 1
    assert "abgelegen" in result.preferences.dauerhafte_regeln[0].regel.lower()


async def test_generates_learning_suggestion_for_long_trip(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await tmp_storage.write_json("profile", "user_profile", {
        "dauerhafte_regeln": [],
    })

    agent = PreferenceAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisedauer_tage=10,
        ),
    )

    result = await agent.run(context)
    assert any("Woche" in s for s in result.preferences.lernvorschlaege)


async def test_no_suggestion_for_short_trip(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await tmp_storage.write_json("profile", "user_profile", {"dauerhafte_regeln": []})

    agent = PreferenceAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisedauer_tage=3,
        ),
    )

    result = await agent.run(context)
    assert not any("Woche" in s for s in result.preferences.lernvorschlaege)
