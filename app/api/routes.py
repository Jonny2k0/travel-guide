"""API-Routen für den Reiseführer.

Nutzt den neuen Parallel-Planner (``app.planner.orchestrator.plan``) als
einzigen Einstieg für Planungsläufe. Interview und Proposal-Chat bleiben
als eigenständige Features erhalten.
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from starlette.responses import StreamingResponse

from app.api.dependencies import get_storage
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
from app.models.schemas import RankedProposal, UserPreferences
from app.planner.intake import FOLLOW_UP_QUESTIONS
from app.planner.orchestrator import plan as run_plan
from app.planner.ranking import RefinementHints
from app.planner.types import PlanEvent, PlanResult
from app.storage.file_storage import FileStorage

router = APIRouter()


# ------------------------------------------------------------------
# Hilfsfunktionen
# ------------------------------------------------------------------


def _build_raw_input(req: PlanRequest) -> dict[str, str]:
    """PlanRequest → raw_input Dict für den Planner."""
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


def _build_plan_response(result: PlanResult) -> PlanResponse:
    """PlanResult → PlanResponse (FastAPI-Modell). Füllt follow_up_fields
    auf Basis der bekannten Frage-Texte."""
    # Umgekehrtes Lookup: Text → Feldname
    text_to_field = {text: field for field, text in FOLLOW_UP_QUESTIONS.items()}

    follow_up_fields = [
        FollowUpQuestion(field=text_to_field.get(q, "unknown"), question=q)
        for q in result.follow_up_questions
    ]

    return PlanResponse(
        session_id=result.session_id,
        ranked_proposals=result.ranked_proposals,
        follow_up_questions=result.follow_up_questions,
        follow_up_fields=follow_up_fields,
        warnings=result.warnings,
    )


# SSE-Event-Übersetzung: Stage-Namen → Frontend-kompatible Agent-Namen
_STAGE_TO_AGENT = {
    "intake": "IntakeAgent",
    "preferences": "PreferenceAgent",
    "catalog": "CatalogLoader",
    "regions": "RegionAgent",
    "season": "SeasonAgent",
    "transport": "TransportAgent",
    "booking": "BookingValidationAgent",
    "ranking": "RankingAgent",
    "persist": "LoggingAgent",
}


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


# ------------------------------------------------------------------
# Health + Branch + Settings
# ------------------------------------------------------------------


@router.get("/health")
async def health() -> dict:
    from app.llm.client import is_llm_available
    return {"status": "ok", "version": "0.4.0", "llm_available": is_llm_available()}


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

    if branch == "main":
        architecture = "agent-pipeline"
    elif branch.startswith("refactor/parallel-planner"):
        architecture = "parallel-planner"
    else:
        architecture = "unknown"

    return {"branch": branch, "architecture": architecture}


@router.post("/settings/api-key")
async def set_api_key(body: dict) -> dict:
    """Setzt den Anthropic API-Key zur Laufzeit."""
    import os
    from pathlib import Path

    from app.llm import client as llm_module

    key = body.get("key", "").strip()
    if not key or not key.startswith("sk-ant-"):
        return {"success": False, "error": "Ungültiger Key. Muss mit 'sk-ant-' beginnen."}

    os.environ["ANTHROPIC_API_KEY"] = key
    llm_module._client = None
    llm_module._client_checked = False

    env_path = Path(__file__).resolve().parent.parent.parent / ".env"
    try:
        lines = []
        if env_path.exists():
            lines = [
                l for l in env_path.read_text().splitlines()
                if not l.startswith("ANTHROPIC_API_KEY")
            ]
        lines.append(f"ANTHROPIC_API_KEY={key}")
        env_path.write_text("\n".join(lines) + "\n")
    except Exception:
        pass

    available = llm_module.is_llm_available()
    return {"success": available, "llm_available": available}


# ------------------------------------------------------------------
# Interview (eigenes Feature, nicht Teil der Pipeline)
# ------------------------------------------------------------------

_interview_sessions: dict[str, "InterviewState"] = {}


@router.post("/interview", response_model=InterviewResponse)
async def interview(
    req: InterviewRequest,
    storage: FileStorage = Depends(get_storage),
) -> InterviewResponse:
    """Führt einen Interview-Schritt durch."""
    from datetime import date

    from app.agents.interview import InterviewState, interview_step

    sid = req.session_id or f"interview-{date.today().isoformat()}-{len(_interview_sessions)}"
    state = _interview_sessions.get(sid)
    if state is None:
        state = InterviewState()
        state.messages.append({
            "role": "assistant",
            "text": "Hey! Ich helfe dir eine Trekking-Tour zu planen. "
                    "Erzähl mir einfach was dir vorschwebt — wann, wo, wie wild?",
        })

    state = await interview_step(state, req.message)
    _interview_sessions[sid] = state

    if state.is_complete:
        await storage.write_json("sessions", sid, {
            "raw_input": state.extracted,
            "interview_messages": state.messages,
        })

    return InterviewResponse(
        session_id=sid,
        messages=[
            InterviewMessage(
                role=m["role"], text=m["text"], options=m.get("options", [])
            )
            for m in state.messages
        ],
        extracted=state.extracted,
        is_complete=state.is_complete,
    )


@router.post("/interview/{session_id}/plan", response_model=PlanResponse)
async def interview_to_plan(
    session_id: str,
    storage: FileStorage = Depends(get_storage),
) -> PlanResponse:
    """Startet den Planner mit den Interview-Ergebnissen."""
    state = _interview_sessions.get(session_id)
    if state is not None:
        raw_input = dict(state.extracted)
        user_msgs = [m["text"] for m in state.messages if m["role"] == "user"]
        if user_msgs:
            raw_input["freitext"] = " ".join(user_msgs)
    else:
        data = await storage.read_json("sessions", session_id)
        if not data:
            raise HTTPException(status_code=404, detail="Interview nicht gefunden")
        raw_input = data.get("raw_input", {})

    raw_input.setdefault("modus", "planung")

    result = await run_plan(raw_input, storage=storage, session_id=session_id)
    return _build_plan_response(result)


# ------------------------------------------------------------------
# Planung
# ------------------------------------------------------------------


@router.post("/plan", response_model=PlanResponse)
async def plan(
    req: PlanRequest,
    storage: FileStorage = Depends(get_storage),
) -> PlanResponse:
    """Startet einen Planungs-Lauf (parallel) und gibt Ergebnisse zurück."""
    try:
        result = await run_plan(_build_raw_input(req), storage=storage)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Planungsfehler: {exc}") from exc
    return _build_plan_response(result)


@router.post("/plan/stream")
async def plan_stream(
    req: PlanRequest,
    storage: FileStorage = Depends(get_storage),
) -> StreamingResponse:
    """Planung mit SSE-Streaming — sendet agent_*-Events pro Stage."""
    raw_input = _build_raw_input(req)
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def on_event(event: PlanEvent) -> None:
        agent_name = _STAGE_TO_AGENT.get(event.stage, event.stage)
        payload = {
            "agent": agent_name,
            "status": event.type,
            "elapsed": (
                round(event.elapsed_seconds, 3)
                if event.elapsed_seconds is not None
                else None
            ),
            "stage": event.stage,
        }
        if event.detail:
            payload["detail"] = event.detail
        await queue.put(_sse(f"agent_{event.type}", payload))

    async def run_and_stream() -> None:
        try:
            result = await run_plan(raw_input, storage=storage, on_event=on_event)
            response = _build_plan_response(result)
            await queue.put(_sse("pipeline_done", response.model_dump(mode="json")))
        except Exception as exc:
            await queue.put(_sse("pipeline_error", {"error": str(exc)}))
        finally:
            await queue.put(None)

    async def event_generator():
        task = asyncio.create_task(run_and_stream())
        try:
            while True:
                msg = await queue.get()
                if msg is None:
                    break
                yield msg
        finally:
            await task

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
    storage: FileStorage = Depends(get_storage),
) -> PlanResponse:
    """Beantwortet Rückfragen und startet den Planner erneut."""
    data = await storage.read_json("sessions", session_id)
    raw_input: dict[str, str] = dict(data.get("raw_input", {})) if data else {}

    for field, answer in req.answers.items():
        raw_input[field] = answer

    result = await run_plan(raw_input, storage=storage, session_id=session_id)
    return _build_plan_response(result)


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

    proposals = data.get("ranked_proposals", [])
    proposal_data = next((p for p in proposals if p.get("rang") == rang), None)
    if proposal_data is None:
        raise HTTPException(status_code=404, detail=f"Vorschlag #{rang} nicht gefunden")

    proposal = RankedProposal.model_validate(proposal_data)

    from app.llm.client import llm_complete
    from app.prompts.proposal_chat import build_chat_prompt

    system_prompt = build_chat_prompt(proposal)
    answer = await llm_complete(system=system_prompt, user_message=req.question)

    if answer is None:
        buchbarkeit_txt = (
            proposal.vorschlag.buchbarkeit.begruendung
            if proposal.vorschlag.buchbarkeit
            else "?"
        )
        answer = (
            f"**{proposal.vorschlag.titel}**\n\n"
            f"LLM nicht verfügbar (ANTHROPIC_API_KEY nicht gesetzt). "
            f"Hier die verfügbaren Daten:\n\n"
            f"- Saison: {proposal.vorschlag.saison.warum_jetzt}\n"
            f"- Buchbarkeit: {buchbarkeit_txt}\n"
            f"- Score: {proposal.punktzahl}"
        )

    return ProposalChatResponse(answer=answer, proposal_rang=rang)


# ------------------------------------------------------------------
# Refine (iterative Verfeinerung)
# ------------------------------------------------------------------


@router.post("/sessions/{session_id}/refine", response_model=PlanResponse)
async def refine(
    session_id: str,
    req: RefineRequest,
    storage: FileStorage = Depends(get_storage),
) -> PlanResponse:
    """Verfeinert Ergebnisse: Ränge behalten/verwerfen + optionaler Freitext."""
    data = await storage.read_json("sessions", session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Session nicht gefunden")

    raw_input = dict(data.get("raw_input", {}))
    if req.refinement:
        # Freitext an bestehenden Freitext anhängen
        existing = raw_input.get("freitext", "")
        raw_input["freitext"] = f"{existing} {req.refinement}".strip()

    # Ränge → Regions-Namen aus der vorherigen Session auflösen
    previous_proposals = data.get("ranked_proposals", [])
    rang_to_region: dict[int, str] = {}
    for p in previous_proposals:
        rang = p.get("rang")
        name = p.get("vorschlag", {}).get("region", {}).get("name")
        if rang and name:
            rang_to_region[rang] = name

    kept_names = frozenset(
        rang_to_region[r] for r in req.keep if r in rang_to_region
    )
    discarded_names = frozenset(
        rang_to_region[r] for r in req.discard if r in rang_to_region
    )

    refinement = RefinementHints(
        kept_region_names=kept_names,
        discarded_region_names=discarded_names,
    )

    iteration = data.get("iteration", 0) + 1

    result = await run_plan(
        raw_input,
        storage=storage,
        session_id=session_id,
        refinement=refinement,
        iteration=iteration,
    )
    return _build_plan_response(result)


# ------------------------------------------------------------------
# Sessions (Read-Only)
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
