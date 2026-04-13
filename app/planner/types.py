"""Datentypen für den Planner-Orchestrator.

Bewusst flacher als das alte ``AgentContext``: der Orchestrator führt die
Ergebnisse explizit als Funktionsparameter durch, nicht über ein zentrales
Kontext-Objekt. Dies hier sind die wenigen übergreifenden Strukturen:

- ``PlanResult`` — das, was an den Aufrufer zurückgeht
- ``PlanEvent`` — Events für SSE-Streaming
- ``EventCallback`` — Typ-Alias für optionalen Progress-Sink
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Awaitable, Callable

from app.models.schemas import (
    RankedProposal,
    SessionRequest,
    UserPreferences,
)


# ---------------------------------------------------------------------------
# Plan-Ergebnis
# ---------------------------------------------------------------------------


@dataclass
class PlanResult:
    """Ergebnis eines Orchestrator-Laufs."""

    session_id: str
    session_request: SessionRequest | None = None
    preferences: UserPreferences | None = None
    ranked_proposals: list[RankedProposal] = field(default_factory=list)
    follow_up_questions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Events für SSE-Streaming
# ---------------------------------------------------------------------------


@dataclass
class PlanEvent:
    """Ein Fortschritts-Event aus dem Orchestrator.

    ``stage`` identifiziert den Schritt (intake, preferences, regions,
    season, transport, booking, ranking, persist). ``type`` ist der
    Lebenszyklus-Status.
    """

    stage: str
    type: str  # "started" | "completed" | "failed"
    elapsed_seconds: float | None = None
    detail: dict | None = None


EventCallback = Callable[[PlanEvent], Awaitable[None]]
"""Signature einer optionalen Fortschritts-Senke."""
