"""Tests für den SeasonAgent."""

from datetime import date

from app.agents.season import SeasonAgent
from app.models.schemas import AgentContext, RegionCandidate, SessionRequest
from app.storage.file_storage import FileStorage


async def test_best_season_scores_high(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await _seed_catalog(tmp_storage)

    agent = SeasonAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisezeitraum_von=date(2026, 7, 10),
            reisezeitraum_bis=date(2026, 7, 20),
        ),
        region_candidates=[
            RegionCandidate(
                name="Lofoten", land="Norwegen",
                beschreibung="Fjorde", tourcharakter="alpin",
            ),
        ],
    )

    result = await agent.run(context)
    assert len(result.season_assessments) == 1
    assessment = result.season_assessments[0]
    assert assessment.region == "Lofoten"
    assert assessment.eignung >= 0.8  # Juli = beste Saison
    assert "optimal" in assessment.warum_jetzt.lower() or "beste" in assessment.warum_jetzt.lower()


async def test_off_season_scores_low(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await _seed_catalog(tmp_storage)

    agent = SeasonAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisezeitraum_von=date(2026, 12, 1),
            reisezeitraum_bis=date(2026, 12, 10),
        ),
        region_candidates=[
            RegionCandidate(
                name="Lofoten", land="Norwegen",
                beschreibung="Fjorde", tourcharakter="alpin",
            ),
        ],
    )

    result = await agent.run(context)
    assessment = result.season_assessments[0]
    assert assessment.eignung < 0.3  # Dezember ist weder best noch akzeptabel
    assert assessment.alternatives_fenster is not None


async def test_acceptable_season_scores_medium(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await _seed_catalog(tmp_storage)

    agent = SeasonAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisezeitraum_von=date(2026, 9, 1),
            reisezeitraum_bis=date(2026, 9, 10),
        ),
        region_candidates=[
            RegionCandidate(
                name="Lofoten", land="Norwegen",
                beschreibung="Fjorde", tourcharakter="alpin",
            ),
        ],
    )

    result = await agent.run(context)
    assessment = result.season_assessments[0]
    assert 0.4 <= assessment.eignung <= 0.8  # September = akzeptabel


async def test_multiple_regions_assessed(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await _seed_catalog(tmp_storage)

    agent = SeasonAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Berlin",
            reisezeitraum_von=date(2026, 7, 1),
        ),
        region_candidates=[
            RegionCandidate(name="Lofoten", land="Norwegen", beschreibung="X", tourcharakter="alpin"),
            RegionCandidate(name="Sächsische Schweiz", land="Deutschland", beschreibung="Y", tourcharakter="Sandstein"),
            RegionCandidate(name="Teneriffa (Teno / Anaga)", land="Spanien (Kanaren)", beschreibung="Z", tourcharakter="subtropisch"),
        ],
    )

    result = await agent.run(context)
    assert len(result.season_assessments) == 3
    regions = {a.region for a in result.season_assessments}
    assert "Lofoten" in regions
    assert "Sächsische Schweiz" in regions


async def test_provides_alternative_window(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await _seed_catalog(tmp_storage)

    agent = SeasonAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Oldenburg",
            reisezeitraum_von=date(2026, 3, 1),
            reisezeitraum_bis=date(2026, 3, 10),
        ),
        region_candidates=[
            RegionCandidate(
                name="Hardangervidda", land="Norwegen",
                beschreibung="Hochebene", tourcharakter="weit",
            ),
        ],
    )

    result = await agent.run(context)
    assessment = result.season_assessments[0]
    # März ist nicht in beste_monate (7,8) und nicht in akzeptable (6,9)
    assert assessment.alternatives_fenster is not None
    assert "Juli" in assessment.alternatives_fenster or "August" in assessment.alternatives_fenster


async def test_unknown_region_gets_neutral_assessment(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await _seed_catalog(tmp_storage)

    agent = SeasonAgent()
    context = AgentContext(
        storage=tmp_storage,
        session_request=SessionRequest(
            startort="Berlin",
            reisezeitraum_von=date(2026, 7, 1),
        ),
        region_candidates=[
            RegionCandidate(
                name="Unbekannte Region", land="Irgendwo",
                beschreibung="Test", tourcharakter="Test",
            ),
        ],
    )

    result = await agent.run(context)
    assert result.season_assessments[0].eignung == 0.5


# ------------------------------------------------------------------
# Hilfsfunktionen
# ------------------------------------------------------------------

async def _seed_catalog(storage: FileStorage):
    import json
    from pathlib import Path

    catalog_path = Path("data/region_catalog/region_catalog.json")
    if catalog_path.exists():
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
    else:
        data = [
            {
                "name": "Lofoten", "land": "Norwegen",
                "beschreibung": "Fjorde", "tourcharakter": "alpin",
                "tags": ["abgelegen", "alpin"], "beste_monate": [6, 7, 8],
                "akzeptable_monate": [5, 9], "anreise_hub": "Bodø",
            },
        ]
    await storage.write_json("region_catalog", "region_catalog", data)
