"""Unit-Tests für regions.py (neu in app/planner/)."""

from __future__ import annotations

import random
from datetime import date

import pytest

from app.models.schemas import (
    PreferenceRule,
    RegionCandidate,
    SessionRequest,
    TrailSummary,
    UserPreferences,
)
from app.planner import regions
from app.planner.catalog import CatalogEntry, TrailInfo
from app.planner.regions import find_regions, score_catalog


@pytest.fixture(autouse=True)
def deterministic_random():
    """Zufallskomponente im Scoring ausschalten, damit Tests stabil sind."""
    random.seed(42)


@pytest.fixture(autouse=True)
def no_external_calls(monkeypatch):
    """Default: LLM + Web + Trail-Search return leer. Tests können überschreiben."""

    async def _empty(*a, **kw):
        return []

    monkeypatch.setattr(regions, "suggest_regions_llm", _empty)
    monkeypatch.setattr(regions, "search_hidden_gems", _empty)
    monkeypatch.setattr(regions, "search_trails_for_region", _empty)


def _entry(
    name: str,
    *,
    best: list[int] | None = None,
    ok_months: list[int] | None = None,
    tags: list[str] | None = None,
    trails: list[TrailInfo] | None = None,
) -> CatalogEntry:
    return CatalogEntry(
        name=name,
        land="X",
        beschreibung="",
        tourcharakter="",
        beste_monate=best or [],
        akzeptable_monate=ok_months or [],
        tags=tags or [],
        trails=trails or [],
    )


def _session(month: int = 7, freitext: str = "") -> SessionRequest:
    return SessionRequest(
        startort="Berlin",
        reisezeitraum_von=date(2026, month, 1),
        freitext=freitext,
    )


def _prefs(freitext: str = "", rules: list[str] | None = None) -> UserPreferences:
    return UserPreferences(
        dauerhafte_regeln=[
            PreferenceRule(regel=r, begruendung="") for r in (rules or [])
        ],
        session_wuensche={"freitext": freitext} if freitext else {},
    )


class TestScoreCatalog:
    def test_best_month_ranks_higher_than_off_season(self):
        catalog = [
            _entry("Sommer", best=[7]),
            _entry("Winter", best=[1]),
        ]
        result = score_catalog(catalog, _session(month=7), _prefs())
        assert result[0].name == "Sommer"

    def test_freitext_tag_match_boosts(self):
        catalog = [
            _entry("Tagged", tags=["abgelegen", "wildnis"]),
            _entry("Neutral"),
        ]
        result = score_catalog(
            catalog, _session(freitext="abgelegen"), _prefs("abgelegen")
        )
        assert result[0].name == "Tagged"

    def test_abgelegen_tag_receives_bonus(self):
        catalog = [
            _entry("A", tags=["abgelegen"]),
            _entry("B"),
        ]
        # Ohne Session-Match sollte A trotzdem leicht vorne sein
        result = score_catalog(catalog, _session(month=1), _prefs())
        assert result[0].name == "A"

    def test_kontrast_candidates_marked(self):
        # 8 Top-Kandidaten mit hohem Score (abgelegen-Bonus) + 1 kontrastierend
        # ohne Bonus — damit Kontrast garantiert in "rest" landet.
        catalog = [_entry(f"T{i}", tags=["alpin", "abgelegen"]) for i in range(8)]
        catalog.append(_entry("Kontrast", tags=["küste"]))

        result = score_catalog(catalog, _session(), _prefs())
        kontrast = [c for c in result if c.kontrast_zu is not None]
        assert len(kontrast) >= 1
        assert any(c.name == "Kontrast" for c in kontrast)

    def test_output_is_region_candidate(self):
        catalog = [_entry("A")]
        result = score_catalog(catalog, _session(), _prefs())
        assert isinstance(result[0], RegionCandidate)
        assert result[0].name == "A"


