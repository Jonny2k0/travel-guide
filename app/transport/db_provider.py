"""DB-Provider — Deutsche Bahn Verbindungssuche via pyhafas (HAFAS).

Nutzt die inoffizielle HAFAS-Schnittstelle von reiseauskunft.bahn.de.
pyhafas ist synchron (requests-basiert), wird in asyncio.to_thread gewrappt.

Liefert: Verbindungen mit Umstiegen, Dauer, Zugnummern.
Liefert NICHT: Preise (DB exposed keine Preise über HAFAS).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from pyhafas import HafasClient
from pyhafas.profile import DBProfile
from pyhafas.types.fptf import Journey, Station

from app.transport.base import JourneyResult, Leg

logger = logging.getLogger(__name__)

_SEARCH_TIMEOUT = 10.0  # Sekunden pro Suche
_STATION_TIMEOUT = 5.0  # Sekunden für Station-Auflösung


class DBProvider:
    """Transport-Provider für Deutsche Bahn via HAFAS."""

    name = "DB"

    def __init__(self) -> None:
        self._client = HafasClient(DBProfile())
        self._station_cache: dict[str, Station | None] = {}
        self._failed = False  # Circuit-Breaker: nach erstem Totalfehler aufgeben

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
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self._search_sync, origin, destination, date, is_arrival
                ),
                timeout=_SEARCH_TIMEOUT,
            )
        except asyncio.TimeoutError:
            logger.warning("DB-Provider Timeout nach %.0fs: %s→%s", _SEARCH_TIMEOUT, origin, destination)
            return []
        except Exception as exc:
            err = str(exc)
            if "resolve" in err.lower() or "connection" in err.lower():
                logger.warning("DB-Provider offline — deaktiviert für diese Session")
                self._failed = True
            else:
                logger.warning("DB-Provider Fehler: %s", exc)
            return []

    def _search_sync(
        self,
        origin: str,
        destination: str,
        date: datetime,
        is_arrival: bool,
    ) -> list[JourneyResult]:
        origin_station = self._resolve_station_cached(origin)
        dest_station = self._resolve_station_cached(destination)

        if not origin_station or not dest_station:
            return []

        journeys: list[Journey] = self._client.journeys(
            origin=origin_station,
            destination=dest_station,
            date=date,
            via=[],
            max_changes=-1,
            max_journeys=3,
        )

        return [self._convert(j) for j in journeys]

    def _resolve_station_cached(self, name: str) -> Station | None:
        """Löst einen Stationsnamen auf — mit Cache."""
        if name in self._station_cache:
            return self._station_cache[name]

        try:
            locations = self._client.locations(name)
            station = locations[0] if locations else None
        except Exception:
            station = None

        self._station_cache[name] = station
        return station

    def _convert(self, journey: Journey) -> JourneyResult:
        legs: list[Leg] = []
        for leg in journey.legs:
            legs.append(Leg(
                origin=leg.origin.name if leg.origin else "?",
                destination=leg.destination.name if leg.destination else "?",
                departure=leg.departure,
                arrival=leg.arrival,
                mode=self._leg_mode(leg),
                line=leg.name if hasattr(leg, "name") else None,
                operator="DB",
            ))

        dep = journey.legs[0].departure if journey.legs else date
        arr = journey.legs[-1].arrival if journey.legs else date
        duration = int((arr - dep).total_seconds() / 60) if dep and arr else 0

        return JourneyResult(
            origin=legs[0].origin if legs else "",
            destination=legs[-1].destination if legs else "",
            departure=dep,
            arrival=arr,
            duration_minutes=duration,
            transfers=max(0, len(journey.legs) - 1),
            legs=legs,
            price_eur=None,
            provider=self.name,
        )

    @staticmethod
    def _leg_mode(leg) -> str:
        name = getattr(leg, "name", "") or ""
        name_lower = name.lower()
        if "ice" in name_lower or "ic " in name_lower or "ec " in name_lower:
            return "train"
        if "re " in name_lower or "rb " in name_lower or "s " in name_lower:
            return "train"
        if "bus" in name_lower:
            return "bus"
        if not name:
            return "walk"
        return "train"
