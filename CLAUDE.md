# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Reiseführer — KI-gestützter Reiseplaner für mehrtägige Outdoor-/Trekking-Reisen in Europa.
Zielstack: Python 3.13, FastAPI, Pydantic. Designdokumente liegen in `docs/context/`.

## Commands

```bash
# Dependencies installieren
pip install -e ".[dev]"

# Server starten (Port 8000, auto-reload)
python main.py

# Tests
pytest tests/ -v

# Einzelnen Test
pytest tests/test_intake.py::TestIntakeAgent::test_complete_input_creates_session_request -v
```

## Architecture

Modulare Agent-Pipeline — kein monolithischer Super-Agent. Jeder Agent hat klare Inputs/Outputs
und arbeitet auf einem gemeinsamen `AgentContext` (definiert in `app/models/schemas.py`).

### Module

```
app/
  api/          — FastAPI-Routen + Dependencies
  agents/       — 8 Pipeline-Agents + Freitext-Parser
  services/     — PipelineRunner (Orchestrator)
  models/       — Pydantic-Schemas (schemas.py) + API-Modelle (api.py)
  storage/      — StorageBackend Protocol + FileStorage (JSON/Markdown)
  prompts/      — (Platzhalter für LLM-Prompts)
  exporters/    — (Platzhalter für Markdown-Export)
```

### Pipeline-Reihenfolge

```
IntakeAgent → PreferenceAgent → RegionAgent → SeasonAgent → TransportAgent → BookingValidationAgent → RankingAgent → LoggingAgent
```

| Agent | Modul | Aufgabe |
|---|---|---|
| IntakeAgent | `app/agents/intake.py` | Freitext parsen (regex), SessionRequest erzeugen, Rückfragen bei fehlenden Feldern |
| PreferenceAgent | `app/agents/preference.py` | Dauerprofil laden, Session-Wünsche kombinieren, Lernvorschläge |
| RegionAgent | `app/agents/region.py` | Katalogbasiert ~10 Kandidaten + Kontrast-Alternativen scoren |
| SeasonAgent | `app/agents/season.py` | Heuristische Saison-Eignung (0-1), Warum jetzt/nicht, Alternativfenster |
| TransportAgent | `app/agents/transport.py` | Echte Provider (DB/HAFAS, Flixbus-API) + Heuristik-Fallback |
| BookingValidationAgent | `app/agents/booking_validation.py` | Robustheit prüfen → BookingStatus (ja/unsicher/nein) |
| RankingAgent | `app/agents/ranking.py` | Verwerfungsregeln, Score (0-10), Top-3 + Außenseiter |
| LoggingAgent | `app/agents/logging_agent.py` | SessionLog + Markdown-Zusammenfassung in data/sessions/ |

Alle 8 Agents implementiert. TransportAgent nutzt echte Provider (DB via pyhafas, Flixbus via JSON-API)
mit automatischem Fallback auf Heuristik bei Netzwerkfehler.

### Transport-Provider (`app/transport/`)

| Provider | Modul | Datenquelle | Preise? |
|---|---|---|---|
| DB | `db_provider.py` | HAFAS (pyhafas) | Nein |
| Flixbus | `flixbus_provider.py` | JSON-API (global.api.flixbus.com) | Ja |

`TransportProvider` Protocol in `base.py`. `JourneyResult`/`Leg` als gemeinsame Datentypen.

### LLM-Integration (`app/llm/`)

- `client.py` — `llm_complete()` Wrapper für Claude API, `get_llm_client()` mit Key aus `ANTHROPIC_API_KEY`
- `app/agents/intake_llm.py` — LLM-basierter Freitext-Parser (Fallback: Regex in `intake_parser.py`)
- `app/agents/region_llm.py` — LLM-basierte Regionenvorschläge (ergänzt den statischen Katalog)
- Ohne API-Key funktioniert alles — LLM-Features werden dann automatisch übersprungen

### Frontend (`frontend/`)

- `index.html` — Single-Page Testoberfläche, serviert auf `http://localhost:8000/`
- Zwei-Spalten-Layout: Hauptbereich (Eingabe + Ergebnisse) + Pipeline-Log (rechts)
- **SSE-Streaming**: Pipeline-Fortschritt live im Log-Panel (Agent-für-Agent)
- **Klickbare Vorschläge**: Expand zu Detail-Ansicht mit Transport, Saison, Buchbarkeit, Praxis-Infos
- **Proposal-Chat**: Pro Vorschlag LLM-Fragen stellen (oder Fallback-Daten ohne API-Key)
- **Rückfragen beantworten**: Input-Felder bei fehlenden Pflichtfeldern, Pipeline läuft erneut
- **Verfeinern**: Behalten/Verwerfen-Buttons + Freitext → iterative Verbesserung

### Key types

- `AgentContext` — durchgereicht durch die gesamte Pipeline, akkumuliert Ergebnisse. `raw_input` enthält die API-Eingabe, `follow_up_questions` stoppt die Pipeline bei fehlenden Pflichtfeldern. `storage` wird vom PipelineRunner injiziert (nicht serialisiert).
- `BaseAgent` (`app/agents/base.py`) — abstrakte Basisklasse, jeder Agent implementiert `async run(context) -> context`
- Datenmodelle in `app/models/schemas.py`: `SessionRequest`, `UserPreferences`, `RegionCandidate`, `SeasonAssessment`, `TransportOption`, `BookingAssessment`, `RankedProposal`, `TravelProposal`, `SessionLog`
- API-Modelle in `app/models/api.py`: `PlanRequest`, `PlanResponse`

### API-Endpunkte

| Methode | Pfad | Zweck |
|---------|------|-------|
| POST | `/api/v1/plan` | Pipeline ausführen |
| POST | `/api/v1/plan/stream` | Pipeline mit SSE-Streaming |
| POST | `/api/v1/sessions/{id}/answer` | Rückfragen beantworten → Pipeline erneut |
| POST | `/api/v1/sessions/{id}/proposals/{rang}/chat` | LLM-Chat zu einem Vorschlag |
| POST | `/api/v1/sessions/{id}/refine` | Iterativ verfeinern (keep/discard/freitext) |
| GET | `/api/v1/sessions` | Vergangene Sessions auflisten |
| GET | `/api/v1/sessions/{id}` | Einzelne Session laden |
| GET | `/api/v1/profile` | Nutzerprofil lesen |
| PUT | `/api/v1/profile` | Nutzerprofil aktualisieren |
| GET | `/api/v1/health` | Health-Check |

### Storage

Dual-Format: JSON (Source-of-Truth für Agents) + Markdown (menschenlesbar). `StorageBackend` Protocol in `app/storage/base.py`, Implementierung in `app/storage/file_storage.py`.

```
data/
  profile/        — user_profile.json/.md, preference_rules.json
  sessions/       — pro Session .json (Runtime, in .gitignore)
  trip_history/   — vergangene Reisen
  region_catalog/ — region_catalog.json
  logs/           — decision_log.md, validation_log.md (Runtime, in .gitignore)
```

### Grundregeln (aus Architektur-Dok)

- Keine stillen Profiländerungen — jede Lernänderung braucht Nutzer-Bestätigung
- Dauerpräferenz und Session-Wunsch strikt trennen
- Nachvollziehbare Begründungen statt Blackbox
