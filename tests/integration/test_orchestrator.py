"""Integration-Tests für den Orchestrator (end-to-end mit FakeStorage)."""

from __future__ import annotations

from datetime import date

import pytest

from app.planner.orchestrator import plan
from app.planner.types import PlanEvent


CATALOG_FIXTURE = [
    {
        "name": "Alpen",
        "land": "AT",
        "beschreibung": "Alpine Hochgebirgs-Tour",
        "tourcharakter": "alpin",
        "tags": ["alpin", "abgelegen"],
        "beste_monate": [6, 7, 8],
        "akzeptable_monate": [5, 9],
        "anreise_hub": "Innsbruck / Bozen",
    },
    {
        "name": "Harz",
        "land": "DE",
        "beschreibung": "Mittelgebirge",
        "tourcharakter": "moderat",
        "tags": ["mittelgebirge"],
        "beste_monate": [5, 6, 7, 8, 9],
        "akzeptable_monate": [4, 10],
        "anreise_hub": "Goslar / Wernigerode",
    },
    {
        "name": "Korsika",
        "land": "FR",
        "beschreibung": "Mittelmeer-Insel, GR20",
        "tourcharakter": "alpin-küste",
        "tags": ["küste", "alpin"],
        "beste_monate": [5, 6, 9, 10],
        "akzeptable_monate": [4, 7, 8],
        "anreise_hub": "Bastia / Ajaccio",
    },
]


async def _prepared_storage(fake_storage):
    """Storage mit Katalog und leerem Profil vorbereiten."""
    await fake_storage.write_json(
        "region_catalog", "region_catalog", CATALOG_FIXTURE
    )
    await fake_storage.write_json(
        "profile", "user_profile", {"dauerhafte_regeln": []}
    )
    return fake_storage


class TestHappyPath:
    async def test_complete_planning_produces_ranked_proposals(self, fake_storage):
        storage = await _prepared_storage(fake_storage)
        raw = {
            "startort": "Berlin",
            "reisezeitraum_von": "2026-07-01",
            "reisezeitraum_bis": "2026-07-08",
        }

        result = await plan(raw, storage=storage)

        assert result.follow_up_questions == []
        assert result.session_request is not None
        assert result.session_request.startort == "Berlin"
        assert len(result.ranked_proposals) > 0
        # Jeder Vorschlag hat einen Titel und eine Saison-Bewertung
        for rp in result.ranked_proposals:
            assert rp.vorschlag.titel
            assert rp.vorschlag.saison is not None

    async def test_session_persisted_to_storage(self, fake_storage):
        storage = await _prepared_storage(fake_storage)
        raw = {
            "startort": "Berlin",
            "reisezeitraum_von": "2026-07-01",
            "reisezeitraum_bis": "2026-07-08",
        }

        result = await plan(raw, storage=storage)

        # JSON + Markdown wurden geschrieben
        saved = await storage.read_json("sessions", result.session_id)
        assert saved is not None
        assert saved["request"]["startort"] == "Berlin"

        md = await storage.read_markdown("sessions", result.session_id)
        assert md is not None
        assert "# Session" in md

    async def test_explicit_session_id_used(self, fake_storage):
        storage = await _prepared_storage(fake_storage)
        raw = {"startort": "Berlin", "reisezeitraum_von": "2026-07-01"}

        result = await plan(raw, storage=storage, session_id="custom-123")
        assert result.session_id == "custom-123"
        saved = await storage.read_json("sessions", "custom-123")
        assert saved is not None


class TestFollowUps:
    async def test_missing_fields_trigger_follow_ups(self, fake_storage):
        storage = await _prepared_storage(fake_storage)
        raw = {}

        result = await plan(raw, storage=storage)

        assert result.session_request is None
        assert len(result.follow_up_questions) == 2
        assert result.ranked_proposals == []

    async def test_follow_up_does_not_persist_session(self, fake_storage):
        storage = await _prepared_storage(fake_storage)
        raw = {}

        result = await plan(raw, storage=storage)

        # Kein SessionLog geschrieben
        saved = await storage.read_json("sessions", result.session_id)
        assert saved is None


