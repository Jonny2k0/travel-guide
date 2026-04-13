"""Shared fixtures für die planner-Unit-Tests."""

from __future__ import annotations

from typing import Any

import pytest


class FakeStorage:
    """In-Memory StorageBackend für Tests — keine Dateisystem-Abhängigkeit."""

    def __init__(self, data: dict[tuple[str, str], Any] | None = None):
        self._data: dict[tuple[str, str], Any] = data or {}

    async def read_json(self, category: str, name: str) -> dict | None:
        return self._data.get((category, name))

    async def write_json(self, category: str, name: str, data: dict) -> None:
        self._data[(category, name)] = data

    async def read_markdown(self, category: str, name: str) -> str | None:
        value = self._data.get((category, f"{name}.md"))
        return value if isinstance(value, str) else None

    async def write_markdown(self, category: str, name: str, content: str) -> None:
        self._data[(category, f"{name}.md")] = content

    async def list_entries(self, category: str) -> list[str]:
        return [name for (cat, name) in self._data if cat == category]


@pytest.fixture
def fake_storage() -> FakeStorage:
    return FakeStorage()
