"""SeasonAgent – Saisonale Eignung bewerten.

Verantwortung:
  - Jahreszeit / Klimatauglichkeit bewerten
  - Offseason-Chancen finden
  - Reisefenster optimieren
  - „Warum jetzt / warum nicht jetzt" formulieren

Arbeitet heuristisch auf Basis des Regionen-Katalogs (beste_monate,
akzeptable_monate). Später erweiterbar um echte Wetter-APIs und
Kurzfristprognosen (< 30 Tage).
"""

from __future__ import annotations

from datetime import date

from app.agents.base import BaseAgent
from app.agents.region import CatalogEntry
from app.models.schemas import AgentContext, SeasonAssessment


# Monatsnamen für die Textgenerierung
_MONATSNAMEN = [
    "", "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]


class SeasonAgent(BaseAgent):

    name = "SeasonAgent"

    async def run(self, context: AgentContext) -> AgentContext:
        req = context.session_request
        if not req:
            return context

        catalog = await self._load_catalog(context)
        catalog_lookup = {e.name: e for e in catalog}

        zeitraum_von = req.reisezeitraum_von or date.today()
        zeitraum_bis = req.reisezeitraum_bis or zeitraum_von

        assessments: list[SeasonAssessment] = []
        for region in context.region_candidates:
            entry = catalog_lookup.get(region.name)
            assessment = self._assess(region.name, zeitraum_von, zeitraum_bis, entry)
            assessments.append(assessment)

        context.season_assessments = assessments
        return context

    # ------------------------------------------------------------------
    # Bewertungslogik
    # ------------------------------------------------------------------

    def _assess(
        self,
        region_name: str,
        von: date,
        bis: date,
        entry: CatalogEntry | None,
    ) -> SeasonAssessment:
        """Bewertet die saisonale Eignung einer Region für einen Zeitraum."""

        # Alle Monate im Reisezeitraum ermitteln
        monate = self._months_in_range(von, bis)

        if not entry:
            return SeasonAssessment(
                region=region_name,
                zeitraum_von=von,
                zeitraum_bis=bis,
                eignung=0.5,
                warum_jetzt="Keine Katalogdaten vorhanden — Eignung unklar.",
                warum_nicht_jetzt="Ohne Klimadaten keine Einschätzung möglich.",
            )

        beste = set(entry.beste_monate)
        akzeptabel = set(entry.akzeptable_monate)
        alle_ok = beste | akzeptabel

        # Eignung berechnen
        if not monate:
            eignung = 0.5
        else:
            scores = []
            for m in monate:
                if m in beste:
                    scores.append(1.0)
                elif m in akzeptabel:
                    scores.append(0.6)
                else:
                    scores.append(0.15)
            eignung = round(sum(scores) / len(scores), 2)

        # Texte generieren
        warum_jetzt = self._warum_jetzt(monate, beste, akzeptabel, entry)
        warum_nicht_jetzt = self._warum_nicht_jetzt(monate, beste, akzeptabel, entry)
        offseason = self._offseason_chancen(monate, alle_ok, entry)
        alternatives_fenster = self._alternatives_fenster(monate, beste, entry)

        return SeasonAssessment(
            region=region_name,
            zeitraum_von=von,
            zeitraum_bis=bis,
            eignung=eignung,
            warum_jetzt=warum_jetzt,
            warum_nicht_jetzt=warum_nicht_jetzt,
            offseason_chancen=offseason,
            alternatives_fenster=alternatives_fenster,
        )

    # ------------------------------------------------------------------
    # Textgenerierung
    # ------------------------------------------------------------------

    def _warum_jetzt(
        self, monate: list[int], beste: set[int], akzeptabel: set[int], entry: CatalogEntry
    ) -> str:
        in_bester = [m for m in monate if m in beste]
        if len(in_bester) == len(monate):
            return f"Optimaler Zeitraum für {entry.name} — beste Saison."
        if in_bester:
            namen = ", ".join(_MONATSNAMEN[m] for m in in_bester)
            return f"{namen} {'ist' if len(in_bester) == 1 else 'sind'} in der besten Saison für {entry.name}."
        in_akz = [m for m in monate if m in akzeptabel]
        if in_akz:
            return f"Akzeptabler Zeitraum — nicht optimal, aber machbar für {entry.name}."
        return f"Keine besonders gute Saison für {entry.name} im gewählten Zeitraum."

    def _warum_nicht_jetzt(
        self, monate: list[int], beste: set[int], akzeptabel: set[int], entry: CatalogEntry
    ) -> str:
        schlecht = [m for m in monate if m not in beste and m not in akzeptabel]
        if not schlecht:
            return "Keine wesentlichen saisonalen Einschränkungen."
        namen = ", ".join(_MONATSNAMEN[m] for m in schlecht)
        return (
            f"{namen}: außerhalb der empfohlenen Saison für {entry.name}. "
            f"Mögliche Risiken: Kälte, Schnee, gesperrte Wege oder eingeschränkte Infrastruktur."
        )

    def _offseason_chancen(
        self, monate: list[int], alle_ok: set[int], entry: CatalogEntry
    ) -> str | None:
        schlecht = [m for m in monate if m not in alle_ok]
        if not schlecht:
            return None
        # Prüfen ob es Offseason-Vorteile gibt
        vorteile = []
        if "günstig" in entry.tags:
            vorteile.append("günstigere Preise")
        vorteile.append("weniger Touristen")
        vorteile.append("mehr Einsamkeit")
        return f"Offseason-Chancen: {', '.join(vorteile)}. Aber Wetter-Risiko beachten."

    def _alternatives_fenster(
        self, monate: list[int], beste: set[int], entry: CatalogEntry
    ) -> str | None:
        if all(m in beste for m in monate):
            return None  # Bereits optimal
        if not beste:
            return None
        beste_namen = ", ".join(_MONATSNAMEN[m] for m in sorted(beste))
        return f"Optimales Fenster für {entry.name}: {beste_namen}."

    # ------------------------------------------------------------------
    # Hilfsmethoden
    # ------------------------------------------------------------------

    @staticmethod
    def _months_in_range(von: date, bis: date) -> list[int]:
        """Gibt alle Monate zurück die der Zeitraum berührt."""
        if bis < von:
            return [von.month]
        monate = []
        m = von.month
        y = von.year
        while (y, m) <= (bis.year, bis.month):
            monate.append(m)
            m += 1
            if m > 12:
                m = 1
                y += 1
        return monate

    async def _load_catalog(self, context: AgentContext) -> list[CatalogEntry]:
        if not context.storage:
            return []
        data = await context.storage.read_json("region_catalog", "region_catalog")
        if not data or not isinstance(data, list):
            return []
        return [CatalogEntry.model_validate(entry) for entry in data]
