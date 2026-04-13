"""API-spezifische Request-/Response-Modelle."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from app.models.schemas import PlanningMode, RankedProposal


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------

class PlanRequest(BaseModel):
    """Eingabe für eine Planungsanfrage über die API."""
    freitext: str | None = None
    startort: str | None = None
    reisezeitraum_von: date | None = None
    reisezeitraum_bis: date | None = None
    reisedauer_tage: int | None = None
    modus: PlanningMode = PlanningMode.PLANUNG


class FollowUpQuestion(BaseModel):
    """Strukturierte Rückfrage mit Feldname."""
    field: str
    question: str


class PlanResponse(BaseModel):
    """Antwort nach einem Pipeline-Durchlauf."""
    session_id: str
    ranked_proposals: list[RankedProposal] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    follow_up_fields: list[FollowUpQuestion] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Follow-Up Answers
# ---------------------------------------------------------------------------

class FollowUpAnswerRequest(BaseModel):
    """Antworten auf Rückfragen vom IntakeAgent."""
    answers: dict[str, str]
    """Feld-Name → Antwort, z.B. {"startort": "Oldenburg"}"""


# ---------------------------------------------------------------------------
# Proposal Chat
# ---------------------------------------------------------------------------

class ProposalChatRequest(BaseModel):
    """Frage zu einem bestimmten Vorschlag."""
    question: str


class ProposalChatResponse(BaseModel):
    """LLM-Antwort auf eine Vorschlags-Frage."""
    answer: str
    proposal_rang: int


# ---------------------------------------------------------------------------
# Refine
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Interview
# ---------------------------------------------------------------------------

class InterviewMessage(BaseModel):
    """Eine Nachricht im Interview."""
    role: str  # "user" oder "assistant"
    text: str
    options: list[str] = Field(default_factory=list)
    """Klickbare Optionen bei Assistant-Nachrichten."""


class InterviewRequest(BaseModel):
    """User-Nachricht im Interview."""
    message: str
    session_id: str | None = None


class InterviewResponse(BaseModel):
    """Antwort des Interview-Systems."""
    session_id: str
    messages: list[InterviewMessage] = Field(default_factory=list)
    extracted: dict[str, str] = Field(default_factory=dict)
    is_complete: bool = False
    """True wenn das Interview abgeschlossen ist und die Pipeline starten kann."""


class RefineRequest(BaseModel):
    """Iterative Verfeinerung der Ergebnisse."""
    keep: list[int] = Field(default_factory=list)
    """Ränge der Vorschläge die behalten werden sollen."""
    discard: list[int] = Field(default_factory=list)
    """Ränge der Vorschläge die verworfen werden sollen."""
    refinement: str | None = None
    """Freitext: z.B. 'Mehr wie #1 aber günstiger'"""