class TestFindRegionsIntegration:
    async def test_empty_catalog_returns_empty(self):
        result = await find_regions([], _session(), _prefs())
        assert result == []

    async def test_basic_catalog_pipeline(self):
        catalog = [_entry(f"R{i}", best=[7]) for i in range(3)]
        result = await find_regions(catalog, _session(), _prefs())
        assert len(result) == 3
        assert {c.name for c in result} == {"R0", "R1", "R2"}

    async def test_llm_candidates_merged(self, monkeypatch):
        async def fake_llm(wishes, known):
            return [
                RegionCandidate(
                    name="LLM-Vorschlag",
                    land="IT",
                    beschreibung="",
                    tourcharakter="",
                )
            ]

        monkeypatch.setattr(regions, "suggest_regions_llm", fake_llm)

        catalog = [_entry("Basis", best=[7])]
        result = await find_regions(catalog, _session(), _prefs())
        assert {c.name for c in result} == {"Basis", "LLM-Vorschlag"}

    async def test_duplicate_names_deduplicated(self, monkeypatch):
        # LLM schlägt einen Namen vor der schon im Katalog ist
        async def dup_llm(wishes, known):
            return [
                RegionCandidate(
                    name="Basis", land="X", beschreibung="", tourcharakter=""
                )
            ]

        monkeypatch.setattr(regions, "suggest_regions_llm", dup_llm)

        catalog = [_entry("Basis", best=[7])]
        result = await find_regions(catalog, _session(), _prefs())
        assert len(result) == 1

    async def test_llm_failure_tolerated(self, monkeypatch):
        async def broken_llm(*a, **kw):
            raise RuntimeError("API down")

        monkeypatch.setattr(regions, "suggest_regions_llm", broken_llm)

        catalog = [_entry("Basis", best=[7])]
        result = await find_regions(catalog, _session(), _prefs())
        assert len(result) == 1  # Katalog läuft durch trotz LLM-Fehler

    async def test_respects_max_total_candidates(self, monkeypatch):
        # 20 LLM-Kandidaten, sollte auf MAX_TOTAL_CANDIDATES gekürzt werden
        async def many_llm(wishes, known):
            return [
                RegionCandidate(
                    name=f"LLM{i}", land="X", beschreibung="", tourcharakter=""
                )
                for i in range(20)
            ]

        monkeypatch.setattr(regions, "suggest_regions_llm", many_llm)

        catalog = [_entry(f"K{i}", best=[7]) for i in range(5)]
        result = await find_regions(catalog, _session(), _prefs())
        assert len(result) <= regions.MAX_TOTAL_CANDIDATES

    async def test_trails_enriched_for_non_catalog_regions(self, monkeypatch):
        async def fake_trails(name, land):
            return [
                TrailSummary(name=f"Trail von {name}", distanz_km=10, dauer_tage=1)
            ]

        async def fake_llm(wishes, known):
            return [
                RegionCandidate(
                    name="Neu", land="X", beschreibung="", tourcharakter=""
                )
            ]

        monkeypatch.setattr(regions, "search_trails_for_region", fake_trails)
        monkeypatch.setattr(regions, "suggest_regions_llm", fake_llm)

        catalog = []  # keine Katalog-Regionen → nur LLM-Vorschlag
        result = await find_regions(catalog, _session(), _prefs())
        assert len(result) == 1
        assert len(result[0].trails) == 1
        assert result[0].trails[0].name == "Trail von Neu"

    async def test_catalog_regions_with_trails_not_enriched(self, monkeypatch):
        call_count = {"n": 0}

        async def count_trails(name, land):
            call_count["n"] += 1
            return []

        monkeypatch.setattr(regions, "search_trails_for_region", count_trails)

        catalog = [
            _entry(
                "MitTrails",
                best=[7],
                trails=[TrailInfo(name="T1", distanz_km=10, dauer_tage=1)],
            )
        ]
        await find_regions(catalog, _session(), _prefs())
        assert call_count["n"] == 0
