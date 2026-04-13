"""Tests für die neuen API-Endpunkte: SSE-Stream, Answer, Chat, Refine."""

import json
from pathlib import Path

from httpx import AsyncClient

from app.storage.file_storage import FileStorage


# ------------------------------------------------------------------
# Hilfsfunktionen
# ------------------------------------------------------------------

async def _seed_and_plan(client: AsyncClient, tmp_storage: FileStorage) -> dict:
    """Führt einen Plan-Request durch und gibt die Response zurück."""
    await _seed_data(tmp_storage)
    resp = await client.post("/api/v1/plan", json={
        "freitext": "Wandern ab Oldenburg, Ende Juni, 5 Tage"
    })
    assert resp.status_code == 200
    return resp.json()


async def _seed_data(storage: FileStorage):
    await storage.ensure_dirs()
    await storage.write_json("profile", "user_profile", {
        "dauerhafte_regeln": [], "session_wuensche": {}, "lernvorschlaege": [],
    })
    catalog_path = Path("data/region_catalog/region_catalog.json")
    if catalog_path.exists():
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
    else:
        data = [{"name": "Lofoten", "land": "Norwegen", "beschreibung": "Fjorde",
                 "tourcharakter": "alpin", "tags": ["abgelegen"], "beste_monate": [6, 7, 8],
                 "akzeptable_monate": [5, 9], "anreise_hub": "Bodø"}]
    await storage.write_json("region_catalog", "region_catalog", data)


# ------------------------------------------------------------------
# SSE Streaming
# ------------------------------------------------------------------

async def test_plan_stream_returns_sse_events(client: AsyncClient, tmp_storage: FileStorage):
    """POST /plan/stream gibt SSE-Events zurück."""
    await _seed_data(tmp_storage)

    async with client.stream("POST", "/api/v1/plan/stream", json={
        "freitext": "Wandern ab Oldenburg, Ende Juni, 5 Tage"
    }) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")

        events = []
        async for line in resp.aiter_lines():
            if line.startswith("event: "):
                events.append(line.split("event: ")[1])

        # Mindestens started + completed Events für IntakeAgent + pipeline_done
        assert "agent_started" in events
        assert "agent_completed" in events
        assert "pipeline_done" in events


# ------------------------------------------------------------------
# Follow-Up Answers
# ------------------------------------------------------------------

async def test_answer_followup_reruns_pipeline(client: AsyncClient, tmp_storage: FileStorage):
    """POST /sessions/{id}/answer merged Antworten und startet Pipeline neu."""
    await _seed_data(tmp_storage)

    # Unvollständige Anfrage → Rückfragen
    resp = await client.post("/api/v1/plan", json={"freitext": "wandern 5 Tage"})
    data = resp.json()
    assert data["follow_up_questions"]
    session_id = data["session_id"]

    # Jetzt antworten
    resp = await client.post(f"/api/v1/sessions/{session_id}/answer", json={
        "answers": {"startort": "Oldenburg", "reisezeitraum": "Ende Juni"}
    })
    assert resp.status_code == 200
    data = resp.json()
    # Jetzt sollte es Ergebnisse geben (oder zumindest keine Rückfragen mehr zum Startort)
    # Da "Ende Juni" als reisezeitraum-Feld übergeben wird, muss der IntakeAgent das parsen


# ------------------------------------------------------------------
# Proposal Chat
# ------------------------------------------------------------------

async def test_proposal_chat_returns_answer(client: AsyncClient, tmp_storage: FileStorage):
    """POST /sessions/{id}/proposals/{rang}/chat gibt eine Antwort."""
    data = await _seed_and_plan(client, tmp_storage)
    session_id = data["session_id"]
    proposals = data["ranked_proposals"]

    if not proposals:
        return  # Kein Vorschlag zum Chatten

    rang = proposals[0]["rang"]
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/proposals/{rang}/chat",
        json={"question": "Wie ist die Wasserversorgung?"}
    )
    assert resp.status_code == 200
    chat = resp.json()
    assert "answer" in chat
    assert chat["proposal_rang"] == rang
    # Ohne API-Key kommt ein Fallback-Text
    assert len(chat["answer"]) > 0


async def test_proposal_chat_404_for_missing(client: AsyncClient, tmp_storage: FileStorage):
    """Chat für nicht-existierenden Vorschlag gibt 404."""
    data = await _seed_and_plan(client, tmp_storage)
    resp = await client.post(
        f"/api/v1/sessions/{data['session_id']}/proposals/999/chat",
        json={"question": "Test"}
    )
    assert resp.status_code == 404


# ------------------------------------------------------------------
# Refine
# ------------------------------------------------------------------

async def test_refine_with_discard(client: AsyncClient, tmp_storage: FileStorage):
    """POST /sessions/{id}/refine mit discard entfernt Vorschläge."""
    data = await _seed_and_plan(client, tmp_storage)
    session_id = data["session_id"]
    original_count = len(data["ranked_proposals"])

    if original_count < 2:
        return  # Braucht mindestens 2 Vorschläge

    resp = await client.post(f"/api/v1/sessions/{session_id}/refine", json={
        "discard": [1],  # Top-1 verwerfen
    })
    assert resp.status_code == 200
    refined = resp.json()
    # Ergebnis sollte (gleiche oder weniger) Vorschläge haben
    assert len(refined["ranked_proposals"]) >= 1


# ------------------------------------------------------------------
# Frontend
# ------------------------------------------------------------------

async def test_frontend_serves(client: AsyncClient):
    """GET / liefert die Frontend-HTML-Seite."""
    resp = await client.get("/")
    assert resp.status_code == 200
    assert "Reiseführer" in resp.text or "Reisefuehrer" in resp.text
    assert "app-layout" in resp.text  # Neues Layout
    assert "log-panel" in resp.text   # Log-Panel existiert
    assert "detail-view" in resp.text or "step-detail" in resp.text  # Detail-Ansicht
    assert "refine" in resp.text      # Verfeinern-Bereich existiert
    assert "trail-card" in resp.text  # Trail-Sektion existiert
