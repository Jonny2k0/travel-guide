"""Gemeinsame Test-Fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.storage.file_storage import FileStorage


@pytest.fixture
def tmp_storage(tmp_path: Path) -> FileStorage:
    """FileStorage in einem temporären Verzeichnis — pro Test isoliert."""
    return FileStorage(base_path=tmp_path / "data")


@pytest.fixture
async def client():
    """Async HTTP-Client für die FastAPI-App."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
