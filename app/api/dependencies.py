"""FastAPI-Dependencies für den Planner.

Die alte ``PipelineRunner``-Dependency ist weggefallen — der Planner wird
direkt als Funktion aus ``app.planner.orchestrator`` aufgerufen.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from app.storage.file_storage import FileStorage


@lru_cache
def get_storage() -> FileStorage:
    return FileStorage(base_path=Path("data"))
