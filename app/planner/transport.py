"""Transport-Recherche — parallelisiert über Regionen und Provider.

Zwei Ebenen Parallelisierung:
  1. Alle Regionen werden parallel via ``asyncio.gather`` abgefragt
  2. Pro Region laufen die 4 Provider-Calls (DB hin/rück, Flix hin/rück)
     ebenfalls parallel

Top-N (``MAX_LIVE_REGIONS``) Regionen bekommen echte API-Abfragen, der Rest
wird über eine statische Heuristik bedient. Bei Provider-Fehler wird pro
Region auf die Heuristik gefallen.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from app.models.schemas import RegionCandidate, SessionRequest, TransportOption
from app.planner.catalog import CatalogEntry
from app.transport.base import JourneyResult
from app.transport.db_provider import DBProvider
from app.transport.flixbus_provider import FlixbusProvider

logger = logging.getLogger(__name__)

MAX_LIVE_REGIONS = 6

# Minimaler Heuristik-Fallback (Hub-Name → Route-Info). Nur wenn alle Provider
# für eine Region nichts liefern.
_HEURISTIC_ROUTES: dict[str, list[tuple[str, str, float, int, bool, str]]] = {
    "Bodø": [("Nachtzug+Fähre", "→Hamburg→Stockholm→Bodø", 36, 3, False, "Sehr lang")],
    "Oslo / Bergen": [("Nachtzug", "→Hamburg→Kopenhagen→Oslo", 18, 2, True, "Nachtzug ab Kopenhagen")],
    "Kiruna": [("Nachtzug", "→Hamburg→Stockholm→Kiruna", 28, 2, False, "SJ Nachtzug")],
    "Gällivare / Jokkmokk": [("Nachtzug", "→Hamburg→Stockholm→Gällivare", 28, 2, False, "SJ Nachtzug")],
    "Innsbruck / Bozen": [("IC/Nightjet", "→Hannover→München→Innsbruck", 8, 2, True, "Tagesreise")],
    "Bastia / Ajaccio": [("Flug", "→Hamburg→Bastia", 5, 1, True, "Saisonflug")],
    "Toulouse / Pau": [("TGV", "→Köln→Paris→Toulouse", 14, 3, True, "Über Paris")],
    "Glasgow / Edinburgh": [("Eurostar", "→Amsterdam→London→Glasgow", 18, 3, True, "Eurostar")],
    "Santander / Oviedo": [("Bahn", "→Paris→Hendaye→Santander", 20, 3, False, "Über Frankreich")],
    "Shkodër / Tirana": [("Flug", "→Hamburg→Tirana", 5, 1, True, "Günstige Flüge")],
    "Sofia": [("Nachtzug", "→München→Wien→Sofia", 28, 3, False, "Nachtzug Wien-Sofia")],
    "Dresden": [("IC", "→Hannover→Dresden", 5, 1, True, "Direkte IC-Verbindung")],
    "Teneriffa Süd (Flug)": [("Flug", "→Hamburg→Teneriffa", 5, 0, True, "Direktflug")],
    "Goslar / Wernigerode": [("RE", "→Hannover→Goslar", 3, 1, True, "Kurze Bahnanreise")],
    "Ljubljana / Villach": [("EC/Nightjet", "→München→Villach→Ljubljana", 10, 2, True, "Tagesreise")],
    "Kopenhagen (Flug)": [("Flug", "→Hamburg→Kopenhagen→Vágar", 6, 1, True, "Flug + Atlantic Airways")],
    "Dublin / Cork (Flug+Bus)": [("Flug", "→Hamburg→Dublin→Killarney", 7, 2, True, "Flug + Bus Éireann")],
    "Bukarest / Sibiu": [("Flug", "→Hamburg→Bukarest→Sibiu", 6, 1, True, "Günstige Flüge")],
    "Reykjavík (Flug+Hochlandbus)": [("Flug", "→Hamburg→Keflavík→Reykjavík", 5, 1, True, "Direktflug")],
    "Podgorica / Dubrovnik": [("Flug", "→Hamburg→Dubrovnik→Žabljak", 6, 2, True, "Flug + Bus")],
    "Chania (Flug)": [("Flug", "→Hamburg→Chania", 4, 0, True, "Direktflug Sommer")],
    "Genua / La Spezia": [("Nightjet+IC", "→München→Verona→La Spezia", 14, 2, True, "Nightjet + IC")],
    "Krakau / Poprad": [("Nachtzug", "→Hamburg→Berlin→Krakau→Poprad", 16, 2, True, "Nachtzug Berlin-Krakau")],
    "Stuttgart / Tuttlingen": [("IC", "→Hannover→Stuttgart→Tuttlingen", 5, 1, True, "Direkte IC-Verbindung")],
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def query_transports(
    candidates: list[RegionCandidate],
    catalog_lookup: dict[str, CatalogEntry],
    session: SessionRequest,
) -> dict[str, list[TransportOption]]:
    """Alle Transport-Optionen für alle Kandidaten — parallel über Regionen und Provider."""
    dep_date, ret_date = _travel_dates(session)

    live = candidates[:MAX_LIVE_REGIONS]
    rest = candidates[MAX_LIVE_REGIONS:]

    db = DBProvider()
    flix = FlixbusProvider()
    try:
        live_tasks = [
            _query_region(db, flix, r, catalog_lookup, session.startort, dep_date, ret_date)
            for r in live
        ]
        live_results = await asyncio.gather(*live_tasks, return_exceptions=True)
    finally:
        await flix.close()

    result: dict[str, list[TransportOption]] = {}
    for candidate, options in zip(live, live_results):
        if isinstance(options, Exception):
            logger.warning("region %s live-query failed: %s", candidate.name, options)
            options = _heuristic_options(
                _hub_for(candidate, catalog_lookup), session.startort
            )
        result[candidate.name] = options

    for candidate in rest:
        hub = _hub_for(candidate, catalog_lookup)
        result[candidate.name] = _heuristic_options(hub, session.startort)

    return result


# ---------------------------------------------------------------------------
# Per-region query
# ---------------------------------------------------------------------------


async def _query_region(
    db: DBProvider,
    flix: FlixbusProvider,
    region: RegionCandidate,
    catalog_lookup: dict[str, CatalogEntry],
    origin: str,
    dep_date: datetime,
    ret_date: datetime,
) -> list[TransportOption]:
    hub = _hub_for(region, catalog_lookup)
    options = await _query_all_providers(db, flix, origin, hub, dep_date, ret_date)
    return options or _heuristic_options(hub, origin)


async def _query_all_providers(
    db: DBProvider,
    flix: FlixbusProvider,
    origin: str,
    destination: str,
    departure: datetime,
    return_date: datetime,
) -> list[TransportOption]:
    """4 Provider-Calls parallel: DB hin, DB rück, Flix hin, Flix rück."""
    db_hin, db_rueck, flix_hin, flix_rueck = await asyncio.gather(
        db.search(origin, destination, departure),
        db.search(destination, origin, return_date),
        flix.search(origin, destination, departure),
        flix.search(destination, origin, return_date),
        return_exceptions=True,
    )

    options: list[TransportOption] = []
    for result, hinreise in [
        (db_hin, True),
        (db_rueck, False),
        (flix_hin, True),
        (flix_rueck, False),
    ]:
        if isinstance(result, Exception):
            logger.debug("provider call failed: %s", result)
            continue
        for journey in result:
            options.append(_journey_to_option(journey, hinreise=hinreise))
    return options


# ---------------------------------------------------------------------------
# Conversion + fallbacks
# ---------------------------------------------------------------------------


def _journey_to_option(j: JourneyResult, *, hinreise: bool) -> TransportOption:
    modes = {leg.mode for leg in j.legs}
    lines = [leg.line for leg in j.legs if leg.line]

    if any("nachtzug" in (l or "").lower() or "nj" in (l or "").lower() for l in lines):
        typ = "Nachtzug"
    elif "bus" in modes:
        typ = "Flixbus" if j.provider == "Flixbus" else "Bus"
    elif "ferry" in modes:
        typ = "Fähre"
    else:
        typ = "Bahn"

    route = " → ".join(leg.origin for leg in j.legs)
    if j.legs:
        route += f" → {j.legs[-1].destination}"

    price_info = f" ({j.price_eur:.0f}€)" if j.price_eur else ""
    zeit_info = f"{j.duration_minutes // 60}h{j.duration_minutes % 60:02d}m"
    bemerkung = f"{j.provider}: {zeit_info}{price_info}"
    if lines:
        bemerkung += f" [{', '.join(l for l in lines if l)}]"

    return TransportOption(
        typ=typ,
        route=route,
        dauer_stunden=round(j.duration_minutes / 60, 1),
        umstiege=j.transfers,
        alternative_am_selben_tag=True,
        hinreise=hinreise,
        bemerkung=bemerkung,
    )


def _heuristic_options(hub: str, origin: str) -> list[TransportOption]:
    routes = _HEURISTIC_ROUTES.get(hub, [])
    if not routes:
        return [
            TransportOption(
                typ="unbekannt",
                route=f"Verbindung nach {hub} prüfen",
                hinreise=True,
                bemerkung="Keine Daten verfügbar",
            )
        ]

    options: list[TransportOption] = []
    for typ, route, dauer, umstiege, alt, bemerkung in routes:
        full = f"{origin}{route}"
        options.append(
            TransportOption(
                typ=typ,
                route=full,
                dauer_stunden=dauer,
                umstiege=umstiege,
                alternative_am_selben_tag=alt,
                hinreise=True,
                bemerkung=f"Heuristik: {bemerkung}",
            )
        )
        rueck = " → ".join(reversed(full.split("→"))).strip()
        options.append(
            TransportOption(
                typ=typ,
                route=rueck,
                dauer_stunden=dauer,
                umstiege=umstiege,
                alternative_am_selben_tag=alt,
                hinreise=False,
                bemerkung=f"Heuristik Rückreise: {bemerkung}",
            )
        )
    return options


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _hub_for(
    candidate: RegionCandidate, catalog_lookup: dict[str, CatalogEntry]
) -> str:
    entry = catalog_lookup.get(candidate.name)
    return entry.anreise_hub if entry and entry.anreise_hub else candidate.name


def _travel_dates(session: SessionRequest) -> tuple[datetime, datetime]:
    """Ableitung der Reise-Datetimes (8 Uhr hin, 10 Uhr rück) aus dem SessionRequest."""
    if session.reisezeitraum_von:
        dep = datetime.combine(
            session.reisezeitraum_von, datetime.min.time().replace(hour=8)
        )
    else:
        dep = datetime.now() + timedelta(days=30)

    if session.reisezeitraum_bis:
        ret = datetime.combine(
            session.reisezeitraum_bis, datetime.min.time().replace(hour=10)
        )
    elif session.reisezeitraum_von and session.reisedauer_tage:
        ret = datetime.combine(
            session.reisezeitraum_von + timedelta(days=session.reisedauer_tage),
            datetime.min.time().replace(hour=10),
        )
    else:
        ret = dep + timedelta(days=5)

    return dep, ret
