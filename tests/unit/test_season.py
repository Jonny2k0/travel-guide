"""Unit-Tests für die pure season-scoring function."""

from __future__ import annotations

from datetime import date

import pytest

from app.planner.catalog import CatalogEntry
from app.planner.season import months_in_range, score_season


@pytest.fixture
def lofoten() -> CatalogEntry:
    return CatalogEntry(
        name="Lofoten",
        land="Norwegen",
        beschreibung="test",
        tourcharakter="alpin",
        tags=["abgelegen", "küste"],
        beste_monate=[6, 7, 8],
        akzeptable_monate=[5, 9],
        anreise_hub="Bodø",
    )


class TestMonthsInRange:
    def test_single_month(self):
        assert months_in_range(date(2026, 6, 10), date(2026, 6, 20)) == [6]

    def test_spans_two_months(self):
        assert months_in_range(date(2026, 6, 25), date(2026, 7, 5)) == [6, 7]

    def test_spans_year_boundary(self):
        assert months_in_range(date(2026, 12, 20), date(2027, 2, 5)) == [12, 1, 2]

    def test_reversed_dates_fallback(self):
        # Wenn bis < von kommt nur der Startmonat raus (defensiver Fallback)
        assert months_in_range(date(2026, 7, 1), date(2026, 6, 1)) == [7]


class TestScoreSeason:
    def test_best_month_perfect_score(self, lofoten):
        result = score_season("Lofoten", date(2026, 7, 1), date(2026, 7, 10), lofoten)
        assert result.eignung == 1.0
        assert "beste Saison" in result.warum_jetzt

    def test_acceptable_month_medium_score(self, lofoten):
        result = score_season("Lofoten", date(2026, 5, 1), date(2026, 5, 10), lofoten)
        assert result.eignung == 0.6

    def test_off_season_low_score(self, lofoten):
        result = score_season("Lofoten", date(2026, 1, 1), date(2026, 1, 10), lofoten)
        assert result.eignung == 0.15
        assert "außerhalb der empfohlenen Saison" in result.warum_nicht_jetzt

    def test_mixed_months_averages(self, lofoten):
        # Juni (1.0) + Mai (0.6) gemittelt → 0.8
        result = score_season("Lofoten", date(2026, 5, 15), date(2026, 6, 15), lofoten)
        assert result.eignung == pytest.approx(0.8, abs=0.01)

    def test_no_catalog_entry_neutral(self):
        result = score_season("Unbekannt", date(2026, 6, 1), date(2026, 6, 10), None)
        assert result.eignung == 0.5
        assert "Keine Katalogdaten" in result.warum_jetzt

    def test_alternatives_fenster_when_off_season(self, lofoten):
        result = score_season("Lofoten", date(2026, 1, 1), date(2026, 1, 10), lofoten)
        assert result.alternatives_fenster is not None
        assert "Juni" in result.alternatives_fenster

    def test_no_alternatives_when_already_best(self, lofoten):
        result = score_season("Lofoten", date(2026, 7, 1), date(2026, 7, 5), lofoten)
        assert result.alternatives_fenster is None

    def test_offseason_chancen_only_when_off(self, lofoten):
        off = score_season("Lofoten", date(2026, 1, 1), date(2026, 1, 5), lofoten)
        assert off.offseason_chancen is not None
        assert "weniger Touristen" in off.offseason_chancen

        on = score_season("Lofoten", date(2026, 7, 1), date(2026, 7, 5), lofoten)
        assert on.offseason_chancen is None

    def test_region_name_in_result(self, lofoten):
        result = score_season("Lofoten", date(2026, 7, 1), date(2026, 7, 10), lofoten)
        assert result.region == "Lofoten"
        assert result.zeitraum_von == date(2026, 7, 1)
        assert result.zeitraum_bis == date(2026, 7, 10)
