"""Abstrakte Basis für Transport-Provider.

Jeder Provider (DB, Flixbus, ÖBB, …) implementiert dieses Protocol
und liefert eine einheitliche Liste von JourneyResult zurück.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass
class Leg:
    """Ein Teilstück einer Reise (z.B. ein Zug, ein Bus)."""
    origin: str
    destination: str
    departure: datetime
    arrival: datetime
    mode: str  # "train", "bus", "ferry", "walk"
    line: str | None = None  # z.B. "ICE 578", "FlixBus 123"
    operator: str | None = None


@dataclass
class JourneyResult:
    """Ein einzelnes Suchergebnis (eine Verbindung)."""
    origin: str
    destination: str
    departure: datetime
    arrival: datetime
    duration_minutes: int
    transfers: int
    legs: list[Leg] = field(default_factory=list)
    price_eur: float | None = None
    provider: str = ""
    raw: dict = field(default_factory=dict)
    """Rohdaten vom Provider für Debugging."""


class TransportProvider(Protocol):
    """Schnittstelle für Transport-Datenquellen."""

    name: str

    async def search(
        self,
        origin: str,
        destination: str,
        date: datetime,
        *,
        is_arrival: bool = False,
    ) -> list[JourneyResult]:
        """Sucht Verbindungen von origin nach destination.

        Args:
            origin: Startstation/-stadt (Name oder ID)
            destination: Zielstation/-stadt (Name oder ID)
            date: Abfahrts- oder Ankunftszeitpunkt
            is_arrival: True = date ist gewünschte Ankunft

        Returns:
            Liste von JourneyResult, sortiert nach Abfahrtszeit.
        """
        ...
