"""Unit-Tests für die pure booking-assessment function."""

from __future__ import annotations

from app.models.schemas import BookingStatus, TransportOption
from app.planner.booking import assess_booking


def _option(
    *,
    hinreise: bool,
    umstiege: int = 1,
    alt: bool = False,
    typ: str = "IC",
    dauer: float = 8.0,
) -> TransportOption:
    return TransportOption(
        typ=typ,
        route="A → B",
        dauer_stunden=dauer,
        umstiege=umstiege,
        alternative_am_selben_tag=alt,
        hinreise=hinreise,
    )


class TestAssessBooking:
    def test_no_options_is_nein(self):
        result = assess_booking("X", [])
        assert result.status == BookingStatus.NEIN
        assert not result.hinreise_robust
        assert not result.rueckreise_robust

    def test_both_directions_with_alternatives_is_ja(self):
        opts = [
            _option(hinreise=True, alt=True),
            _option(hinreise=False, alt=True),
        ]
        result = assess_booking("X", opts)
        assert result.status == BookingStatus.JA
        assert result.hinreise_robust
        assert result.rueckreise_robust

    def test_two_options_per_direction_is_ja(self):
        # Zwei Optionen pro Richtung → robust via has_variety
        opts = [
            _option(hinreise=True),
            _option(hinreise=True, typ="Bus"),
            _option(hinreise=False),
            _option(hinreise=False, typ="Bus"),
        ]
        result = assess_booking("X", opts)
        assert result.status == BookingStatus.JA

    def test_only_hinreise_unsicher(self):
        opts = [
            _option(hinreise=True, alt=True),
            _option(hinreise=True),  # zweite Hin-Option für has_variety
        ]
        result = assess_booking("X", opts)
        assert result.status == BookingStatus.UNSICHER
        assert result.hinreise_robust
        assert not result.rueckreise_robust
        assert "Rückreise" in result.begruendung

    def test_only_rueckreise_unsicher(self):
        opts = [
            _option(hinreise=False, alt=True),
            _option(hinreise=False),
        ]
        result = assess_booking("X", opts)
        assert result.status == BookingStatus.UNSICHER
        assert "Hinreise" in result.begruendung

    def test_single_fragile_option_each_way_is_nein_if_many_transfers(self):
        opts = [
            _option(hinreise=True, umstiege=4, alt=False),
            _option(hinreise=False, umstiege=4, alt=False),
        ]
        result = assess_booking("X", opts)
        assert result.status == BookingStatus.NEIN
        assert "viele Umstiege" in result.begruendung

    def test_single_option_no_alt_few_transfers_unsicher(self):
        opts = [
            _option(hinreise=True, umstiege=1, alt=False),
            _option(hinreise=False, umstiege=1, alt=False),
        ]
        result = assess_booking("X", opts)
        assert result.status == BookingStatus.UNSICHER

    def test_only_hinreise_present_rueckreise_missing(self):
        opts = [_option(hinreise=True, alt=True)]
        result = assess_booking("X", opts)
        # Hin ist einzige Option aber mit alt=True → robust, Rück fehlt ganz
        assert result.status == BookingStatus.UNSICHER
        assert not result.rueckreise_robust

    def test_fragile_single_option_with_3_transfers_not_robust(self):
        # Die "only_fragile" Regel: 1 Option, >=3 Umstiege, keine Alternative
        opts = [_option(hinreise=True, umstiege=3, alt=False)]
        result = assess_booking("X", opts)
        assert not result.hinreise_robust

    def test_region_name_preserved(self):
        result = assess_booking("Lofoten", [])
        assert result.region == "Lofoten"
