"""Dateibasierte Storage-Implementierung (JSON + Markdown).

JSON ist Source-of-Truth, Markdown ist die menschenlesbare Ansicht.
"""

from __future__ import annotations

import json
from pathlib import Path

import aiofiles


class FileStorage:
    """Liest und schreibt JSON/Markdown-Dateien unter einem Basisverzeichnis.

    Verzeichnisstruktur::

        base_path/
          profile/
          sessions/
          trip_history/
          region_catalog/
          logs/
    """

    CATEGORIES = (
        "profile",
        "sessions",
        "trip_history",
        "region_catalog",
        "logs",
    )

    def __init__(self, base_path: Path | str = "data") -> None:
        self.base_path = Path(base_path)

    # ------------------------------------------------------------------
    # Verzeichnisse sicherstellen
    # ------------------------------------------------------------------

    async def ensure_dirs(self) -> None:
        """Erstellt alle Kategorie-Verzeichnisse, falls sie fehlen."""
        for cat in self.CATEGORIES:
            (self.base_path / cat).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # JSON
    # ------------------------------------------------------------------

    async def read_json(self, category: str, name: str) -> dict | None:
        path = self._path(category, name, ".json")
        if not path.exists():
            return None
        async with aiofiles.open(path, encoding="utf-8") as f:
            return json.loads(await f.read())

    async def write_json(self, category: str, name: str, data: dict) -> None:
        path = self._path(category, name, ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(data, ensure_ascii=False, indent=2)
        async with aiofiles.open(path, "w", encoding="utf-8") as f:
            await f.write(content)

    # ------------------------------------------------------------------
    # Markdown
    # ------------------------------------------------------------------

    async def read_markdown(self, category: str, name: str) -> str | None:
        path = self._path(category, name, ".md")
        if not path.exists():
            return None
        async with aiofiles.open(path, encoding="utf-8") as f:
            return await f.read()

    async def write_markdown(self, category: str, name: str, content: str) -> None:
        path = self._path(category, name, ".md")
        path.parent.mkdir(parents=True, exist_ok=True)
        async with aiofiles.open(path, "w", encoding="utf-8") as f:
            await f.write(content)

    # ------------------------------------------------------------------
    # Dual-Write (JSON + Markdown)
    # ------------------------------------------------------------------

    async def write_dual(
        self, category: str, name: str, data: dict, markdown: str
    ) -> None:
        """Schreibt JSON (Source-of-Truth) und Markdown in einem Schritt."""
        await self.write_json(category, name, data)
        await self.write_markdown(category, name, markdown)

    # ------------------------------------------------------------------
    # Auflisten
    # ------------------------------------------------------------------

    async def list_entries(self, category: str) -> list[str]:
        """Gibt die Dateiname-Stämme aller JSON-Dateien in einer Kategorie zurück."""
        cat_dir = self.base_path / category
        if not cat_dir.exists():
            return []
        return sorted({p.stem for p in cat_dir.glob("*.json")})

    # ------------------------------------------------------------------
    # Hilfsmethoden
    # ------------------------------------------------------------------

    def _path(self, category: str, name: str, suffix: str) -> Path:
        return self.base_path / category / f"{name}{suffix}"
