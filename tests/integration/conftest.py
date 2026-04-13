"""Shared fixtures für Integration-Tests des Planners."""

from __future__ import annotations

import pytest

from tests.unit.conftest import FakeStorage  # noqa: F401


@pytest.fixture
def fake_storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture(autouse=True)
def no_llm_or_web(monkeypatch):
    """Externe Calls (LLM, Web-Search, Trail-Search) auf Noop. Tests dürfen
    einzelne davon wieder aktivieren, aber der Default ist deterministisch offline."""
    from app.planner import intake, regions

    async def _none(text: str):
        return None

    async def _empty(*a, **kw):
        return []

    monkeypatch.setattr(intake, "parse_freitext_llm", _none)
    monkeypatch.setattr(regions, "suggest_regions_llm", _empty)
    monkeypatch.setattr(regions, "search_hidden_gems", _empty)
    monkeypatch.setattr(regions, "search_trails_for_region", _empty)


@pytest.fixture(autouse=True)
def stub_providers(monkeypatch):
    """Mock-Transport-Provider die feste JourneyResults liefern."""
    from datetime import datetime

    from app.planner import transport
    from app.transport.base import JourneyResult, Leg

    class _Stub:
        def __init__(self, name: str):
            self.name = name

        async def search(self, origin, destination, dep, *, is_arrival=False):
            return [
                JourneyResult(
                    origin=origin,
                    destination=destination,
                    departure=dep,
                    arrival=dep,
                    duration_minutes=360,
                    transfers=1,
                    legs=[
                        Leg(
                            origin=origin,
                            destination=destination,
                            departure=dep,
                            arrival=dep,
                            mode="train",
                            line=f"{self.name} 1",
                        )
                    ],
                    price_eur=49.0,
                    provider=self.name,
                )
            ]

        async def close(self):
            pass

    monkeypatch.setattr(transport, "DBProvider", lambda: _Stub("DB"))
    monkeypatch.setattr(transport, "FlixbusProvider", lambda: _Stub("Flixbus"))
