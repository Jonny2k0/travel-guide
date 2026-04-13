"""TransportAgent – Parallele Verbindungssuche via Transport-Provider.

Optimierungen:
  - asyncio.gather() für alle 4 Provider-Calls pro Region (DB hin, DB rück, Flix hin, Flix rück)
  - asyncio.gather() über alle Regionen gleichzeitig (max 6 parallel)
  - Circuit-Breaker: Provider nach Netzwerk-Fehler deaktiviert
  - Nur Top-N Regionen abfragen statt alle (Rest → Heuristik)
  - Connection-Reuse bei Flixbus
  - Station-Cache bei DB
  - Heuristik als Fallback nur wenn Provider wirklich nichts liefern
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from app.agents.base import BaseAgent
from app.agents.region import CatalogEntry
from app.models.schemas import AgentContext, TransportOption
from app.transport.base import JourneyResult
from app.transport.db_provider import DBProvider
from app.transport.flixbus_provider import FlixbusProvider

logger = logging.getLogger(__name__)

# Max Regionen für echte API-Abfragen (Rest → Heuristik)
_MAX_LIVE_REGIONS = 6

# Heuristik-Fallback (minimal, nur für Offline)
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
    # Neue Regionen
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


class TransportAgent(BaseAgent):

    name = "TransportAgent"

    async def run(self, context: AgentContext) -> AgentContext:
        req = context.session_request
        if not req:
            return context

        catalog = await self._load_catalog(context)
        catalog_lookup = {e.name: e for e in catalog}

        # Provider einmal erstellen (Connection-Reuse + Circuit-Breaker)
        db = DBProvider()
        flix = FlixbusProvider()

        dep_date = datetime.combine(
            req.reisezeitraum_von,
            datetime.min.time().replace(hour=8),
        ) if req.reisezeitraum_von else datetime.now() + timedelta(days=30)

        ret_date = datetime.combine(
            req.reisezeitraum_bis or (req.reisezeitraum_von + timedelta(days=req.reisedauer_tage or 5)),
            datetime.min.time().replace(hour=10),
        ) if req.reisezeitraum_von else dep_date + timedelta(days=5)

        # Top-N Regionen live abfragen, Rest → Heuristik
        regions = context.region_candidates
        live_regions = regions[:_MAX_LIVE_REGIONS]
        heuristic_regions = regions[_MAX_LIVE_REGIONS:]

        # --- Alle Live-Regionen PARALLEL abfragen ---
        async def query_one_region(region):
            entry = catalog_lookup.get(region.name)
            hub = entry.anreise_hub if entry else region.name
            options = await self._query_parallel(db, flix, req.startort, hub, dep_date, ret_date)
            if not options:
                options = self._heuristic_options(hub, req.startort)
            return region.name, options

        tasks = [query_one_region(r) for r in live_regions]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        transport_options: dict[str, list[TransportOption]] = {}
        for result in results:
            if isinstance(result, Exception):
                logger.warning("Region-Query fehlgeschlagen: %s", result)
                continue
            name, options = result
            transport_options[name] = options

        # Heuristik für restliche Regionen
        for region in heuristic_regions:
            entry = catalog_lookup.get(region.name)
            hub = entry.anreise_hub if entry else region.name
            transport_options[region.name] = self._heuristic_options(hub, req.startort)

        # Flixbus Connection sauber schließen
        await flix.close()

        context.transport_options = transport_options
        return context

    async def _query_parallel(
        self,
        db: DBProvider,
        flix: FlixbusProvider,
        origin: str,
        destination: str,
        departure: datetime,
        return_date: datetime,
    ) -> list[TransportOption]:
        """Fragt alle 4 Richtungen PARALLEL ab (DB hin, DB rück, Flix hin, Flix rück)."""
        db_hin, db_rueck, flix_hin, flix_rueck = await asyncio.gather(
            db.search(origin, destination, departure),
            db.search(destination, origin, return_date),
            flix.search(origin, destination, departure),
            flix.search(destination, origin, return_date),
            return_exceptions=True,
        )

        options: list[TransportOption] = []

        for result, hinreise in [
            (db_hin, True), (db_rueck, False),
            (flix_hin, True), (flix_rueck, False),
        ]:
            if isinstance(result, Exception):
                logger.debug("Provider-Call fehlgeschlagen: %s", result)
                continue
            for j in result:
                options.append(self._journey_to_option(j, hinreise=hinreise))

        return options

    @staticmethod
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

        preis_info = f" ({j.price_eur:.0f}€)" if j.price_eur else ""
        zeit_info = f"{j.duration_minutes // 60}h{j.duration_minutes % 60:02d}m"
        bemerkung = f"{j.provider}: {zeit_info}{preis_info}"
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

    def _heuristic_options(self, hub: str, origin: str) -> list[TransportOption]:
        routes = _HEURISTIC_ROUTES.get(hub, [])
        options: list[TransportOption] = []

        for typ, route, dauer, umstiege, alt, bemerkung in routes:
            full_route = f"{origin}{route}"
            options.append(TransportOption(
                typ=typ, route=full_route, dauer_stunden=dauer,
                umstiege=umstiege, alternative_am_selben_tag=alt,
                hinreise=True, bemerkung=f"Heuristik: {bemerkung}",
            ))
            rueck = " → ".join(reversed(full_route.split("→")))
            options.append(TransportOption(
                typ=typ, route=rueck.strip(), dauer_stunden=dauer,
                umstiege=umstiege, alternative_am_selben_tag=alt,
                hinreise=False, bemerkung=f"Heuristik Rückreise: {bemerkung}",
            ))

        if not options:
            options.append(TransportOption(
                typ="unbekannt", route=f"Verbindung nach {hub} prüfen",
                hinreise=True, bemerkung="Keine Daten verfügbar",
            ))

        return options

    async def _load_catalog(self, context: AgentContext) -> list[CatalogEntry]:
        if not context.storage:
            return []
        data = await context.storage.read_json("region_catalog", "region_catalog")
        if not data or not isinstance(data, list):
            return []
        return [CatalogEntry.model_validate(entry) for entry in data]
