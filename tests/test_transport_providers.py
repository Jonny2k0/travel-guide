"""Tests für Transport-Provider (DB, Flixbus) und TransportAgent mit Fallback."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.transport import TransportAgent
from app.models.schemas import (
    AgentContext,
    RegionCandidate,
    SessionRequest,
    UserPreferences,
)
from app.storage.file_storage import FileStorage
from app.transport.base import JourneyResult, Leg
from app.transport.db_provider import DBProvider
from app.transport.flixbus_provider import FlixbusProvider


# ------------------------------------------------------------------
# Fixtures: Fake Journey-Daten
# ------------------------------------------------------------------

def _fake_db_journey() -> JourneyResult:
    return JourneyResult(
        origin="Oldenburg(Oldb)",
        destination="München Hbf",
        departure=datetime(2026, 7, 1, 8, 15),
        arrival=datetime(2026, 7, 1, 14, 30),
        duration_minutes=375,
        transfers=1,
        legs=[
            Leg(origin="Oldenburg(Oldb)", destination="Hannover Hbf",
                departure=datetime(2026, 7, 1, 8, 15), arrival=datetime(2026, 7, 1, 9, 45),
                mode="train", line="IC 2038", operator="DB"),
            Leg(origin="Hannover Hbf", destination="München Hbf",
                departure=datetime(2026, 7, 1, 10, 0), arrival=datetime(2026, 7, 1, 14, 30),
                mode="train", line="ICE 578", operator="DB"),
        ],
        provider="DB",
    )


def _fake_flix_journey() -> JourneyResult:
    return JourneyResult(
        origin="Oldenburg",
        destination="München ZOB",
        departure=datetime(2026, 7, 1, 7, 0),
        arrival=datetime(2026, 7, 1, 16, 30),
        duration_minutes=570,
        transfers=0,
        legs=[
            Leg(origin="Oldenburg", destination="München ZOB",
                departure=datetime(2026, 7, 1, 7, 0), arrival=datetime(2026, 7, 1, 16, 30),
                mode="bus", line="FLX 1234", operator="Flixbus"),
        ],
        price_eur=29.99,
        provider="Flixbus",
    )


# ------------------------------------------------------------------
# DBProvider Tests
# ------------------------------------------------------------------

class TestDBProvider:

    @patch.object(DBProvider, "_search_sync")
    async def test_search_returns_journeys(self, mock_search):
        mock_search.return_value = [_fake_db_journey()]
        provider = DBProvider()

        results = await provider.search("Oldenburg", "München", datetime(2026, 7, 1, 8, 0))

        assert len(results) == 1
        assert results[0].origin == "Oldenburg(Oldb)"
        assert results[0].transfers == 1
        assert results[0].price_eur is None  # DB liefert keine Preise

    @patch.object(DBProvider, "_search_sync", side_effect=ConnectionError("offline"))
    async def test_search_returns_empty_on_error(self, mock_search):
        provider = DBProvider()
        results = await provider.search("X", "Y", datetime(2026, 7, 1))
        assert results == []


# ------------------------------------------------------------------
# FlixbusProvider Tests
# ------------------------------------------------------------------

class TestFlixbusProvider:

    async def test_search_returns_empty_on_network_error(self):
        """Provider gibt [] zurück statt Exception bei Netzwerkfehler."""
        provider = FlixbusProvider()
        # Ohne Netzwerk muss [] kommen
        results = await provider.search("Oldenburg", "München", datetime(2026, 7, 1))
        assert results == []


# ------------------------------------------------------------------
# TransportAgent Tests
# ------------------------------------------------------------------

class TestTransportAgent:

    async def test_falls_back_to_heuristic_when_providers_fail(self, tmp_storage: FileStorage):
        """Wenn Provider keine Ergebnisse liefern, nutzt Agent die Heuristik."""
        await tmp_storage.ensure_dirs()
        await _seed_catalog(tmp_storage)

        agent = TransportAgent()
        context = AgentContext(
            storage=tmp_storage,
            session_request=SessionRequest(
                startort="Oldenburg",
                reisezeitraum_von=datetime(2026, 7, 1).date(),
                reisezeitraum_bis=datetime(2026, 7, 10).date(),
                reisedauer_tage=10,
            ),
            preferences=UserPreferences(),
            region_candidates=[
                RegionCandidate(name="Sächsische Schweiz", land="Deutschland",
                                beschreibung="Sandstein", tourcharakter="Mittelgebirge"),
            ],
        )

        result = await agent.run(context)

        # Sollte Heuristik-Ergebnisse haben (Dresden-Hub)
        assert "Sächsische Schweiz" in result.transport_options
        options = result.transport_options["Sächsische Schweiz"]
        assert len(options) > 0
        assert any("Heuristik" in (o.bemerkung or "") for o in options)

    @patch("app.agents.transport.DBProvider.search")
    @patch("app.agents.transport.FlixbusProvider.search")
    async def test_uses_provider_results_when_available(
        self, mock_flix, mock_db, tmp_storage: FileStorage
    ):
        """Wenn Provider Ergebnisse liefern, werden diese statt Heuristik genutzt."""
        await tmp_storage.ensure_dirs()
        await _seed_catalog(tmp_storage)

        mock_db.return_value = [_fake_db_journey()]
        mock_flix.return_value = [_fake_flix_journey()]

        agent = TransportAgent()
        context = AgentContext(
            storage=tmp_storage,
            session_request=SessionRequest(
                startort="Oldenburg",
                reisezeitraum_von=datetime(2026, 7, 1).date(),
                reisezeitraum_bis=datetime(2026, 7, 10).date(),
            ),
            preferences=UserPreferences(),
            region_candidates=[
                RegionCandidate(name="Sächsische Schweiz", land="Deutschland",
                                beschreibung="Sandstein", tourcharakter="Mittelgebirge"),
            ],
        )

        result = await agent.run(context)

        options = result.transport_options["Sächsische Schweiz"]
        assert len(options) > 0
        # Sollte echte Provider-Ergebnisse enthalten (keine Heuristik)
        providers = {o.bemerkung.split(":")[0] for o in options if o.bemerkung}
        assert "DB" in providers or "Flixbus" in providers
        assert not any("Heuristik" in (o.bemerkung or "") for o in options)

    async def test_converts_journey_to_transport_option(self):
        """JourneyResult wird korrekt in TransportOption konvertiert."""
        j = _fake_db_journey()
        option = TransportAgent._journey_to_option(j, hinreise=True)

        assert option.hinreise is True
        assert option.typ == "Bahn"
        assert option.umstiege == 1
        assert option.dauer_stunden == pytest.approx(6.2, abs=0.1)
        assert "DB" in option.bemerkung

    async def test_converts_flixbus_with_price(self):
        """Flixbus-Journey mit Preis wird korrekt konvertiert."""
        j = _fake_flix_journey()
        option = TransportAgent._journey_to_option(j, hinreise=True)

        assert option.typ == "Flixbus"
        assert "30€" in option.bemerkung  # 29.99 → 30€
        assert option.umstiege == 0


# ------------------------------------------------------------------
# Hilfsfunktionen
# ------------------------------------------------------------------

async def _seed_catalog(storage: FileStorage):
    import json
    from pathlib import Path

    catalog_path = Path("data/region_catalog/region_catalog.json")
    if catalog_path.exists():
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
    else:
        data = []
    await storage.write_json("region_catalog", "region_catalog", data)
