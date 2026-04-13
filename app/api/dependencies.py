"""FastAPI-Dependencies für Storage und Pipeline."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from app.services.pipeline import PipelineRunner
from app.storage.file_storage import FileStorage


@lru_cache
def get_storage() -> FileStorage:
    return FileStorage(base_path=Path("data"))


def get_pipeline() -> PipelineRunner:
    return PipelineRunner(storage=get_storage())
