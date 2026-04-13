"""RegionAgent – Kandidatenregionen vorschlagen.

Verantwortung:
  - Kandidatenregionen aus dem internen Katalog vorschlagen
  - Präferenzen und Session-Wünsche berücksichtigen
  - kontrastierende Alternativen erzeugen
  - ~10 Kandidaten generieren, die dann von Season/Transport bewertet werden

Der Agent arbeitet katalogbasiert: data/region_catalog/region_catalog.json
enthält Regionen mit Tags, besten Monaten und Tourcharakter. Später
kann der Katalog durch LLM-Recherche dynamisch erweitert werden.
"""

from __future__ import annotations

import random
from datetime import date

from pydantic import BaseModel, Field

import logging

from app.agents.base import BaseAgent
from app.agents.region_llm import suggest_regions_llm
from app.agents.region_web_search import search_hidden_gems
from app.models.schemas import AgentContext, RegionCandidate

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internes Katalog-Modell (reichhaltiger als RegionCandidate)
# ---------------------------------------------------------------------------

class TrailInfo(BaseModel):
    """Konkrete Tour/Trail-Daten für eine Region."""
    name: str
    distanz_km: float
    dauer_tage: int
    hoehenmeter_auf: int = 0
    hoehenmeter_ab: int = 0
    hoechster_punkt_m: int | None = None
    beschreibung: str = ""
    etappen: list[str] = Field(default_factory=list)
    schwierigkeit: str = "mittel"


