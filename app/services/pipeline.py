"""Pipeline-Runner — orchestriert die Agenten-Kette.

Durchläuft die Agenten in PIPELINE_ORDER, reicht den AgentContext
durch und sammelt Warnungen / übersprungene Agents.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Awaitable, Callable

from app.agents import PIPELINE_ORDER
from app.agents.base import BaseAgent
from app.models.schemas import AgentContext
from app.services.errors import PipelineError

if TYPE_CHECKING:
    from app.storage.base import StorageBackend

logger = logging.getLogger(__name__)

# Callback: (agent_name, status, elapsed_seconds | None)
# status: "started" | "completed" | "skipped" | "failed"
ProgressCallback = Callable[[str, str, float | None], Awaitable[None]]


class PipelineRunner:
    """Führt die Agent-Pipeline sequenziell aus."""

    def __init__(
        self,
        storage: StorageBackend,
        agents: list[type[BaseAgent]] | None = None,
    ) -> None:
        self.storage = storage
        self.agent_classes = agents or list(PIPELINE_ORDER)

    async def run(
        self,
        context: AgentContext,
        on_event: ProgressCallback | None = None,
    ) -> AgentContext:
        """Durchläuft alle Agents und gibt den angereicherten Kontext zurück.

        Args:
            context: Der durchzureichende Pipeline-Kontext.
            on_event: Optionaler Callback für Fortschrittsmeldungen.
                      Wird mit (agent_name, status, elapsed) aufgerufen.

        - ``NotImplementedError`` → Agent wird übersprungen (Warnung).
        - Andere Fehler → ``PipelineError``.
        - Bei offenen ``follow_up_questions`` wird die Pipeline abgebrochen.
        """
        context.storage = self.storage
        total = len(self.agent_classes)

        for idx, agent_cls in enumerate(self.agent_classes):
            agent = agent_cls()

            if on_event:
                await on_event(agent.name, "started", None)

            t0 = time.monotonic()

            try:
                context = await agent.run(context)
            except NotImplementedError:
                elapsed = time.monotonic() - t0
                logger.warning("Agent %s noch nicht implementiert – übersprungen", agent.name)
                context.skipped_agents.append(agent.name)
                context.warnings.append(f"{agent.name} noch nicht implementiert")
                if on_event:
                    await on_event(agent.name, "skipped", elapsed)
                continue
            except Exception as exc:
                elapsed = time.monotonic() - t0
                logger.error("Agent %s fehlgeschlagen: %s", agent.name, exc)
                if on_event:
                    await on_event(agent.name, "failed", elapsed)
                raise PipelineError(agent_name=agent.name, cause=exc) from exc

            elapsed = time.monotonic() - t0
            if on_event:
                await on_event(agent.name, "completed", elapsed)

            if context.follow_up_questions:
                logger.info(
                    "Pipeline angehalten nach %s — %d Rückfrage(n)",
                    agent.name,
                    len(context.follow_up_questions),
                )
                break

        return context
