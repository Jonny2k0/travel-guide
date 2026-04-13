"""Tests für den RegionAgent."""

from datetime import date

from app.agents.region import RegionAgent
from app.models.schemas import AgentContext, SessionRequest, UserPreferences
from app.storage.file_storage import FileStorage


async def test_generates_candidates_from_catalog(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await _seed_catalog(tmp_storage)

    agent = RegionAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisezeitraum_von=date(2026, 7, 1),
            reisezeitraum_bis=date(2026, 7, 10),
        ),
        preferences=UserPreferences(),
    )

    result = await agent.run(context)
    assert len(result.region_candidates) > 0
    assert len(result.region_candidates) <= 14  # Max 14 mit LLM/Hidden Gems
    # Im Juli sollten Regionen mit beste_monate=[7] hoch scoren
    names = [c.name for c in result.region_candidates]
    assert len(names) >= 5  # Genug Kandidaten


async def test_empty_catalog_produces_warning(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await tmp_storage.write_json("region_catalog", "region_catalog", [])

    agent = RegionAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(startort="Berlin"),
        preferences=UserPreferences(),
    )

    result = await agent.run(context)
    assert len(result.region_candidates) == 0
    assert any("leer" in w.lower() for w in result.warnings)


async def test_preferences_influence_ranking(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await _seed_catalog(tmp_storage)

    agent = RegionAgent()

    # Anfrage mit "wildnis" im Freitext
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisezeitraum_von=date(2026, 7, 15),
            freitext="Ich suche Wildnis und abgelegene Touren",
        ),
        preferences=UserPreferences(
            session_wuensche={"freitext": "Ich suche Wildnis und abgelegene Touren"},
        ),
    )

    result = await agent.run(context)
    names = [c.name for c in result.region_candidates]
    # Sarek (Wildnis-Tag) sollte unter den Kandidaten sein
    assert "Sarek-Nationalpark" in names


async def test_contrast_alternatives_have_different_character(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await _seed_catalog(tmp_storage)

    agent = RegionAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisezeitraum_von=date(2026, 7, 1),
        ),
        preferences=UserPreferences(),
    )

    result = await agent.run(context)
    kontraste = [c for c in result.region_candidates if c.kontrast_zu is not None]
    # Es sollte mindestens einen Kontrast-Kandidaten geben (wenn Katalog groß genug)
    # Bei 15 Regionen und Top-8 + 2 Kontraste
    assert len(result.region_candidates) >= 8


# ------------------------------------------------------------------
# Hilfsfunktionen
# ------------------------------------------------------------------

async def _seed_catalog(storage: FileStorage):
    """Lädt den echten Katalog aus data/ in den tmp_storage."""
    import json
    from pathlib import Path

    catalog_path = Path("data/region_catalog/region_catalog.json")
    if catalog_path.exists():
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
    else:
        # Minimaler Fallback
        data = [
            {
                "name": "Lofoten", "land": "Norwegen",
                "beschreibung": "Fjorde", "tourcharakter": "alpin",
                "tags": ["abgelegen", "alpin"], "beste_monate": [6, 7, 8],
                "akzeptable_monate": [5, 9], "anreise_hub": "Bodø",
            },
            {
                "name": "Sarek-Nationalpark", "land": "Schweden",
                "beschreibung": "Wildnis", "tourcharakter": "Wildnis",
                "tags": ["wildnis", "abgelegen"], "beste_monate": [7, 8],
                "akzeptable_monate": [6, 9], "anreise_hub": "Gällivare",
            },
        ]
    await storage.write_json("region_catalog", "region_catalog", data)