class CatalogEntry(BaseModel):
    """Ein Eintrag aus dem Regionen-Katalog."""
    name: str
    land: str
    beschreibung: str
    tourcharakter: str
    tags: list[str] = Field(default_factory=list)
    beste_monate: list[int] = Field(default_factory=list)
    akzeptable_monate: list[int] = Field(default_factory=list)
    anreise_hub: str = ""
    schwierigkeit: str = "mittel"
    images: list[str] = Field(default_factory=list)
    image_url: str | None = None  # Legacy, Fallback
    trails: list[TrailInfo] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class RegionAgent(BaseAgent):

    name = "RegionAgent"

    async def run(self, context: AgentContext) -> AgentContext:
        catalog = await self._load_catalog(context)
        if not catalog:
            context.warnings.append("Regionen-Katalog ist leer")
            return context

        req = context.session_request
        prefs = context.preferences

        # --- Scoring: jede Region bewerten ---
        scored: list[tuple[float, CatalogEntry]] = []
        for entry in catalog:
            score = self._score(entry, req, prefs)
            scored.append((score, entry))

        scored.sort(key=lambda x: x[0], reverse=True)

        # --- Top ~8 + bis zu 2 kontrastierende Außenseiter ---
        top = scored[:8]
        rest = scored[8:]

        candidates: list[RegionCandidate] = []
        top_tags = set()
        for _, entry in top:
            candidates.append(self._to_candidate(entry))
            top_tags.update(entry.tags)

        # Kontrast-Alternativen: Regionen die wenig Tag-Overlap mit den Top haben
        for _, entry in rest:
            if len(candidates) >= 10:
                break
            entry_tags = set(entry.tags)
            overlap = len(entry_tags & top_tags)
            if overlap <= 1:
                c = self._to_candidate(entry)
                c.kontrast_zu = candidates[0].name if candidates else None
                candidates.append(c)

        # --- LLM + Hidden Gems parallel ---
        import asyncio
        llm_task = self._llm_suggestions(context, catalog)
        gems_task = self._hidden_gems(context, catalog)
        llm_candidates, gem_candidates = await asyncio.gather(
            llm_task, gems_task, return_exceptions=True,
        )

        existing_names = {c.name for c in candidates}

        # LLM-Vorschläge
        if isinstance(llm_candidates, list):
            for c in llm_candidates:
                if c.name not in existing_names and len(candidates) < 14:
                    candidates.append(c)
                    existing_names.add(c.name)
                    logger.info("LLM-Vorschlag: %s", c.name)

        # Hidden Gems aus Web-Suche
        if isinstance(gem_candidates, list):
            for c in gem_candidates:
                if c.name not in existing_names and len(candidates) < 14:
                    candidates.append(c)
                    existing_names.add(c.name)
                    logger.info("Hidden Gem: %s (%s)", c.name, c.land)

        # --- Trails dynamisch recherchieren für Kandidaten ohne Katalog-Trails ---
        cat_lookup = {e.name: e for e in catalog}
        await self._enrich_trails(candidates, cat_lookup)

        context.region_candidates = candidates
        return context

    async def _enrich_trails(
        self,
        candidates: list[RegionCandidate],
        catalog_lookup: dict[str, CatalogEntry],
    ) -> None:
        """Recherchiert dynamisch Trails für Regionen die keine Katalog-Trails haben."""
        import asyncio
        from app.agents.trail_search import search_trails_for_region

        tasks = []
        task_indices = []

        for i, c in enumerate(candidates):
            entry = catalog_lookup.get(c.name)
            has_catalog_trails = entry and entry.trails
            # Auch für Katalog-Regionen suchen um mehr Optionen zu finden
            if not has_catalog_trails:
                tasks.append(search_trails_for_region(c.name, c.land))
                task_indices.append(i)

        if not tasks:
            return

        results = await asyncio.gather(*tasks, return_exceptions=True)
        for idx, result in zip(task_indices, results):
            if isinstance(result, list) and result:
                # Neue Trails zu bestehenden hinzufügen (keine Duplikate)
                existing_names = {t.name.lower() for t in candidates[idx].trails}
                for trail in result:
                    if trail.name.lower() not in existing_names:
                        candidates[idx].trails.append(trail)
                        existing_names.add(trail.name.lower())
                        logger.info("Trail recherchiert: %s → %s", candidates[idx].name, trail.name)

    # ------------------------------------------------------------------
    # Scoring-Heuristik
    # ------------------------------------------------------------------

    def _score(
        self,
        entry: CatalogEntry,
        req,
        prefs,
    ) -> float:
        """Berechnet einen Relevanz-Score für eine Katalog-Region."""
        score = 0.0

        # Saison-Fit (grobes Vorfiltern — SeasonAgent macht die Detailarbeit)
        if req and req.reisezeitraum_von:
            monat = req.reisezeitraum_von.month
            if monat in entry.beste_monate:
                score += 3.0
            elif monat in entry.akzeptable_monate:
                score += 1.5

        # Tag-Matching gegen Präferenzen
        if prefs:
            freitext = prefs.session_wuensche.get("freitext", "").lower()
            for tag in entry.tags:
                if tag in freitext:
                    score += 1.0

            # Dauerpräferenzen checken
            for regel in prefs.dauerhafte_regeln:
                regel_lower = regel.regel.lower()
                for tag in entry.tags:
                    if tag in regel_lower:
                        score += 0.5

        # Abgelegene Regionen leicht bevorzugen (aus Interview: abgelegen ist attraktiv)
        if "abgelegen" in entry.tags:
            score += 0.5
        if "wildnis" in entry.tags:
            score += 0.3

        # Leichte Zufallskomponente für Vielfalt
        score += random.uniform(0, 0.3)

        return score

    # ------------------------------------------------------------------
    # Hilfsmethoden
    # ------------------------------------------------------------------

    async def _llm_suggestions(
        self, context: AgentContext, catalog: list[CatalogEntry]
    ) -> list[RegionCandidate]:
        """Fragt Claude nach zusätzlichen Regionen-Vorschlägen."""
        req = context.session_request
        prefs = context.preferences
        if not req:
            return []

        # Wünsche zusammenfassen
        parts = []
        if req.freitext:
            parts.append(req.freitext)
        if req.reisezeitraum_von:
            parts.append(f"Zeitraum: {req.reisezeitraum_von}")
        if req.reisedauer_tage:
            parts.append(f"Dauer: {req.reisedauer_tage} Tage")
        if prefs:
            for r in prefs.dauerhafte_regeln:
                parts.append(f"Präferenz: {r.regel}")

        wishes = ". ".join(parts) if parts else "Mehrtägige Trekkingtour in Europa"
        catalog_names = [e.name for e in catalog]

        result = await suggest_regions_llm(wishes, catalog_names)
        return result or []

    async def _hidden_gems(
        self, context: AgentContext, catalog: list[CatalogEntry]
    ) -> list[RegionCandidate]:
        """Sucht im Web nach Hidden-Gem Regionen."""
        req = context.session_request
        if not req:
            return []

        parts = []
        if req.freitext:
            parts.append(req.freitext)
        if req.reisezeitraum_von:
            parts.append(f"Zeitraum: {req.reisezeitraum_von}")
        if req.reisedauer_tage:
            parts.append(f"Dauer: {req.reisedauer_tage} Tage")

        wishes = ". ".join(parts) if parts else "Mehrtägige Trekkingtour Europa"
        known = [e.name for e in catalog]

        return await search_hidden_gems(wishes, known)

    async def _load_catalog(self, context: AgentContext) -> list[CatalogEntry]:
        """Lädt den Regionen-Katalog aus dem Storage."""
        if not context.storage:
            return []
        data = await context.storage.read_json("region_catalog", "region_catalog")
        if not data or not isinstance(data, list):
            return []
        return [CatalogEntry.model_validate(entry) for entry in data]

    @staticmethod
    def _to_candidate(entry: CatalogEntry) -> RegionCandidate:
        from app.models.schemas import TrailSummary
        trails = [
            TrailSummary(
                name=t.name, distanz_km=t.distanz_km, dauer_tage=t.dauer_tage,
                hoehenmeter_auf=t.hoehenmeter_auf, hoehenmeter_ab=t.hoehenmeter_ab,
                hoechster_punkt_m=t.hoechster_punkt_m, beschreibung=t.beschreibung,
                etappen=t.etappen, schwierigkeit=t.schwierigkeit,
            )
            for t in entry.trails
        ]
        # images Array mit Fallback auf legacy image_url
        imgs = entry.images if entry.images else ([entry.image_url] if entry.image_url else [])
        return RegionCandidate(
            name=entry.name,
            land=entry.land,
            beschreibung=entry.beschreibung,
            tourcharakter=entry.tourcharakter,
            images=imgs,
            trails=trails,
        )
