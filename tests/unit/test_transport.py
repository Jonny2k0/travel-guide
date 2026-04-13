"""Unit-Tests für transport.py (neu in app/planner/)."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from app.models.schemas import RegionCandidate, SessionRequest
from app.planner import transport
from app.planner.catalog import CatalogEntry
from app.planner.transport import (
    _heuristic_options,
    _hub_for,
    _journey_to_option,
    _travel_dates,
    query_transports,
)
from app.transport.base import JourneyResult, Leg


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def _leg(origin: str, dest: str, mode: str = "train", line: str | None = None) -> Leg:
    return Leg(
        origin=origin,
        destination=dest,
        departure=datetime(2026, 7, 1, 8, 0),
        arrival=datetime(2026, 7, 1, 12, 0),
        mode=mode,
        line=line,
    )


def _journey(legs: list[Leg], *, provider: str = "DB", minutes: int = 240, transfers: int = 1, price=None) -> JourneyResult:
    return JourneyResult(
        origin=legs[0].origin,
        destination=legs[-1].destination,
        departure=legs[0].departure,
        arrival=legs[-1].arrival,
        duration_minutes=minutes,
        transfers=transfers,
        legs=legs,
        price_eur=price,
        provider=provider,
    )


class TestJourneyToOption:
    def test_train_becomes_bahn(self):
        j = _journey([_leg("Berlin", "München", line="ICE 123")])
        opt = _journey_to_option(j, hinreise=True)
        assert opt.typ == "Bahn"
        assert opt.hinreise is True

    def test_night_train_from_line_name(self):
        j = _journey([_leg("Berlin", "Wien", line="NJ 491")])
        opt = _journey_to_option(j, hinreise=True)
        assert opt.typ == "Nachtzug"

    def test_bus_from_flixbus_provider(self):
        j = _journey(
            [_leg("Berlin", "Prag", mode="bus", line="FB 42")], provider="Flixbus"
        )
        opt = _journey_to_option(j, hinreise=True)
        assert opt.typ == "Flixbus"

    def test_ferry_mode(self):
        j = _journey([_leg("Kiel", "Oslo", mode="ferry")], provider="Color Line")
        opt = _journey_to_option(j, hinreise=True)
        assert opt.typ == "Fähre"

    def test_duration_converted_to_hours(self):
        j = _journey([_leg("A", "B")], minutes=245)
        opt = _journey_to_option(j, hinreise=True)
        assert opt.dauer_stunden == 4.1

    def test_route_includes_all_legs(self):
        legs = [_leg("Berlin", "Hamburg"), _leg("Hamburg", "Kopenhagen")]
        j = _journey(legs)
        opt = _journey_to_option(j, hinreise=True)
        assert "Berlin" in opt.route
        assert "Hamburg" in opt.route
        assert "Kopenhagen" in opt.route

    def test_price_included_in_bemerkung(self):
        j = _journey([_leg("A", "B")], price=49.90)
        opt = _journey_to_option(j, hinreise=True)
        assert "49€" in opt.bemerkung or "50€" in opt.bemerkung


class TestHeuristicOptions:
    def test_known_hub_returns_hin_and_rueck(self):
        options = _heuristic_options("Dresden", "Berlin")
        hin = [o for o in options if o.hinreise]
        rueck = [o for o in options if not o.hinreise]
        assert hin and rueck

    def test_unknown_hub_returns_placeholder(self):
        options = _heuristic_options("Timbuktu", "Berlin")
        assert len(options) == 1
        assert options[0].typ == "unbekannt"
        assert options[0].hinreise is True

    def test_origin_appears_in_route(self):
        options = _heuristic_options("Dresden", "Oldenburg")
        assert any("Oldenburg" in o.route for o in options)


class TestHubFor:
    def test_uses_catalog_hub(self):
        entry = CatalogEntry(
            name="Lofoten",
            land="NO",
            beschreibung="",
            tourcharakter="",
            anreise_hub="Bodø",
        )
        region = RegionCandidate(name="Lofoten", land="NO", beschreibung="", tourcharakter="")
        assert _hub_for(region, {"Lofoten": entry}) == "Bodø"

    def test_falls_back_to_region_name_if_no_entry(self):
        region = RegionCandidate(name="X", land="Y", beschreibung="", tourcharakter="")
        assert _hub_for(region, {}) == "X"

    def test_falls_back_if_hub_empty(self):
        entry = CatalogEntry(
            name="X", land="Y", beschreibung="", tourcharakter="", anreise_hub=""
        )
        region = RegionCandidate(name="X", land="Y", beschreibung="", tourcharakter="")
        assert _hub_for(region, {"X": entry}) == "X"


class TestTravelDates:
    def test_both_dates_given(self):
        s = SessionRequest(
            startort="Berlin",
            reisezeitraum_von=date(2026, 7, 1),
            reisezeitraum_bis=date(2026, 7, 10),
        )
        dep, ret = _travel_dates(s)
        assert dep == datetime(2026, 7, 1, 8, 0)
        assert ret == datetime(2026, 7, 10, 10, 0)

    def test_only_von_plus_dauer(self):
        s = SessionRequest(
            startort="Berlin",
            reisezeitraum_von=date(2026, 7, 1),
            reisedauer_tage=5,
        )
        _, ret = _travel_dates(s)
        assert ret.date() == date(2026, 7, 6)

    def test_only_von_no_dauer_defaults_5_days(self):
        s = SessionRequest(startort="Berlin", reisezeitraum_von=date(2026, 7, 1))
        dep, ret = _travel_dates(s)
        assert ret - dep == timedelta(days=5)

    def test_no_dates_falls_back_to_future(self):
        s = SessionRequest(startort="Berlin")
        dep, ret = _travel_dates(s)
        # Sollte in Zukunft liegen
        assert dep > datetime.now() - timedelta(hours=1)


# ---------------------------------------------------------------------------
# Integration: query_transports with mocked providers
# ---------------------------------------------------------------------------


class _MockProvider:
    """Mock-Provider der immer eine feste Journey zurückgibt."""

    def __init__(self, name: str):
        self.name = name
        self.calls: list[tuple[str, str, datetime]] = []

    async def search(self, origin, destination, date, *, is_arrival=False):
        self.calls.append((origin, destination, date))
        return [
            _journey(
                [_leg(origin, destination, line=f"{self.name} 1")],
                provider=self.name,
                minutes=300,
            )
        ]

    async def close(self):
        pass


class TestQueryTransports:
    async def test_all_regions_parallel_with_mock_providers(self, monkeypatch):
        monkeypatch.setattr(
            transport, "DBProvider", lambda: _MockProvider("DB")
        )
        monkeypatch.setattr(
            transport, "FlixbusProvider", lambda: _MockProvider("Flixbus")
        )

        candidates = [
            RegionCandidate(name="Lofoten", land="NO", beschreibung="", tourcharakter=""),
            RegionCandidate(name="Alpen", land="AT", beschreibung="", tourcharakter=""),
        ]
        catalog_lookup = {}
        session = SessionRequest(
            startort="Berlin",
            reisezeitraum_von=date(2026, 7, 1),
            reisezeitraum_bis=date(2026, 7, 10),
        )

        result = await query_transports(candidates, catalog_lookup, session)

        assert set(result.keys()) == {"Lofoten", "Alpen"}
        # Pro Region: 4 Provider-Calls (2 Provider x 2 Richtungen) → mind. 4 Optionen
        assert len(result["Lofoten"]) >= 2
        # Hin- und Rückreise repräsentiert
        for options in result.values():
            assert any(o.hinreise for o in options)
            assert any(not o.hinreise for o in options)

    async def test_provider_failure_falls_back_to_heuristic(self, monkeypatch):
        class BrokenProvider:
            name = "Broken"

            async def search(self, *a, **kw):
                raise RuntimeError("network down")

            async def close(self):
                pass

        monkeypatch.setattr(transport, "DBProvider", lambda: BrokenProvider())
        monkeypatch.setattr(transport, "FlixbusProvider", lambda: BrokenProvider())

        catalog_lookup = {
            "Fern": CatalogEntry(
                name="Fern",
                land="X",
                beschreibung="",
                tourcharakter="",
                anreise_hub="Dresden",
            )
        }
        candidates = [
            RegionCandidate(name="Fern", land="X", beschreibung="", tourcharakter="")
        ]
        session = SessionRequest(
            startort="Oldenburg", reisezeitraum_von=date(2026, 7, 1)
        )

        result = await query_transports(candidates, catalog_lookup, session)
        assert "Fern" in result
        # Heuristik-Fallback greift
        assert any("Heuristik" in (o.bemerkung or "") for o in result["Fern"])

    async def test_regions_beyond_live_limit_use_heuristic(self, monkeypatch):
        db_provider = _MockProvider("DB")
        flix_provider = _MockProvider("Flixbus")
        monkeypatch.setattr(transport, "DBProvider", lambda: db_provider)
        monkeypatch.setattr(transport, "FlixbusProvider", lambda: flix_provider)

        # MAX_LIVE_REGIONS + 1 Kandidaten
        candidates = [
            RegionCandidate(
                name=f"R{i}", land="X", beschreibung="", tourcharakter=""
            )
            for i in range(transport.MAX_LIVE_REGIONS + 1)
        ]
        catalog_lookup = {
            c.name: CatalogEntry(
                name=c.name,
                land="X",
                beschreibung="",
                tourcharakter="",
                anreise_hub="Dresden",  # bekannter Heuristik-Hub
            )
            for c in candidates
        }
        session = SessionRequest(
            startort="Berlin", reisezeitraum_von=date(2026, 7, 1)
        )

        result = await query_transports(candidates, catalog_lookup, session)

        assert len(result) == len(candidates)
        # Die letzte Region wurde NICHT mit Live-Providern abgefragt
        last_name = candidates[-1].name
        last_options = result[last_name]
        assert all("Heuristik" in (o.bemerkung or "") for o in last_options)
