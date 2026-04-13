from app.agents.base import BaseAgent
from app.agents.booking_validation import BookingValidationAgent
from app.agents.intake import IntakeAgent
from app.agents.logging_agent import LoggingAgent
from app.agents.preference import PreferenceAgent
from app.agents.ranking import RankingAgent
from app.agents.region import RegionAgent
from app.agents.season import SeasonAgent
from app.agents.transport import TransportAgent

__all__ = [
    "BaseAgent",
    "BookingValidationAgent",
    "IntakeAgent",
    "LoggingAgent",
    "PreferenceAgent",
    "RankingAgent",
    "RegionAgent",
    "SeasonAgent",
    "TransportAgent",
]

# Pipeline-Reihenfolge laut 04_planning_and_ranking_logic.md
PIPELINE_ORDER: list[type[BaseAgent]] = [
    IntakeAgent,
    PreferenceAgent,
    RegionAgent,
    SeasonAgent,
    TransportAgent,
    BookingValidationAgent,
    RankingAgent,
    LoggingAgent,
]
