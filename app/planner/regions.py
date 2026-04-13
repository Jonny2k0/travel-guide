"""Regionen-Kandidaten finden — Katalog + LLM + Hidden-Gems parallel.

Drei Quellen werden via ``asyncio.gather`` gleichzeitig angezapft:
  1. ``score_catalog`` — statische Regionen aus dem JSON-Katalog, scored und sortiert (sync, pure)
  2. ``suggest_regions_llm`` — Claude-API für kreative Vorschläge (async LLM)
  3. ``search_hidden_gems`` — Web-Search für Nischen-Regionen (async HTTP)

Danach: Dedup über Name, Trail-Enrichment für Kandidaten ohne Katalog-Trails
(ebenfalls parallel via ``gather``).
"""

from __future__ import annotations

import asyncio
import logging
import random

from app.agents.region_llm import suggest_regions_llm
from app.agents.region_web_search import search_hidden_gems
from app.agents.trail_search import search_trails_for_region
from app.models.schemas import RegionCandidate, SessionRequest, UserPreferences
from app.planner.catalog import CatalogEntry

logger = logging.getLogger(__name__)

MAX_CATALOG_TOP = 8
MAX_CATALOG_KONTRAST = 2
MAX_TOTAL_CANDIDATES = 14


async def find_regions(
    catalog: list[CatalogEntry],
    session: SessionRequest,
    prefs: UserPreferences,
) -> list[RegionCandidate]:
    """Regionen-Kandidaten aus allen drei Quellen, dedupliziert."""
    if not catalog:
        logger.warning("regions: catalog ist leer")

    # Drei Quellen PARALLEL
    wishes = _wishes_text(session, prefs)
    known_names = [e.name for e in catalog]

    catalog_task = asyncio.to_thread(score_catalog, catalog, session, prefs)
    llm_task = _safe_gather(suggest_regions_llm(wishes, known_names))
    gems_task = _safe_gather(search_hidden_gems(wishes, known_names))

    catalog_candidates, llm_candidates, gem_candidates = await asyncio.gather(
        catalog_task, llm_task, gems_task
    )

    candidates: list[RegionCandidate] = list(catalog_candidates)
    existing = {c.name for c in candidates}

    for source_name, source in [("LLM", llm_candidates), ("HiddenGem", gem_candidates)]:
        for c in source:
            if len(candidates) >= MAX_TOTAL_CANDIDATES:
                break
            if c.name not in existing:
                candidates.append(c)
                existing.add(c.name)
                logger.info("regions: %s-Vorschlag %s", source_name, c.name)

    # Trail-Enrichment parallel für Kandidaten ohne Katalog-Trails
    catalog_lookup = {e.name: e for e in catalog}
    await _enrich_trails(candidates, catalog_lookup)

    return candidates


# ---------------------------------------------------------------------------
# Catalog scoring (pure, synchron)
# ---------------------------------------------------------------------------


def score_catalog(
    catalog: list[CatalogEntry],
    session: SessionRequest,
    prefs: UserPreferences,
) -> list[RegionCandidate]:
    """Top-N + Kontrast-Alternativen aus dem statischen Katalog.

    Synchrone pure function — für parallele Ausführung via ``asyncio.to_thread``
    aus ``find_regions`` aufgerufen.
    """
    scored = [(_score_entry(e, session, prefs), e) for e in catalog]
    scored.sort(key=lambda x: x[0], reverse=True)

    top = scored[:MAX_CATALOG_TOP]
    rest = scored[MAX_CATALOG_TOP:]

    candidates: list[RegionCandidate] = []
    top_tags: set[str] = set()
    for _, entry in top:
        candidates.append(entry.to_candidate())
        top_tags.update(entry.tags)

    # Kontrast: Regionen mit wenig Tag-Überschneidung zu den Top
    for _, entry in rest:
        if len(candidates) >= MAX_CATALOG_TOP + MAX_CATALOG_KONTRAST:
            break
        overlap = len(set(entry.tags) & top_tags)
        if overlap <= 1:
            c = entry.to_candidate()
            c.kontrast_zu = candidates[0].name if candidates else None
            candidates.append(c)

    return candidates


def _score_entry(
    entry: CatalogEntry, session: SessionRequest, prefs: UserPreferences
) -> float:
    score = 0.0

    if session.reisezeitraum_von:
        monat = session.reisezeitraum_von.month
        if monat in entry.beste_monate:
            score += 3.0
        elif monat in entry.akzeptable_monate:
            score += 1.5

    freitext = prefs.session_wuensche.get("freitext", "").lower()
    for tag in entry.tags:
        if tag in freitext:
            score += 1.0

    for regel in prefs.dauerhafte_regeln:
        regel_lower = regel.regel.lower()
        for tag in entry.tags:
            if tag in regel_lower:
                score += 0.5

    if "abgelegen" in entry.tags:
        score += 0.5
    if "wildnis" in entry.tags:
        score += 0.3

    score += random.uniform(0, 0.3)  # Vielfalt
    return score


# ---------------------------------------------------------------------------
# Trail enrichment (parallel)
# ---------------------------------------------------------------------------


async def _enrich_trails(
    candidates: list[RegionCandidate], catalog_lookup: dict[str, CatalogEntry]
) -> None:
    """Für Kandidaten ohne Katalog-Trails: Trails dynamisch suchen. In-place Mutation."""
    tasks = []
    targets: list[RegionCandidate] = []

    for c in candidates:
        entry = catalog_lookup.get(c.name)
        if not (entry and entry.trails):
            tasks.append(search_trails_for_region(c.name, c.land))
            targets.append(c)

    if not tasks:
        return

    results = await asyncio.gather(*tasks, return_exceptions=True)
    for candidate, result in zip(targets, results):
        if not isinstance(result, list):
            continue
        existing_names = {t.name.lower() for t in candidate.trails}
        for trail in result:
            if trail.name.lower() not in existing_names:
                candidate.trails.append(trail)
                existing_names.add(trail.name.lower())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _wishes_text(session: SessionRequest, prefs: UserPreferences) -> str:
    parts: list[str] = []
    if session.freitext:
        parts.append(session.freitext)
    if session.reisezeitraum_von:
        parts.append(f"Zeitraum: {session.reisezeitraum_von}")
    if session.reisedauer_tage:
        parts.append(f"Dauer: {session.reisedauer_tage} Tage")
    for rule in prefs.dauerhafte_regeln:
        parts.append(f"Präferenz: {rule.regel}")
    return ". ".join(parts) if parts else "Mehrtägige Trekkingtour in Europa"


async def _safe_gather(coro) -> list[RegionCandidate]:
    """LLM-/Web-Fehler auf leere Liste abbilden."""
    try:
        result = await coro
        return result if isinstance(result, list) else []
    except Exception as exc:
        logger.warning("regions: external source failed: %s", exc)
        return []
