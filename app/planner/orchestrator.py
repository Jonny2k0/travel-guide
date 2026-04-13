"""Zentraler Orchestrator — koordiniert alle Planer-Module.

Kern-Value gegenüber der alten Agent-Pipeline: **Parallelität**.

Ablauf:

```
  load_catalog  ─────────────┐          (startet schon während Intake)
  parse_intake  ─────────────┤
                             ▼
              load_preferences (braucht session)
                             │
                             ▼
                       find_regions
                             │
            ┌────── gather ──┴──────┐
            ▼                        ▼
      score_seasons           query_transports
            │                        │
            └──────── gather ────────┘
                             │
                             ▼
                      assess_bookings  (pure, sync)
                             │
                             ▼
                      rank_proposals   (pure, sync)
                             │
                             ▼
                       save_session
```

Jeder Schritt kann optional ein ``PlanEvent`` über den Callback emittieren,
sodass SSE-Streaming im API-Layer möglich bleibt.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from typing import TYPE_CHECKING

from app.models.schemas import (
    BookingAssessment,
    SeasonAssessment,
)
from app.planner.booking import assess_booking
from app.planner.catalog import CatalogEntry, load_catalog
from app.planner.intake import parse_intake
from app.planner.persistence import build_session_log, save_session
from app.planner.preferences import load_preferences
from app.planner.ranking import RefinementHints, rank_proposals
from app.planner.regions import find_regions
from app.planner.season import score_season
from app.planner.transport import query_transports
from app.planner.types import EventCallback, PlanEvent, PlanResult

if TYPE_CHECKING:
    from app.storage.base import StorageBackend

logger = logging.getLogger(__name__)


async def plan(
    raw_input: dict[str, str],
    storage: StorageBackend | None = None,
    on_event: EventCallback | None = None,
    refinement: RefinementHints | None = None,
    session_id: str | None = None,
    iteration: int = 0,
) -> PlanResult:
    """Führt eine komplette Planung durch.

    Bei fehlenden Pflichtfeldern wird früh mit ``follow_up_questions``
    abgebrochen — keine weiteren Schritte, kein persistiertes SessionLog.
    """
    sid = session_id or _generate_session_id()

    # ---- Phase 0: Catalog-Load parallel zum Intake starten ----
    # load_catalog ist storage-only, braucht keine Session → kann sofort los.
    catalog_task = asyncio.create_task(_safe_load_catalog(storage))

    # ---- Phase 1: Intake ----
    session = await _run_stage(
        "intake",
        parse_intake(raw_input),
        on_event,
    )
    session_request, follow_ups = session

    if follow_ups:
        # Background-Task noch abwarten damit nichts hängt
        await catalog_task
        return PlanResult(
            session_id=sid,
            session_request=None,
            follow_up_questions=follow_ups,
        )

    # ---- Phase 2: Preferences (braucht session) parallel zum schon laufenden Catalog ----
    prefs, catalog = await asyncio.gather(
        _run_stage(
            "preferences", load_preferences(storage, session_request), on_event
        ),
        _await_stage("catalog", catalog_task, on_event),
    )
    catalog_lookup = {e.name: e for e in catalog}

    # ---- Phase 3: Regionen suchen (intern schon parallel) ----
    candidates = await _run_stage(
        "regions",
        find_regions(catalog, session_request, prefs),
        on_event,
    )

    if not candidates:
        return PlanResult(
            session_id=sid,
            session_request=session_request,
            preferences=prefs,
            warnings=["Keine Regionen-Kandidaten gefunden."],
        )

    # ---- Phase 4: Season + Transport PARALLEL über alle Regionen ----
    seasons_list, transports = await asyncio.gather(
        _run_stage(
            "season",
            _score_all_seasons(candidates, session_request, catalog_lookup),
            on_event,
        ),
        _run_stage(
            "transport",
            query_transports(candidates, catalog_lookup, session_request),
            on_event,
        ),
    )
    seasons: dict[str, SeasonAssessment] = {s.region: s for s in seasons_list}

    # ---- Phase 5: Booking (pure, sequenziell schnell genug) ----
    bookings: dict[str, BookingAssessment] = await _run_stage(
        "booking",
        _assess_all_bookings(transports),
        on_event,
    )

    # ---- Phase 6: Ranking (pure) ----
    ranked = await _run_stage(
        "ranking",
        _rank(candidates, seasons, transports, bookings, session_request, refinement),
        on_event,
    )

    # ---- Phase 7: Persist ----
    log = build_session_log(session_request, candidates, ranked, prefs)
    extra = {
        "session_id": sid,
        "raw_input": raw_input,
        "ranked_proposals": [rp.model_dump(mode="json") for rp in ranked],
        "iteration": iteration,
    }
    await _run_stage(
        "persist", save_session(storage, sid, log, extra=extra), on_event
    )

    return PlanResult(
        session_id=sid,
        session_request=session_request,
        preferences=prefs,
        ranked_proposals=ranked,
    )


# ---------------------------------------------------------------------------
# Stage-Wrapper
# ---------------------------------------------------------------------------


async def _run_stage(stage: str, coro, on_event: EventCallback | None):
    """Feuert started/completed/failed Events um einen Coroutine-Call."""
    if on_event:
        await on_event(PlanEvent(stage=stage, type="started"))
    t0 = time.monotonic()
    try:
        result = await coro
    except Exception as exc:
        elapsed = time.monotonic() - t0
        logger.exception("planner stage %s failed", stage)
        if on_event:
            await on_event(
                PlanEvent(
                    stage=stage,
                    type="failed",
                    elapsed_seconds=elapsed,
                    detail={"error": str(exc)},
                )
            )
        raise
    elapsed = time.monotonic() - t0
    if on_event:
        await on_event(
            PlanEvent(stage=stage, type="completed", elapsed_seconds=elapsed)
        )
    return result


async def _await_stage(
    stage: str, task: asyncio.Task, on_event: EventCallback | None
):
    """Wie ``_run_stage`` aber für eine schon laufende Task."""
    if on_event:
        await on_event(PlanEvent(stage=stage, type="started"))
    t0 = time.monotonic()
    try:
        result = await task
    except Exception as exc:
        elapsed = time.monotonic() - t0
        logger.exception("planner stage %s failed", stage)
        if on_event:
            await on_event(
                PlanEvent(
                    stage=stage,
                    type="failed",
                    elapsed_seconds=elapsed,
                    detail={"error": str(exc)},
                )
            )
        raise
    elapsed = time.monotonic() - t0
    if on_event:
        await on_event(
            PlanEvent(stage=stage, type="completed", elapsed_seconds=elapsed)
        )
    return result


# ---------------------------------------------------------------------------
# Innere Bausteine
# ---------------------------------------------------------------------------


async def _safe_load_catalog(storage) -> list[CatalogEntry]:
    try:
        return await load_catalog(storage)
    except Exception as exc:
        logger.warning("catalog load failed: %s", exc)
        return []


async def _score_all_seasons(candidates, session_request, catalog_lookup):
    """Season-Scoring für alle Regionen in einem Thread-Pool-Sprint.

    ``score_season`` ist pure CPU, aber wir wrappen in ``to_thread`` damit der
    Event-Loop während des Scoring-Batches nicht blockiert wird.
    """

    def _score_sync() -> list[SeasonAssessment]:
        von = session_request.reisezeitraum_von
        bis = session_request.reisezeitraum_bis or von
        return [
            score_season(c.name, von, bis, catalog_lookup.get(c.name))
            for c in candidates
        ]

    return await asyncio.to_thread(_score_sync)


async def _assess_all_bookings(transports):
    def _assess_sync():
        return {
            name: assess_booking(name, options)
            for name, options in transports.items()
        }

    return await asyncio.to_thread(_assess_sync)


async def _rank(candidates, seasons, transports, bookings, session, refinement):
    def _rank_sync():
        return rank_proposals(
            candidates, seasons, transports, bookings, session, refinement
        )

    return await asyncio.to_thread(_rank_sync)


def _generate_session_id() -> str:
    """Eindeutige Session-ID: YYYYMMDDTHHMMSS (auf Sekunde)."""
    return datetime.now().strftime("%Y%m%dT%H%M%S")
