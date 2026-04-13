"""Dynamische Trail-Suche per Web-Scraping.

Sucht für eine Region nach konkreten Trekking-Trails die mit
Bus/Bahn erreichbar sind. Nutzt DuckDuckGo + einfaches Parsing.
Ergebnisse werden im Discovery-Memory gespeichert.
"""

from __future__ import annotations

import logging
import re

import httpx

from app.models.schemas import TrailSummary

logger = logging.getLogger(__name__)

_TIMEOUT = 5.0
_search_failed = False  # Circuit-Breaker: nach erstem Netzwerkfehler aufgeben


async def search_trails_for_region(
    region_name: str,
    land: str,
) -> list[TrailSummary]:
    """Sucht dynamisch nach Trails für eine Region.

    Returns:
        Liste von TrailSummary (kann leer sein bei Netzwerkfehler).
    """
    global _search_failed
    if _search_failed:
        return []

    queries = [
        f"{region_name} {land} mehrtageswanderung Etappen km",
        f"{region_name} trekking trail distance days hiking",
    ]

    snippets: list[str] = []
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            for q in queries:
                try:
                    new_snippets = await _ddg_search(client, q)
                    snippets.extend(new_snippets)
                    if len(snippets) >= 8:
                        break
                except (httpx.ConnectError, httpx.ConnectTimeout, OSError):
                    logger.info("Trail-Suche offline — deaktiviert")
                    _search_failed = True
                    return []
                except Exception as exc:
                    logger.debug("Trail-Suche fehlgeschlagen für %s: %s", q, exc)
    except (httpx.ConnectError, httpx.ConnectTimeout, OSError):
        _search_failed = True
        return []

    if not snippets:
        return []

    # Trails aus Snippets extrahieren (regelbasiert, kein LLM)
    trails = _extract_trails_from_snippets(snippets, region_name)

    # Im Discovery-Memory speichern
    if trails:
        await _save_trail_discoveries(region_name, land, trails)

    return trails


async def _ddg_search(client: httpx.AsyncClient, query: str) -> list[str]:
    """DuckDuckGo Lite Suche."""
    resp = await client.get(
        "https://lite.duckduckgo.com/lite/",
        params={"q": query},
        headers={"User-Agent": "Mozilla/5.0"},
        follow_redirects=True,
    )
    if resp.status_code != 200:
        return []

    snippets = []
    parts = resp.text.split("result-snippet")
    for part in parts[1:6]:
        start = part.find(">")
        end = part.find("</td>") if "</td>" in part else part.find("</span>")
        if start > -1 and end > start:
            snippet = re.sub(r"<[^>]+>", "", part[start + 1:end]).strip()
            if len(snippet) > 30:
                snippets.append(snippet)

    return snippets


def _extract_trails_from_snippets(
    snippets: list[str],
    region_name: str,
) -> list[TrailSummary]:
    """Extrahiert Trail-Daten aus Suchergebnis-Snippets (regelbasiert)."""
    trails: list[TrailSummary] = []
    seen_names: set[str] = set()

    full_text = " ".join(snippets)

    # Pattern: "Trailname (XXkm, X Tage)" oder "XXkm lange Wanderung"
    # Suche nach benannten Trails mit Distanzangaben
    trail_patterns = [
        # "Name: 95 km, 7 Tage/Etappen"
        re.compile(r"([A-ZÄÖÜ][a-zäöüß\s\-]{3,30}?)[\s:–-]+(\d{1,3})\s*km.*?(\d{1,2})\s*(?:Tage|Etappen|days|stages)", re.IGNORECASE),
        # "XX km langer Trail Name"
        re.compile(r"(\d{1,3})\s*km\s*(?:langer?|long)?\s*([A-ZÄÖÜ][a-zäöüß\s\-]{3,30})", re.IGNORECASE),
    ]

    for pattern in trail_patterns:
        for match in pattern.finditer(full_text):
            groups = match.groups()
            if len(groups) >= 3:
                name = groups[0].strip()
                km = int(groups[1])
                tage = int(groups[2])
            elif len(groups) >= 2:
                km = int(groups[0])
                name = groups[1].strip()
                tage = max(1, km // 20)
            else:
                continue

            if name.lower() in seen_names or km < 5 or km > 500:
                continue

            seen_names.add(name.lower())
            trails.append(TrailSummary(
                name=name,
                distanz_km=km,
                dauer_tage=tage,
                hoehenmeter_auf=int(km * 50),  # Grobe Schätzung
                hoehenmeter_ab=int(km * 50),
                beschreibung=f"Dynamisch recherchiert für {region_name}.",
                schwierigkeit="mittel",
            ))

    # Höhenmeter aus Snippets verfeinern falls vorhanden
    hm_match = re.search(r"(\d{3,5})\s*(?:Höhenmeter|hm|m elevation|altitude)", full_text, re.IGNORECASE)
    if hm_match and trails:
        hm = int(hm_match.group(1))
        trails[0].hoehenmeter_auf = hm
        trails[0].hoehenmeter_ab = hm

    return trails[:3]  # Max 3 Trails pro Region


async def _save_trail_discoveries(
    region: str,
    land: str,
    trails: list[TrailSummary],
) -> None:
    """Speichert entdeckte Trails im Discovery-Memory."""
    from pathlib import Path
    from datetime import date
    import aiofiles

    path = Path("data/discoveries.md")
    path.parent.mkdir(parents=True, exist_ok=True)

    lines = [f"\n### Trails: {region} ({land}) — {date.today().isoformat()}"]
    for t in trails:
        lines.append(f"- {t.name}: {t.distanz_km}km, {t.dauer_tage}d, {t.hoehenmeter_auf}hm")
    lines.append("")

    try:
        if path.exists():
            async with aiofiles.open(path, "a", encoding="utf-8") as f:
                await f.write("\n".join(lines))
        else:
            async with aiofiles.open(path, "w", encoding="utf-8") as f:
                await f.write("# Discovery-Memory\n\nAutomatisch recherchierte Daten.\n")
                await f.write("\n".join(lines))
    except Exception as exc:
        logger.debug("Discovery-Memory Schreibfehler: %s", exc)
