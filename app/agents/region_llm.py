"""LLM-basierte Regionen-Vorschläge für den RegionAgent.

Nutzt Claude API um kreativ Regionen vorzuschlagen die über den
statischen Katalog hinausgehen. Der Katalog wird als Kontext mitgegeben,
damit das LLM bekannte Regionen nicht wiederholt sondern ergänzt.
"""

from __future__ import annotations

import json
import logging

from app.llm.client import llm_complete
from app.models.schemas import RegionCandidate

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
Du bist ein Experte für Trekking- und Outdoor-Reisen in Europa.

Schlage Regionen für mehrtägige Trekking-/Biwaktouren vor, basierend auf den Wünschen des Nutzers.

Bereits im Katalog vorhandene Regionen (NICHT wiederholen, sondern ergänzen):
{catalog_names}

Antworte NUR mit einem JSON-Array von Objekten:
[
  {{
    "name": "Regionsname",
    "land": "Land",
    "beschreibung": "1-2 Sätze zur Region",
    "tourcharakter": "z.B. alpin, Wald, Küste, Hochebene",
    "kontrast_zu": "Name einer anderen Region die als Kontrast dient, oder null"
  }}
]

Regeln:
- Schlage 2-4 zusätzliche Regionen vor die GUT zu den Wünschen passen
- Mindestens eine kontrastierende Alternative (z.B. Küste vs. Berge)
- Nur Europa
- Nur Regionen die für mehrtägiges Trekking mit Biwak/Zelt geeignet sind
- Antworte ausschließlich mit dem JSON-Array"""


async def suggest_regions_llm(
    wishes: str,
    catalog_names: list[str],
) -> list[RegionCandidate] | None:
    """Schlägt zusätzliche Regionen via Claude API vor.

    Args:
        wishes: Zusammengefasste Nutzerwünsche
        catalog_names: Namen der bereits vorhandenen Katalog-Regionen

    Returns:
        Liste von RegionCandidate oder None bei Fehler/fehlendem Key.
    """
    system = _SYSTEM_PROMPT.format(
        catalog_names=", ".join(catalog_names) if catalog_names else "(leer)"
    )

    response = await llm_complete(
        system=system,
        user_message=wishes,
        max_tokens=1024,
        temperature=0.8,
    )

    if response is None:
        return None

    try:
        cleaned = response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()

        data = json.loads(cleaned)
        if not isinstance(data, list):
            return None

        candidates = []
        for item in data:
            candidates.append(RegionCandidate(
                name=item["name"],
                land=item["land"],
                beschreibung=item["beschreibung"],
                tourcharakter=item["tourcharakter"],
                kontrast_zu=item.get("kontrast_zu"),
            ))
        return candidates

    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        logger.warning("LLM-RegionAgent: Antwort nicht parsbar: %s", exc)
        return None
