"""Abstrakte Basisklasse für alle Agenten.

Grundregeln (02_agent_architecture.md):
  - klare Inputs und Outputs
  - keine stillen Profiländerungen
  - jede Lernänderung dokumentieren
  - robuste Fehlerbehandlung
  - nachvollziehbare Begründungen statt Blackbox
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.models.schemas import AgentContext


class BaseAgent(ABC):
    """Gemeinsame Schnittstelle aller Agenten in der Pipeline."""

    name: str = "BaseAgent"

    @abstractmethod
    async def run(self, context: AgentContext) -> AgentContext:
        """Führt die Agentenlogik aus und gibt den erweiterten Kontext zurück.

        Jeder Agent liest die für ihn relevanten Felder aus *context*,
        verarbeitet sie und schreibt seine Ergebnisse in den Kontext zurück.
        """
        ...
