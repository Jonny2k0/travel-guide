"""Buchbarkeit bewerten als pure function.

Regeln (aus ``docs/context/04_planning_and_ranking_logic.md``):
  robust wenn:
    - Alternativen am selben Tag existieren, ODER
    - mehrere unabhängige Optionen vorhanden sind
  nicht robust wenn:
    - nur eine fragile Verbindungskette
    - Hin oder Rück alleine fragil
"""

from __future__ import annotations

from app.models.schemas import BookingAssessment, BookingStatus, TransportOption


def assess_booking(
    region_name: str, options: list[TransportOption]
) -> BookingAssessment:
    """Robustheit der Anreise in beide Richtungen bewerten."""
    hin = [o for o in options if o.hinreise]
    rueck = [o for o in options if not o.hinreise]

    hin_robust = _is_robust(hin)
    rueck_robust = _is_robust(rueck)

    status, begruendung = _determine_status(hin, rueck, hin_robust, rueck_robust)

    return BookingAssessment(
        region=region_name,
        status=status,
        begruendung=begruendung,
        hinreise_robust=hin_robust,
        rueckreise_robust=rueck_robust,
    )


def _is_robust(options: list[TransportOption]) -> bool:
    """Eine Richtung (hin oder rück) gilt als robust wenn echte Alternativen existieren."""
    if not options:
        return False

    only_fragile = (
        len(options) == 1
        and options[0].umstiege >= 3
        and not options[0].alternative_am_selben_tag
    )
    if only_fragile:
        return False

    has_alternative = any(o.alternative_am_selben_tag for o in options)
    has_variety = len(options) >= 2
    return has_alternative or has_variety


def _determine_status(
    hin: list[TransportOption],
    rueck: list[TransportOption],
    hin_robust: bool,
    rueck_robust: bool,
) -> tuple[BookingStatus, str]:
    """Mappt die 4 Robustheits-Kombinationen auf Status + Begründung."""
    if not hin and not rueck:
        return BookingStatus.NEIN, "Keine Transportoptionen vorhanden."

    if hin_robust and rueck_robust:
        return BookingStatus.JA, (
            "Hin- und Rückreise robust — Alternativen vorhanden, "
            "mehrere Reisekorridore."
        )

    if not hin_robust and not rueck_robust:
        if hin and rueck:
            max_umstiege = max((o.umstiege for o in hin + rueck), default=0)
            if max_umstiege >= 4:
                return BookingStatus.NEIN, (
                    "Anreise zu fragil — viele Umstiege, keine Alternativen am selben Tag."
                )
            return BookingStatus.UNSICHER, (
                "Hin- und Rückreise ohne verlässliche Alternativen. "
                "Einzelne Verbindungskette ohne Fallback."
            )
        return BookingStatus.NEIN, "Keine vollständigen Transportoptionen."

    schwach = "Rückreise" if not rueck_robust else "Hinreise"
    return BookingStatus.UNSICHER, (
        f"{schwach} nicht ausreichend robust — keine Alternativen am selben Tag."
    )
