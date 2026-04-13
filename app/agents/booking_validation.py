"""BookingValidationAgent – Buchbarkeit und Robustheit bewerten.

Verantwortung:
  - echte Belastbarkeit der Anreise bewerten
  - Stichproben im Planungsmodus, vertiefte Prüfung im Buchungsmodus
  - Status je Vorschlag: ja / unsicher / nein
  - kurze Begründung liefern

Robustheitskriterien (04_planning_and_ranking_logic.md):
  robust wenn:
    - Alternativen am selben Tag existieren
    - knappe Anschlüsse vermeidbar
    - Hin- und Rückweg ähnlich belastbar
  nicht robust wenn:
    - nur eine fragile Verbindungskette
    - gute Hinreise, aber schwache Rückreise

V1: Heuristische Bewertung basierend auf TransportOption-Attributen.
"""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.models.schemas import (
    AgentContext,
    BookingAssessment,
    BookingStatus,
    TransportOption,
)


class BookingValidationAgent(BaseAgent):

    name = "BookingValidationAgent"

    async def run(self, context: AgentContext) -> AgentContext:
        assessments: list[BookingAssessment] = []

        for region_name, options in context.transport_options.items():
            assessment = self._assess(region_name, options)
            assessments.append(assessment)

        context.booking_assessments = assessments
        return context

    def _assess(
        self, region_name: str, options: list[TransportOption]
    ) -> BookingAssessment:
        """Bewertet die Robustheit der Anreise für eine Region."""
        hin = [o for o in options if o.hinreise]
        rueck = [o for o in options if not o.hinreise]

        hin_robust = self._is_robust(hin)
        rueck_robust = self._is_robust(rueck)

        status, begruendung = self._determine_status(
            hin, rueck, hin_robust, rueck_robust
        )

        return BookingAssessment(
            region=region_name,
            status=status,
            begruendung=begruendung,
            hinreise_robust=hin_robust,
            rueckreise_robust=rueck_robust,
        )

    def _is_robust(self, options: list[TransportOption]) -> bool:
        """Prüft ob eine Richtung (hin oder rück) robust ist."""
        if not options:
            return False

        # Robust wenn: mindestens eine Option mit Alternative am selben Tag
        has_alternative = any(o.alternative_am_selben_tag for o in options)

        # Oder wenn es mehrere unabhängige Optionen gibt
        has_variety = len(options) >= 2

        # Nicht robust wenn: nur eine Option mit vielen Umstiegen und keine Alternative
        only_fragile = (
            len(options) == 1
            and options[0].umstiege >= 3
            and not options[0].alternative_am_selben_tag
        )

        if only_fragile:
            return False

        return has_alternative or has_variety

    def _determine_status(
        self,
        hin: list[TransportOption],
        rueck: list[TransportOption],
        hin_robust: bool,
        rueck_robust: bool,
    ) -> tuple[BookingStatus, str]:
        """Bestimmt den Buchbarkeitsstatus und die Begründung."""
        if not hin and not rueck:
            return BookingStatus.NEIN, "Keine Transportoptionen vorhanden."

        if hin_robust and rueck_robust:
            return BookingStatus.JA, (
                "Hin- und Rückreise robust — "
                "Alternativen vorhanden, mehrere Reisekorridore."
            )

        if not hin_robust and not rueck_robust:
            # Prüfen ob es überhaupt Optionen gibt
            if hin and rueck:
                # Es gibt Optionen, aber sie sind fragil
                max_umstiege = max(
                    (o.umstiege for o in hin + rueck), default=0
                )
                if max_umstiege >= 4:
                    return BookingStatus.NEIN, (
                        "Anreise zu fragil — viele Umstiege, "
                        "keine Alternativen am selben Tag."
                    )
                return BookingStatus.UNSICHER, (
                    "Hin- und Rückreise ohne verlässliche Alternativen. "
                    "Einzelne Verbindungskette ohne Fallback."
                )
            return BookingStatus.NEIN, "Keine vollständigen Transportoptionen."

        # Eine Richtung robust, die andere nicht
        schwach = "Rückreise" if not rueck_robust else "Hinreise"
        return BookingStatus.UNSICHER, (
            f"{schwach} nicht ausreichend robust — "
            f"keine Alternativen am selben Tag."
        )
