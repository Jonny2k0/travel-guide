"""Tests für den Pipeline-Runner — End-to-End."""

import json
from pathlib import Path

from app.models.schemas import AgentContext
from app.services.pipeline import PipelineRunner
from app.storage.file_storage import FileStorage


async def _seed_data(storage: FileStorage):
    """Seed-Daten für einen kompletten Pipeline-Durchlauf."""
    await storage.write_json("profile", "user_profile", {
        "dauerhafte_regeln": [],
        "session_wuensche": {},
        "lernvorschlaege": [],
    })
    catalog_path = Path("data/region_catalog/region_catalog.json")
    if catalog_path.exists():
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
    else:
        data = [
            {
                "name": "Lofoten", "land": "Norwegen",
                "beschreibung": "Fjorde", "tourcharakter": "alpin",
                "tags": ["abgelegen"], "beste_monate": [6, 7, 8],
                "akzeptable_monate": [5, 9], "anreise_hub": "Bodø",
            },
        ]
    await storage.write_json("region_catalog", "region_catalog", data)


async def test_full_pipeline_end_to_end(tmp_storage: FileStorage):
    """Kompletter Pipeline-Durchlauf: alle 8 Agents liefern Ergebnisse."""
    await tmp_storage.ensure_dirs()
    await _seed_data(tmp_storage)

    runner = PipelineRunner(storage=tmp_storage)
    context = AgentContext(
        raw_input={
            "freitext": "Wandern ab Oldenburg, Ende Juni, 5 Tage",
            "modus": "planung",
        }
    )

    result = await runner.run(context)

    # Keine Agents übersprungen
    assert len(result.skipped_agents) == 0

    # IntakeAgent → SessionRequest
    assert result.session_request is not None
    assert result.session_request.startort == "Oldenburg"

    # PreferenceAgent → Preferences
    assert result.preferences is not None

    # RegionAgent → Kandidaten
    assert len(result.region_candidates) > 0

    # SeasonAgent → Bewertungen
    assert len(result.season_assessments) == len(result.region_candidates)

    # TransportAgent → Optionen pro Region
    assert len(result.transport_options) > 0

    # BookingValidationAgent → Assessments
    assert len(result.booking_assessments) > 0

    # RankingAgent → Ranked Proposals
    assert len(result.ranked_proposals) > 0
    # Top-3 sollten existieren (wenn genug nicht-verworfene Regionen)
    top3 = [r for r in result.ranked_proposals if r.rang <= 3]
    assert len(top3) >= 1  # Mindestens 1 Vorschlag

    # LoggingAgent → SessionLog + Dateien gespeichert
    assert result.session_log is not None
    assert result.session_log.datum is not None
    assert len(result.session_log.ergebnisse) > 0

    # Session-Dateien prüfen
    session_json = await tmp_storage.read_json("sessions", result.session_id)
    assert session_json is not None
    session_md = await tmp_storage.read_markdown("sessions", result.session_id)
    assert session_md is not None
    assert "Top-Vorschläge" in session_md


async def test_top_proposals_are_ranked(tmp_storage: FileStorage):
    """Vorschläge sind nach Score sortiert."""
    await tmp_storage.ensure_dirs()
    await _seed_data(tmp_storage)

    runner = PipelineRunner(storage=tmp_storage)
    context = AgentContext(
        raw_input={
            "freitext": "Trekking ab Oldenburg, Mitte Juli, eine Woche",
            "modus": "planung",
        }
    )

    result = await runner.run(context)

    scores = [r.punktzahl for r in result.ranked_proposals]
    assert scores == sorted(scores, reverse=True), "Proposals sollten nach Score absteigend sortiert sein"


async def test_pipeline_stops_on_follow_up_questions(tmp_storage: FileStorage):
    """Bei fehlenden Pflichtfeldern stoppt die Pipeline mit Rückfragen."""
    await tmp_storage.ensure_dirs()
    runner = PipelineRunner(storage=tmp_storage)
    context = AgentContext(
        raw_input={"freitext": "wandern 5 Tage", "modus": "planung"}
    )

    result = await runner.run(context)

    assert result.follow_up_questions
    assert result.session_request is None
    assert len(result.skipped_agents) == 0
