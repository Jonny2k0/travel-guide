"""Komoot-Scraper: Holt echte Trail-Daten und Bilder.

Nutzt Playwright um die Komoot-Discover-API abzufangen und
Trail-Daten + Cover-Bilder zu extrahieren.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field

import httpx

logger = logging.getLogger(__name__)

# Regionen mit Koordinaten für Komoot-Suche
REGION_COORDS: dict[str, tuple[float, float]] = {
    "Lofoten": (68.2, 14.5),
    "Hardangervidda": (60.1, 7.5),
    "Kungsleden (Nordteil)": (68.35, 18.78),
    "Sarek-Nationalpark": (67.3, 17.7),
    "Jotunheimen": (61.6, 8.3),
    "Dolomiten (Alta Via 1)": (46.6, 11.8),
    "Triglav-Nationalpark": (46.4, 13.8),
    "Hohe Tatra": (49.2, 20.1),
    "Pyrenäen (HRP)": (42.7, 0.0),
    "GR20 (Korsika)": (42.2, 9.1),
    "Teneriffa (Teno / Anaga)": (28.5, -16.3),
    "Färöer-Inseln": (62.0, -6.9),
    "Laugavegur (Island)": (63.9, -19.1),
    "Kreta (Weiße Berge / E4)": (35.3, 24.1),
    "Schottische Highlands (West Highland Way)": (56.7, -5.1),
    "Kerry Way": (51.8, -9.9),
    "Picos de Europa": (43.2, -4.8),
    "Cinque Terre (Ligurischer Höhenweg)": (44.1, 9.7),
    "Albanische Alpen (Valbona-Theth)": (42.5, 19.8),
    "Rila und Pirin": (42.1, 23.6),
    "Durmitor-Nationalpark": (43.1, 19.0),
    "Karpaten (Făgăraș)": (45.6, 24.6),
    "Sächsische Schweiz": (50.9, 14.1),
    "Harz (Hexenstieg)": (51.8, 10.6),
    "Schwäbische Alb (Albsteig)": (48.3, 9.0),
}


@dataclass
class KomootTour:
    name: str
    distance_km: float
    duration_hours: float
    elevation_up: float
    elevation_down: float
    sport: str = "hike"
    cover_image_url: str | None = None


async def scrape_region(region_name: str) -> list[KomootTour]:
    """Scrapt Komoot-Touren für eine Region (ohne Playwright, direkte API)."""
    coords = REGION_COORDS.get(region_name)
    if not coords:
        return []

    lat, lng = coords
    tours: list[KomootTour] = []

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            # Discover Tours API direkt aufrufen
            r = await client.get(
                f"https://www.komoot.com/api/v007/discover_tours/",
                params={
                    "page": 0,
                    "fields": "timeline",
                    "format": "simple",
                    "lat": lat,
                    "lng": lng,
                    "max_distance": 50000,
                    "sport": "hike",
                    "limit": 6,
                },
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "application/json",
                    "Referer": f"https://www.komoot.com/discover/@{lat},{lng}?sport=hike",
                },
            )

            if r.status_code != 200:
                logger.debug("Komoot API %d für %s", r.status_code, region_name)
                return []

            data = r.json()
            items = data.get("_embedded", {}).get("items", [])

            for item in items[:6]:
                name = item.get("name", "")
                if not name:
                    continue

                dist = item.get("distance", 0) / 1000
                dur = item.get("duration", 0) / 3600
                elev_up = item.get("elevation_up", 0)
                elev_down = item.get("elevation_down", 0)

                # Cover-Bild: aus _links holen
                cover_url = None
                cover_href = item.get("_links", {}).get("cover_image", {}).get("href", "")
                if cover_href:
                    cover_url = await _resolve_cover_image(client, cover_href)

                tours.append(KomootTour(
                    name=name,
                    distance_km=round(dist, 1),
                    duration_hours=round(dur, 1),
                    elevation_up=round(elev_up),
                    elevation_down=round(elev_down),
                    cover_image_url=cover_url,
                ))

    except Exception as exc:
        logger.debug("Komoot-Scraping fehlgeschlagen für %s: %s", region_name, exc)

    return tours


async def _resolve_cover_image(client: httpx.AsyncClient, api_url: str) -> str | None:
    """Löst eine Komoot cover_image API-URL in eine echte Bild-URL auf."""
    try:
        r = await client.get(
            api_url,
            headers={"Accept": "application/hal+json"},
        )
        if r.status_code == 200:
            data = r.json()
            src = data.get("src", "")
            if src:
                # Template-URL ausfüllen
                return src.replace("{width}", "800").replace("{height}", "400").replace("{crop}", "true")
    except Exception:
        pass
    return None


async def get_region_images(region_name: str, max_images: int = 3) -> list[str]:
    """Holt Cover-Bilder von Komoot-Touren für eine Region."""
    tours = await scrape_region(region_name)
    images = [t.cover_image_url for t in tours if t.cover_image_url]
    return images[:max_images]
