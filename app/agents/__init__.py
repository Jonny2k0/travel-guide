"""Hilfsmodule mit externen Abhängigkeiten (LLM, Web-Search, Interview-Chat).

Nach dem Refactor auf den parallelen Planner leben hier nur noch Utility-
Module, keine ``BaseAgent``-Implementierungen mehr. Der Planner in
``app.planner`` ruft sie direkt auf.

Verbliebene Module:
  - ``intake_parser``  — Regex-Freitext-Parser
  - ``intake_llm``     — LLM-basierter Freitext-Parser
  - ``region_llm``     — LLM-Vorschläge für Regionen
  - ``region_web_search`` — Web-Suche nach Hidden-Gems
  - ``trail_search``   — Trail-Recherche per Web
  - ``interview``      — Interview-Chat-State-Machine
"""
