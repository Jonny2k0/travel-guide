"""Pipeline-spezifische Fehlerklassen."""

from __future__ import annotations


class PipelineError(Exception):
    """Ein Agent in der Pipeline ist mit einem echten Fehler fehlgeschlagen."""

    def __init__(self, agent_name: str, cause: Exception) -> None:
        self.agent_name = agent_name
        self.cause = cause
        super().__init__(f"Agent '{agent_name}' fehlgeschlagen: {cause}")
