"""Regionen-Katalog laden und darstellen.

Der Katalog liegt als JSON unter ``data/region_catalog/region_catalog.json``.
``CatalogEntry`` ist reicher als ``RegionCandidate`` — enthält u.a.
``beste_monate``, ``anreise_hub``, ``tags`` — und wird intern von
``planner.season`` und ``planner.transport`` genutzt.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from app.models.schemas import RegionCandidate, TrailSummary

if TYPE_CHECKING:
    from app.storage.base import StorageBackend


class TrailInfo(BaseModel):
    """Konkrete Tour/Trail-Daten für eine Region."""

    name: str
    distanz_km: float
    dauer_tage: int
    hoehenmeter_auf: int = 0
    hoehenmeter_ab: int = 0
    hoechster_punkt_m: int | None = None
    beschreibung: str = ""
    etappen: list[str] = Field(default_factory=list)
    schwierigkeit: str = "mittel"


class CatalogEntry(BaseModel):
    """Ein Eintrag aus dem Regionen-Katalog."""

    name: str
    land: str
    beschreibung: str
    tourcharakter: str
    tags: list[str] = Field(default_factory=list)
    beste_monate: list[int] = Field(default_factory=list)
    akzeptable_monate: list[int] = Field(default_factory=list)
    anreise_hub: str = ""
    schwierigkeit: str = "mittel"
    images: list[str] = Field(default_factory=list)
    image_url: str | None = None
    trails: list[TrailInfo] = Field(default_factory=list)

    def to_candidate(self) -> RegionCandidate:
        """Katalog-Eintrag → RegionCandidate (das was Richtung Frontend fließt)."""
        trails = [
            TrailSummary(
                name=t.name,
                distanz_km=t.distanz_km,
                dauer_tage=t.dauer_tage,
                hoehenmeter_auf=t.hoehenmeter_auf,
                hoehenmeter_ab=t.hoehenmeter_ab,
                hoechster_punkt_m=t.hoechster_punkt_m,
                beschreibung=t.beschreibung,
                etappen=t.etappen,
                schwierigkeit=t.schwierigkeit,
            )
            for t in self.trails
        ]
        imgs = self.images or ([self.image_url] if self.image_url else [])
        return RegionCandidate(
            name=self.name,
            land=self.land,
            beschreibung=self.beschreibung,
            tourcharakter=self.tourcharakter,
            images=imgs,
            trails=trails,
        )


async def load_catalog(storage: StorageBackend | None) -> list[CatalogEntry]:
    """Lädt den Regionen-Katalog aus dem Storage. Leere Liste bei Fehlen."""
    if not storage:
        return []
    data = await storage.read_json("region_catalog", "region_catalog")
    if not data or not isinstance(data, list):
        return []
    return [CatalogEntry.model_validate(entry) for entry in data]
