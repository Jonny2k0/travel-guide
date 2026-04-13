"""Web-Suche nach Hidden-Gem Trekking-Regionen.

Durchsucht Reiseforen und Outdoor-Portale nach weniger bekannten
Regionen die zum Nutzerprofil passen. Nutzt httpx für Web-Fetches
und LLM um die Ergebnisse zu extrahieren.

Quellen:
  - Reddit (r/hiking, r/trekking, r/Ultralight)
  - Komoot (Entdecken-Seite)
  - Outdooractive
"""

from __future__ import annotations

import json
import logging

import httpx

from app.llm.client import llm_complete
from app.models.schemas import RegionCandidate

logger = logging.getLogger(__name__)

_TIMEOUT = 10.0

_SEARCH_QUERIES = [
    "hidden gem trekking Europe off the beaten path {context}",
    "best unknown hiking trails Europe {context}",
    "geheimtipp wandern Europa {context} mehrtägig",
]

_EXTRACT_PROMPT = """\
Du bist ein Experte für Outdoor-Reisen in Europa.

Ich habe Suchergebnisse zu Trekking-Geheimtipps gefunden. Extrahiere daraus 2-3 konkrete
Regionen die für mehrtägiges Trekking/Biwak geeignet sind und die NICHT in dieser Liste stehen:
{known_regions}

Suchergebnisse:
{search_results}

Nutzerwünsche: {wishes}

Antworte NUR mit einem JSON-Array:
[
  {{
    "name": "Regionsname",
    "land": "Land",
    "beschreibung": "1-2 Sätze",
    "tourcharakter": "z.B. alpin, Wald, Küste",
    "kontrast_zu": null
  }}
]

Nur Regionen die WIRKLICH existieren und für Trekking geeignet sind. Keine erfundenen Orte."""


async def search_hidden_gems(
    wishes: str,
    known_regions: list[str],
) -> list[RegionCandidate]:
    """Sucht im Web nach unbekannten Trekking-Regionen.

    Returns:
        Liste von RegionCandidate oder leere Liste bei Fehler.
    """
    # Kontext für Suchquery aus Wünschen kürzen
    context_short = wishes[:80] if wishes else "mehrtägig Biwak"

    search_snippets = []

    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        for query_template in _SEARCH_QUERIES:
            query = query_template.format(context=context_short)
            snippets = await _web_search(client, query)
            search_snippets.extend(snippets)
            if len(search_snippets) >= 10:
                break

    if not search_snippets:
        logger.info("Web-Suche: keine Ergebnisse")
        return []

    # LLM extrahiert Regionen aus den Snippets
    return await _extract_regions(search_snippets, wishes, known_regions)


async def _web_search(client: httpx.AsyncClient, query: str) -> list[str]:
    """Einfache Web-Suche via DuckDuckGo Lite (kein API-Key nötig)."""
    try:
        resp = await client.get(
            "https://lite.duckduckgo.com/lite/",
            params={"q": query},
            headers={"User-Agent": "Mozilla/5.0"},
            follow_redirects=True,
        )
        if resp.status_code != 200:
            return []

        # Einfaches Parsing der DuckDuckGo Lite HTML-Ergebnisse
        text = resp.text
        snippets = []
        # DuckDuckGo Lite hat Ergebnisse in <td> Tags mit class="result-snippet"
        parts = text.split("result-snippet")
        for part in parts[1:6]:  # Max 5 Snippets
            # Text zwischen > und < extrahieren
            start = part.find(">")
            end = part.find("</td>") if "</td>" in part else part.find("</span>")
            if start > -1 and end > start:
                snippet = part[start + 1:end].strip()
                # HTML-Tags entfernen
                import re
                snippet = re.sub(r"<[^>]+>", "", snippet).strip()
                if len(snippet) > 30:
                    snippets.append(snippet)

        return snippets
    except Exception as exc:
        logger.debug("Web-Suche fehlgeschlagen: %s", exc)
        return []


async def _extract_regions(
    snippets: list[str],
    wishes: str,
    known_regions: list[str],
) -> list[RegionCandidate]:
    """Nutzt LLM um Regionen aus Suchergebnis-Snippets zu extrahieren."""
    search_text = "\n".join(f"- {s}" for s in snippets[:15])

    prompt = _EXTRACT_PROMPT.format(
        known_regions=", ".join(known_regions) if known_regions else "(keine)",
        search_results=search_text,
        wishes=wishes or "Mehrtägige Trekkingtour in Europa",
    )

    response = await llm_complete(
        system=prompt,
        user_message="Extrahiere die Hidden-Gem Regionen.",
        max_tokens=512,
        temperature=0.7,
    )

    if not response:
        return []

    try:
        cleaned = response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        data = json.loads(cleaned)
        if not isinstance(data, list):
            return []

        candidates = []
        for item in data:
            c = RegionCandidate(
                name=item["name"],
                land=item["land"],
                beschreibung=item.get("beschreibung", ""),
                tourcharakter=item.get("tourcharakter", ""),
                kontrast_zu=item.get("kontrast_zu"),
            )
            # Nicht hinzufügen wenn schon bekannt
            if c.name not in known_regions:
                candidates.append(c)

        logger.info("Hidden Gems gefunden: %s", [c.name for c in candidates])

        # Discovery-Memory: neue Funde knapp speichern
        await _save_discoveries(candidates)

        return candidates

    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        logger.warning("Hidden-Gems: LLM-Antwort nicht parsbar: %s", exc)
        return []


async def _save_discoveries(candidates: list[RegionCandidate]) -> None:
    """Speichert neu entdeckte Regionen knapp in data/discoveries.md."""
    if not candidates:
        return
    from pathlib import Path
    from datetime import date
    import aiofiles

    path = Path("data/discoveries.md")
    path.parent.mkdir(parents=True, exist_ok=True)

    lines = [f"\n## {date.today().isoformat()}\n"]
    for c in candidates:
        lines.append(f"- **{c.name}** ({c.land}) — {c.tourcharakter}. {c.beschreibung[:120]}")
    lines.append("")

    try:
        if path.exists():
            async with aiofiles.open(path, "a", encoding="utf-8") as f:
                await f.write("\n".join(lines))
        else:
            async with aiofiles.open(path, "w", encoding="utf-8") as f:
                await f.write("# Discovery-Memory\n\nAutomatisch entdeckte Regionen aus Web-Suchen.\n")
                await f.write("\n".join(lines))
    except Exception as exc:
        logger.debug("Discovery-Memory Schreibfehler: %s", exc)
