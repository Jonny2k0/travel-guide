"""Abstrakte Storage-Schnittstelle.

Alle Agenten und Services arbeiten gegen dieses Protocol,
nicht gegen eine konkrete Implementierung.
"""

from __future__ import annotations

from typing import Protocol


class StorageBackend(Protocol):
    """Schnittstelle für das Lesen und Schreiben von JSON- und Markdown-Dateien.

    ``category`` ist das Unterverzeichnis (z.B. ``"profile"``, ``"sessions"``).
    ``name`` ist der Dateiname-Stamm ohne Endung (z.B. ``"user_profile"``).
    """

    async def read_json(self, category: str, name: str) -> dict | None: ...

    async def write_json(self, category: str, name: str, data: dict) -> None: ...

    async def read_markdown(self, category: str, name: str) -> str | None: ...

    async def write_markdown(self, category: str, name: str, content: str) -> None: ...

    async def list_entries(self, category: str) -> list[str]: ...
