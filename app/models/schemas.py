"""Pydantic-Modelle für die Datenflüsse zwischen Agenten.

Die Pipeline laut 04_planning_and_ranking_logic.md:
  Intake → Preferences → Region → Season → Transport → BookingValidation → Ranking → Logging
"""

from __future__ import annotations

from datetime import date
from enum import Enum

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class BookingStatus(str, Enum):
    """Buchbarkeitsstatus laut Produktanforderungen."""
    JA = "ja"
    UNSICHER = "unsicher"
    NEIN = "nein"


class PlanningMode(str, Enum):
    """Planungs- vs. Buchungsmodus (04_planning_and_ranking_logic.md)."""
    PLANUNG = "planung"
    BUCHUNG = "buchung"


# ---------------------------------------------------------------------------
# Intake / Session
# ---------------------------------------------------------------------------

class SessionRequest(BaseModel):
    """Vom IntakeAgent normalisierte Session-Wünsche."""
    startort: str
    reisezeitraum_von: date | None = None
    reisezeitraum_bis: date | None = None
    reisedauer_tage: int | None = None
    freitext: str | None = None
    modus: PlanningMode = PlanningMode.PLANUNG
    extras: dict[str, str] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------

class PreferenceRule(BaseModel):
    """Eine einzelne Dauerpräferenz mit Begründung."""
    regel: str
    begruendung: str
    letzte_bestaetigung: date | None = None


class UserPreferences(BaseModel):
    """Kombinierte Dauer- und Session-Präferenzen."""
    dauerhafte_regeln: list[PreferenceRule] = Field(default_factory=list)
    session_wuensche: dict[str, str] = Field(default_factory=dict)
    lernvorschlaege: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Region
# ---------------------------------------------------------------------------

class TrailSummary(BaseModel):
    """Trail-Daten die bis zum Frontend durchfließen."""
    name: str
    distanz_km: float
    dauer_tage: int
    hoehenmeter_auf: int = 0
    hoehenmeter_ab: int = 0
    hoechster_punkt_m: int | None = None
    beschreibung: str = ""
    etappen: list[str] = Field(default_factory=list)
    schwierigkeit: str = "mittel"


class RegionCandidate(BaseModel):
    """Ein vom RegionAgent vorgeschlagener Regionenkandidat."""
    name: str
    land: str
    beschreibung: str
    tourcharakter: str
    kontrast_zu: str | None = None
    images: list[str] = Field(default_factory=list)
    trails: list[TrailSummary] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Season
# ---------------------------------------------------------------------------

class SeasonAssessment(BaseModel):
    """Saisonbewertung für eine Region in einem Zeitfenster."""
    region: str
    zeitraum_von: date
    zeitraum_bis: date
    eignung: float = Field(ge=0.0, le=1.0, description="0 = ungeeignet, 1 = ideal")
    warum_jetzt: str
    warum_nicht_jetzt: str
    offseason_chancen: str | None = None
    alternatives_fenster: str | None = None


# ---------------------------------------------------------------------------
# Transport
# ---------------------------------------------------------------------------

class TransportOption(BaseModel):
    """Eine Anreise-/Rückreiseoption vom TransportAgent."""
    typ: str
    """z.B. 'Nachtzug', 'IC+Bus', 'Flixtrain'"""
    route: str
    dauer_stunden: float | None = None
    umstiege: int = 0
    alternative_am_selben_tag: bool = False
    hinreise: bool = True
    bemerkung: str | None = None


# ---------------------------------------------------------------------------
# Booking Validation
# ---------------------------------------------------------------------------

class BookingAssessment(BaseModel):
    """Bewertung der Buchbarkeit eines Vorschlags."""
    region: str
    status: BookingStatus
    begruendung: str
    hinreise_robust: bool
    rueckreise_robust: bool


# ---------------------------------------------------------------------------
# Ranking / Ergebnis
# ---------------------------------------------------------------------------

class TravelProposal(BaseModel):
    """Ein vollständiger Reisevorschlag (Ergebnisformat laut 01_product_requirements)."""
    titel: str
    region: RegionCandidate
    saison: SeasonAssessment
    transport_optionen: list[TransportOption] = Field(default_factory=list)
    buchbarkeit: BookingAssessment | None = None
    reisedauer_tage: int | None = None
    preis_grob: str | None = None
    vor_und_nachteile: list[str] = Field(default_factory=list)
    wasser_zugang: str | None = None
    versorgung: str | None = None
    einsamkeit: str | None = None


class RankedProposal(BaseModel):
    """Ein bewerteter und eingestufter Vorschlag vom RankingAgent."""
    rang: int
    vorschlag: TravelProposal
    punktzahl: float = Field(ge=0.0)
    begruendung: str
    aussenseiter: bool = False
    """Reizvoller Außenseiter, der nicht in Top-3 ist."""


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

class SessionLog(BaseModel):
    """Zusammenfassung einer Session für den LoggingAgent."""
    datum: date
    request: SessionRequest
    ergebnisse: list[RankedProposal] = Field(default_factory=list)
    verworfene: list[str] = Field(default_factory=list)
    lernpunkte: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Agent-übergreifender Kontext
# ---------------------------------------------------------------------------

class AgentContext(BaseModel):
    """Daten, die durch die gesamte Pipeline fließen."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    # --- Infrastruktur ---
    storage: Any = Field(default=None, exclude=True)
    """StorageBackend-Instanz, vom PipelineRunner injiziert. Nicht serialisiert."""
    session_id: str = Field(default_factory=lambda: date.today().isoformat())
    follow_up_questions: list[str] = Field(default_factory=list)
    """Rückfragen, die der IntakeAgent an den Nutzer stellt."""
    warnings: list[str] = Field(default_factory=list)
    """Warnungen aus der Pipeline (z.B. übersprungene Agents)."""
    skipped_agents: list[str] = Field(default_factory=list)
    """Agents, die übersprungen wurden (NotImplementedError)."""
    raw_input: dict[str, str] = Field(default_factory=dict)
    """Rohe Eingabefelder aus dem API-Request für den IntakeAgent."""

    # --- Iteration ---
    iteration: int = 0
    """Welche Iteration der Pipeline (0 = erster Durchlauf)."""
    kept_proposals: list[int] = Field(default_factory=list)
    """Ränge von Vorschlägen die der Nutzer behalten will."""
    discarded_proposals: list[int] = Field(default_factory=list)
    """Ränge von Vorschlägen die der Nutzer verwerfen will."""
    refinement_text: str | None = None
    """Freitext-Verfeinerung vom Nutzer."""

    # --- Domänendaten ---
    session_request: SessionRequest | None = None
    preferences: UserPreferences | None = None
    region_candidates: list[RegionCandidate] = Field(default_factory=list)
    season_assessments: list[SeasonAssessment] = Field(default_factory=list)
    transport_options: dict[str, list[TransportOption]] = Field(default_factory=dict)
    """Transport-Optionen pro Region (key = Region-Name)."""
    booking_assessments: list[BookingAssessment] = Field(default_factory=list)
    ranked_proposals: list[RankedProposal] = Field(default_factory=list)
    session_log: SessionLog | None = None
