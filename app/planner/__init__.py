"""Planner — paralleler Orchestrator, ersetzt die alte Agent-Pipeline.

Pure functions für Scoring (season, booking, ranking) und async Funktionen
für I/O-lastige Schritte (regions, transport, intake). Zentraler Einstieg:
``planner.orchestrator.plan``.
"""
