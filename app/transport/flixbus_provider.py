"""Flixbus/Flixtrain-Provider via reverse-engineered JSON-API.

Endpunkte:
  - Städte-Suche: global.api.flixbus.com/search/autocomplete/cities
  - Verbindungssuche: global.api.flixbus.com/search/service/v4/search

Liefert: Verbindungen MIT Preisen.
"""

from __future__ import annotations

import logging
from datetime import datetime

import httpx

from app.transport.base import JourneyResult, Leg

logger = logging.getLogger(__name__)

_BASE_URL = "https://global.api.flixbus.com"
_AUTOCOMPLETE_URL = f"{_BASE_URL}/search/autocomplete/cities"
_SEARCH_URL = f"{_BASE_URL}/search/service/v4/search"

_TIMEOUT = 8.0


class FlixbusProvider:
    """Transport-Provider für Flixbus/Flixtrain via JSON-API."""

    name = "Flixbus"

    def __init__(self) -> None:
        self._city_cache: dict[str, str | None] = {}
        self._client: httpx.AsyncClient | None = None
        self._failed = False

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=_TIMEOUT,
                headers={"User-Agent": "Mozilla/5.0"},
            )
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def search(
        self,
        origin: str,
        destination: str,
        date: datetime,
        *,
        is_arrival: bool = False,
    ) -> list[JourneyResult]:
        if self._failed:
            return []

        try:
            client = await self._get_client()
            origin_id = await self._resolve_city(client, origin)
            dest_id = await self._resolve_city(client, destination)

            if origin_id is None or dest_id is None:
                return []

            return await self._search_journeys(client, origin_id, dest_id, date)
        except (httpx.ConnectError, httpx.ConnectTimeout, OSError) as exc:
            logger.warning("Flixbus offline: %s", type(exc).__name__)
            self._failed = True
            return []
        except Exception as exc:
            logger.warning("Flixbus-Provider Fehler: %s", exc)
            return []

    async def _resolve_city(self, client: httpx.AsyncClient, name: str) -> str | None:
        """Löst Stadtname in Flixbus UUID auf."""
        if name in self._city_cache:
            return self._city_cache[name]

        resp = await client.get(
            _AUTOCOMPLETE_URL,
            params={"q": name, "lang": "de", "country": "de", "flixbus_cities_only": "false"},
        )
        resp.raise_for_status()
        data = resp.json()

        # API gibt eine Liste von City-Objekten zurück
        if not data or not isinstance(data, list):
            self._city_cache[name] = None
            return None

        first = data[0]
        if not isinstance(first, dict):
            self._city_cache[name] = None
            return None

        # UUID als ID (legacy_id funktioniert nicht mehr)
        city_id = first.get("id")
        self._city_cache[name] = city_id
        return city_id

    async def _search_journeys(
        self,
        client: httpx.AsyncClient,
        origin_id: str,
        dest_id: str,
        date: datetime,
    ) -> list[JourneyResult]:
        date_str = date.strftime("%d.%m.%Y")

        resp = await client.get(
            _SEARCH_URL,
            params={
                "from_city_id": origin_id,
                "to_city_id": dest_id,
                "departure_date": date_str,
                "products": '{"adult":1}',
                "currency": "EUR",
                "locale": "de",
                "search_by": "cities",
                "include_after_midnight_rides": "1",
            },
        )
        resp.raise_for_status()
        data = resp.json()

        trips = data.get("trips", [])
        if not trips:
            return []

        results: list[JourneyResult] = []
        for trip in trips:
            results.extend(self._parse_trip(trip))

        results.sort(key=lambda r: r.departure)
        return results[:5]

    def _parse_trip(self, trip: dict) -> list[JourneyResult]:
        results: list[JourneyResult] = []

        items = trip.get("results", {})
        for uid, item in items.items():
            try:
                status = item.get("status", {})
                if not status.get("available", False):
                    continue

                dep_info = item.get("departure", {})
                arr_info = item.get("arrival", {})

                dep_time = datetime.fromisoformat(dep_info.get("date_time", ""))
                arr_time = datetime.fromisoformat(arr_info.get("date_time", ""))

                duration_min = int((arr_time - dep_time).total_seconds() / 60)
                transfers = item.get("transfers", 0)

                price_data = item.get("price", {})
                price = price_data.get("total", None)

                legs = [Leg(
                    origin=dep_info.get("station", {}).get("name", "?"),
                    destination=arr_info.get("station", {}).get("name", "?"),
                    departure=dep_time,
                    arrival=arr_time,
                    mode="bus",
                    line=item.get("line", None),
                    operator="Flixbus",
                )]

                results.append(JourneyResult(
                    origin=dep_info.get("station", {}).get("name", "?"),
                    destination=arr_info.get("station", {}).get("name", "?"),
                    departure=dep_time,
                    arrival=arr_time,
                    duration_minutes=duration_min,
                    transfers=transfers,
                    legs=legs,
                    price_eur=float(price) if price else None,
                    provider=self.name,
                ))
            except (KeyError, ValueError, TypeError) as exc:
                logger.debug("Flixbus: Trip-Parsing übersprungen: %s", exc)
                continue

        return results