class TestEventStream:
    async def test_events_emitted_in_order_for_happy_path(self, fake_storage):
        storage = await _prepared_storage(fake_storage)
        raw = {
            "startort": "Berlin",
            "reisezeitraum_von": "2026-07-01",
            "reisezeitraum_bis": "2026-07-08",
        }
        events: list[PlanEvent] = []

        async def sink(event: PlanEvent):
            events.append(event)

        await plan(raw, storage=storage, on_event=sink)

        stages_started = [e.stage for e in events if e.type == "started"]
        stages_completed = [e.stage for e in events if e.type == "completed"]

        # Alle Haupt-Stages haben start+completed
        for expected in ["intake", "regions", "season", "transport", "booking", "ranking", "persist"]:
            assert expected in stages_started, f"{expected} hatte kein started event"
            assert expected in stages_completed, f"{expected} hatte kein completed event"

        # Reihenfolge — intake vor regions vor ranking
        def _first_index(stage: str) -> int:
            return next(i for i, e in enumerate(events) if e.stage == stage and e.type == "started")

        assert _first_index("intake") < _first_index("regions")
        assert _first_index("regions") < _first_index("season")
        assert _first_index("regions") < _first_index("transport")
        assert _first_index("season") < _first_index("ranking")
        assert _first_index("transport") < _first_index("ranking")
        assert _first_index("ranking") < _first_index("persist")

    async def test_elapsed_time_on_completed_events(self, fake_storage):
        storage = await _prepared_storage(fake_storage)
        raw = {"startort": "Berlin", "reisezeitraum_von": "2026-07-01"}
        events: list[PlanEvent] = []

        async def sink(event: PlanEvent):
            events.append(event)

        await plan(raw, storage=storage, on_event=sink)

        for e in events:
            if e.type == "completed":
                assert e.elapsed_seconds is not None
                assert e.elapsed_seconds >= 0.0


class TestEmptyCatalog:
    async def test_no_catalog_yields_warning(self, fake_storage):
        # Kein Katalog im Storage
        await fake_storage.write_json(
            "profile", "user_profile", {"dauerhafte_regeln": []}
        )
        raw = {"startort": "Berlin", "reisezeitraum_von": "2026-07-01"}

        result = await plan(raw, storage=fake_storage)

        # Ohne Katalog und ohne LLM/Web → keine Kandidaten
        assert result.ranked_proposals == []
        assert any("Keine Regionen" in w for w in result.warnings)


class TestWithoutStorage:
    async def test_runs_without_storage(self):
        # Null-Storage → intake+season laufen auf Daten-freier Basis, keine Persistenz
        raw = {"startort": "Berlin", "reisezeitraum_von": "2026-07-01"}
        result = await plan(raw, storage=None)
        # Keine Kandidaten weil kein Katalog, aber auch kein Crash
        assert result.session_request is not None
        assert result.ranked_proposals == []


class TestParallelism:
    async def test_season_and_transport_run_concurrently(self, fake_storage, monkeypatch):
        """Beide Stages laufen parallel — Sum(elapsed) > Gesamtdauer."""
        import asyncio

        storage = await _prepared_storage(fake_storage)

        # Verlangsame beide künstlich
        original_query = None
        from app.planner import orchestrator, transport

        orig_transport = transport.query_transports
        orig_score_all = orchestrator._score_all_seasons

        async def slow_transport(*a, **kw):
            await asyncio.sleep(0.15)
            return await orig_transport(*a, **kw)

        async def slow_seasons(*a, **kw):
            await asyncio.sleep(0.15)
            return await orig_score_all(*a, **kw)

        monkeypatch.setattr(orchestrator, "query_transports", slow_transport)
        monkeypatch.setattr(orchestrator, "_score_all_seasons", slow_seasons)

        raw = {
            "startort": "Berlin",
            "reisezeitraum_von": "2026-07-01",
            "reisezeitraum_bis": "2026-07-08",
        }

        import time
        t0 = time.monotonic()
        await plan(raw, storage=storage)
        elapsed = time.monotonic() - t0

        # Wenn seriell: mind. 0.3s für die beiden Sleeps. Parallel: ~0.15s + Overhead.
        assert elapsed < 0.28, f"Stages liefen seriell? {elapsed:.3f}s"
