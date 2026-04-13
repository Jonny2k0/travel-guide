"""API-Routen für den Reiseführer."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from starlette.responses import StreamingResponse

from app.api.dependencies import get_pipeline, get_storage
from app.models.api import (
    FollowUpAnswerRequest,
    FollowUpQuestion,
    InterviewMessage,
    InterviewRequest,
    InterviewResponse,
    PlanRequest,
    PlanResponse,
    ProposalChatRequest,
    ProposalChatResponse,
    RefineRequest,
)
from app.models.schemas import AgentContext, RankedProposal, UserPreferences
from app.services.errors import PipelineError
from app.services.pipeline import PipelineRunner
from app.storage.file_storage import FileStorage

router = APIRouter()


# ------------------------------------------------------------------
# Hilfsfunktionen
# ------------------------------------------------------------------

# Rückfrage-Felder (muss mit intake.py _QUESTIONS synchron sein)
_QUESTION_FIELDS = {
    "startort": "Von wo startest du deine Reise? (z.B. 'Oldenburg', 'Berlin')",
    "reisezeitraum": "Wann möchtest du ungefähr reisen? (z.B. 'Ende Juni', '15.-25. Juli')",
}


def _build_raw_input(req: PlanRequest) -> dict[str, str]:
    """Baut raw_input aus einem PlanRequest."""
    raw: dict[str, str] = {"modus": req.modus.value}
    if req.freitext:
        raw["freitext"] = req.freitext
    if req.startort:
        raw["startort"] = req.startort
    if req.reisezeitraum_von:
        raw["reisezeitraum_von"] = req.reisezeitraum_von.isoformat()
    if req.reisezeitraum_bis:
        raw["reisezeitraum_bis"] = req.reisezeitraum_bis.isoformat()
    if req.reisedauer_tage is not None:
        raw["reisedauer_tage"] = str(req.reisedauer_tage)
    return raw


def _build_plan_response(context: AgentContext) -> PlanResponse:
    """Baut eine PlanResponse aus dem AgentContext."""
    # Strukturierte Rückfragen mit Feldnamen
    follow_up_fields = []
    for q in context.follow_up_questions:
        field = next((f for f, text in _QUESTION_FIELDS.items() if text == q), "unknown")
        follow_up_fields.append(FollowUpQuestion(field=field, question=q))

    return PlanResponse(
        session_id=context.session_id,
        ranked_proposals=context.ranked_proposals,
        follow_up_questions=context.follow_up_questions,
        follow_up_fields=follow_up_fields,
        warnings=context.warnings,
    )


async def _save_session(storage: FileStorage, context: AgentContext) -> None:
    """Speichert den Context als Session wenn Ergebnisse vorhanden."""
    if context.session_request:
        await storage.write_json(
            "sessions",
            context.session_id,
            context.model_dump(mode="json", exclude_none=True, exclude={"storage"}),
        )


# ------------------------------------------------------------------
# Health
# ------------------------------------------------------------------


@router.get("/health")
async def health() -> dict:
    from app.llm.client import is_llm_available
    return {"status": "ok", "version": "0.3.0", "llm_available": is_llm_available()}


@router.get("/branch")
async def branch_info() -> dict:
    """Aktueller Git-Branch + Architektur-Info für den Status-Badge im Frontend."""
    from pathlib import Path

    repo_root = Path(__file__).resolve().parent.parent.parent
    head = repo_root / ".git" / "HEAD"

    branch = "unknown"
    if head.exists():
        content = head.read_text(encoding="utf-8").strip()
        if content.startswith("ref: refs/heads/"):
            branch = content.removeprefix("ref: refs/heads/")
        else:
            branch = f"detached@{content[:8]}"

    # Architektur-Zuordnung — Frontend rendert die Details
    if branch == "main":
        architecture = "agent-pipeline"
    elif branch.startswith("refactor/parallel-planner"):
        architecture = "parallel-planner"
    else:
        architecture = "unknown"

    return {"branch": branch, "architecture": architecture}


# ------------------------------------------------------------------
# Settings
# ------------------------------------------------------------------


@router.post("/settings/api-key")
async def set_api_key(body: dict) -> dict:
    """Setzt den Anthropic API-Key zur Laufzeit."""
    import os
    from pathlib import Path
    from app.llm import client as llm_module

    key = body.get("key", "").strip()
    if not key or not key.startswith("sk-ant-"):
        return {"success": False, "error": "Ungültiger Key. Muss mit 'sk-ant-' beginnen."}

    # In Umgebung setzen (sofort wirksam)
    os.environ["ANTHROPIC_API_KEY"] = key

    # Client-Cache zurücksetzen
    llm_module._client = None
    llm_module._client_checked = False

    # Optional: in .env speichern für Persistenz
    env_path = Path(__file__).resolve().parent.parent.parent / ".env"
    try:
        lines = []
        if env_path.exists():
            lines = [l for l in env_path.read_text().splitlines() if not l.startswith("ANTHROPIC_API_KEY")]
        lines.append(f"ANTHROPIC_API_KEY={key}")
        env_path.write_text("\n".join(lines) + "\n")
    except Exception:
        pass  # Nicht kritisch — Key ist trotzdem in-memory aktiv

    available = llm_module.is_llm_available()
    return {"success": available, "llm_available": available}


# ------------------------------------------------------------------
# Interview
# ------------------------------------------------------------------

# In-Memory Interview-Sessions (lightweight, kein Storage nötig)
_interview_sessions: dict[str, "InterviewState"] = {}


@router.post("/interview", response_model=InterviewResponse)
async def interview(
    req: InterviewRequest,
    storage: FileStorage = Depends(get_storage),
) -> InterviewResponse:
    """Führt einen Interview-Schritt durch.

    Erste Nachricht: session_id=null → neues Interview.
    Folgenachrichten: session_id aus vorheriger Antwort.
    """
    from app.agents.interview import InterviewState, interview_step
    from datetime import date

    # Session laden oder neu erstellen
    sid = req.session_id or f"interview-{date.today().isoformat()}-{len(_interview_sessions)}"
    if sid in _interview_sessions:
        state = _interview_sessions[sid]
    else:
        state = InterviewState()
        # Erste Willkommensnachricht
        state.messages.append({
            "role": "assistant",
            "text": "Hey! Ich helfe dir eine Trekking-Tour zu planen. "
                    "Erzähl mir einfach was dir vorschwebt — wann, wo, wie wild?"
        })

    state = await interview_step(state, req.message)
    _interview_sessions[sid] = state

    # Wenn complete: Interview-Daten auch als Session speichern
    if state.is_complete:
        await storage.write_json("sessions", sid, {
            "raw_input": state.extracted,
            "interview_messages": state.messages,
        })

    return InterviewResponse(
        session_id=sid,
        messages=[InterviewMessage(role=m["role"], text=m["text"], options=m.get("options", [])) for m in state.messages],
        extracted=state.extracted,
        is_complete=state.is_complete,
    )


@router.post("/interview/{session_id}/plan", response_model=PlanResponse)
async def interview_to_plan(
    session_id: str,
    pipeline: PipelineRunner = Depends(get_pipeline),
    storage: FileStorage = Depends(get_storage),
) -> PlanResponse:
    """Startet die Pipeline mit den Interview-Ergebnissen."""
    state = _interview_sessions.get(session_id)
    if not state:
        data = await storage.read_json("sessions", session_id)
        if not data:
            raise HTTPException(status_code=404, detail="Interview nicht gefunden")
        raw_input = data.get("raw_input", {})
    else:
        raw_input = dict(state.extracted)

    # Freitext aus allen User-Nachrichten zusammenbauen
    if state:
        user_msgs = [m["text"] for m in state.messages if m["role"] == "user"]
        raw_input["freitext"] = " ".join(user_msgs)

    if "modus" not in raw_input:
        raw_input["modus"] = "planung"

    context = AgentContext(raw_input=raw_input, session_id=session_id)

    try:
        context = await pipeline.run(context)
    except PipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    await _save_session(storage, context)
    return _build_plan_response(context)


# ------------------------------------------------------------------
# Planung
# ------------------------------------------------------------------


@router.post("/plan", response_model=PlanResponse)
async def plan(
    req: PlanRequest,
    pipeline: PipelineRunner = Depends(get_pipeline),
    storage: FileStorage = Depends(get_storage),
) -> PlanResponse:
    """Startet einen Pipeline-Durchlauf und gibt Ergebnisse zurück."""
    context = AgentContext(raw_input=_build_raw_input(req))

    try:
        context = await pipeline.run(context)
    except PipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    await _save_session(storage, context)
    return _build_plan_response(context)


@router.post("/plan/stream")
async def plan_stream(
    req: PlanRequest,
    pipeline: PipelineRunner = Depends(get_pipeline),
    storage: FileStorage = Depends(get_storage),
) -> StreamingResponse:
    """Pipeline mit SSE-Streaming — sendet Events pro Agent."""
    context = AgentContext(raw_input=_build_raw_input(req))
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    def _sse(event: str, data: dict) -> str:
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    total = len(pipeline.agent_classes)

    async def callback(agent_name: str, status: str, elapsed: float | None) -> None:
        await queue.put(_sse(f"agent_{status}", {
            "agent": agent_name,
            "status": status,
            "elapsed": round(elapsed, 3) if elapsed else None,
            "total": total,
        }))

    async def run_pipeline() -> None:
        try:
            nonlocal context
            context = await pipeline.run(context, on_event=callback)
            await _save_session(storage, context)
            resp = _build_plan_response(context)
            await queue.put(_sse("pipeline_done", resp.model_dump(mode="json")))
        except PipelineError as exc:
            await queue.put(_sse("pipeline_error", {"error": str(exc)}))
        finally:
            await queue.put(None)  # Sentinel: Stream beenden

    async def event_generator():
        task = asyncio.create_task(run_pipeline())
        while True:
            msg = await queue.get()
            if msg is None:
                break
            yield msg
        await task  # Sicherstellen dass der Task sauber abgeschlossen ist

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ------------------------------------------------------------------
# Follow-Up Answers
# ------------------------------------------------------------------


@router.post("/sessions/{session_id}/answer", response_model=PlanResponse)
async def answer_follow_up(
    session_id: str,
    req: FollowUpAnswerRequest,
    pipeline: PipelineRunner = Depends(get_pipeline),
    storage: FileStorage = Depends(get_storage),
) -> PlanResponse:
    """Beantwortet Rückfragen und startet die Pipeline erneut."""
    # Vorherigen Context laden
    data = await storage.read_json("sessions", session_id)
    raw_input: dict[str, str] = {}

    if data and "raw_input" in data:
        raw_input = data["raw_input"]

    # Antworten in raw_input mergen
    for field, answer in req.answers.items():
        raw_input[field] = answer

    context = AgentContext(raw_input=raw_input, session_id=session_id)

    try:
        context = await pipeline.run(context)
    except PipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    await _save_session(storage, context)
    return _build_plan_response(context)


# ------------------------------------------------------------------
# Proposal Chat
# ------------------------------------------------------------------


@router.post(
    "/sessions/{session_id}/proposals/{rang}/chat",
    response_model=ProposalChatResponse,
)
async def proposal_chat(
    session_id: str,
    rang: int,
    req: ProposalChatRequest,
    storage: FileStorage = Depends(get_storage),
) -> ProposalChatResponse:
    """Beantwortet eine Frage zu einem bestimmten Vorschlag via LLM."""
    data = await storage.read_json("sessions", session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Session nicht gefunden")

    # Vorschlag finden
    proposals = data.get("ranked_proposals", [])
    proposal_data = next((p for p in proposals if p.get("rang") == rang), None)
    if proposal_data is None:
        raise HTTPException(status_code=404, detail=f"Vorschlag #{rang} nicht gefunden")

    proposal = RankedProposal.model_validate(proposal_data)

    from app.prompts.proposal_chat import build_chat_prompt
    from app.llm.client import llm_complete

    system_prompt = build_chat_prompt(proposal)
    answer = await llm_complete(system=system_prompt, user_message=req.question)

    if answer is None:
        answer = (
            f"**{proposal.vorschlag.titel}**\n\n"
            f"LLM nicht verfügbar (ANTHROPIC_API_KEY nicht gesetzt). "
            f"Hier die verfügbaren Daten:\n\n"
            f"- Saison: {proposal.vorschlag.saison.warum_jetzt}\n"
            f"- Buchbarkeit: {proposal.vorschlag.buchbarkeit.begruendung if proposal.vorschlag.buchbarkeit else '?'}\n"
            f"- Score: {proposal.punktzahl}"
        )

    return ProposalChatResponse(answer=answer, proposal_rang=rang)


# ------------------------------------------------------------------
# Refine
# ------------------------------------------------------------------


@router.post("/sessions/{session_id}/refine", response_model=PlanResponse)
async def refine(
    session_id: str,
    req: RefineRequest,
    pipeline: PipelineRunner = Depends(get_pipeline),
    storage: FileStorage = Depends(get_storage),
) -> PlanResponse:
    """Verfeinert die Ergebnisse: Behalten/Verwerfen + Freitext."""
    data = await storage.read_json("sessions", session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Session nicht gefunden")

    # Context aus gespeicherter Session rekonstruieren
    raw_input = data.get("raw_input", {})
    context = AgentContext(
        raw_input=raw_input,
        session_id=session_id,
        kept_proposals=req.keep,
        discarded_proposals=req.discard,
        refinement_text=req.refinement,
        iteration=data.get("iteration", 0) + 1,
    )

    try:
        context = await pipeline.run(context)
    except PipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    await _save_session(storage, context)
    return _build_plan_response(context)


# ------------------------------------------------------------------
# Sessions
# ------------------------------------------------------------------


@router.get("/sessions")
async def list_sessions(
    storage: FileStorage = Depends(get_storage),
) -> list[str]:
    return await storage.list_entries("sessions")


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    storage: FileStorage = Depends(get_storage),
) -> dict:
    data = await storage.read_json("sessions", session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Session nicht gefunden")
    return data


# ------------------------------------------------------------------
# Profil
# ------------------------------------------------------------------


@router.get("/profile", response_model=UserPreferences)
async def get_profile(
    storage: FileStorage = Depends(get_storage),
) -> UserPreferences:
    data = await storage.read_json("profile", "user_profile")
    if data is None:
        return UserPreferences()
    return UserPreferences.model_validate(data)


@router.put("/profile", response_model=UserPreferences)
async def update_profile(
    prefs: UserPreferences,
    storage: FileStorage = Depends(get_storage),
) -> UserPreferences:
    await storage.write_json("profile", "user_profile", prefs.model_dump(mode="json"))
    return prefs
