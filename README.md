# Reiseführer

KI-gestützter Reiseplaner für mehrtägige Outdoor- und Trekking-Reisen in Europa.

Automatisiert was bei manueller Planung über viele Webseiten zeitaufwendig ist:
Regionenvorschläge, Saisonbewertung, Anreiseprüfung und Alternativenvergleich — mit
nachvollziehbarer Begründung statt Blackbox.

## Features

- **Freitext-Eingabe** — "5 Tage Anfang Juni, Trekking mit Zelt, ab Berlin" reicht
- **Region-Matching** — Katalogbasiert (~30 Regionen) plus LLM-gestützte Kreativvorschläge
- **Saisonbewertung** — Heuristische Eignung mit Alternativfenstern
- **Echte Anreise-Prüfung** — Deutsche Bahn (via pyhafas) und Flixbus JSON-API
- **Buchbarkeits-Check** — ja / unsicher / nein mit Begründung
- **Ranking** — Top-3 plus Außenseiter-Vorschlag
- **Nutzerprofil** — Dauerpräferenzen werden gelernt (mit expliziter Bestätigung)
- **SSE-Streaming** — Pipeline-Fortschritt live im Frontend
- **Proposal-Chat** — Nachfragen per LLM zu einzelnen Vorschlägen
- **Iterative Verfeinerung** — Vorschläge behalten / verwerfen / Freitext

## Tech Stack

Python 3.13 · FastAPI · Pydantic v2 · httpx · pyhafas · Claude API (optional)

## Quick Start

```bash
# Dependencies
pip install -e ".[dev]"

# Optional: Claude API Key für LLM-Features
export ANTHROPIC_API_KEY=sk-ant-...

# Server starten (Port 8000, auto-reload)
python main.py

# Tests
pytest tests/ -v
```

Frontend unter `http://localhost:8000/`.

Ohne API-Key funktioniert alles — LLM-Features werden automatisch übersprungen
und durch regelbasierte Fallbacks ersetzt.

## Architektur

Modulare Agent-Pipeline auf gemeinsamem `AgentContext`:

```
IntakeAgent
  └─> PreferenceAgent
        └─> RegionAgent
              └─> SeasonAgent
                    └─> TransportAgent
                          └─> BookingValidationAgent
                                └─> RankingAgent
                                      └─> LoggingAgent
```

Jeder Agent implementiert `BaseAgent.run(context) -> context`. Die Pipeline stoppt
bei fehlenden Pflichtfeldern mit konkreten Rückfragen an den Nutzer.

Details: [`docs/context/02_agent_architecture.md`](docs/context/02_agent_architecture.md)

## Projektstruktur

```
app/
  agents/       — 8 Pipeline-Agents + Freitext-Parser
  api/          — FastAPI-Routen + Dependencies
  llm/          — Claude API Wrapper
  models/       — Pydantic-Schemas + API-Modelle
  services/     — PipelineRunner (Orchestrator)
  storage/      — StorageBackend Protocol + FileStorage
  transport/    — DB/HAFAS und Flixbus Provider
data/
  profile/      — Nutzerprofil und Regeln
  region_catalog/ — Regionen-Katalog (JSON)
  sessions/     — Runtime, gitignored
docs/context/   — Designdokumente
frontend/       — Single-Page Testoberfläche
tests/          — pytest (asyncio_mode=auto)
```

## API-Endpunkte

| Methode | Pfad | Zweck |
|---------|------|-------|
| POST | `/api/v1/plan` | Pipeline ausführen |
| POST | `/api/v1/plan/stream` | Pipeline mit SSE-Streaming |
| POST | `/api/v1/sessions/{id}/answer` | Rückfragen beantworten |
| POST | `/api/v1/sessions/{id}/proposals/{rang}/chat` | LLM-Chat zu Vorschlag |
| POST | `/api/v1/sessions/{id}/refine` | Iterativ verfeinern |
| GET | `/api/v1/sessions` | Sessions auflisten |
| GET | `/api/v1/sessions/{id}` | Session laden |
| GET/PUT | `/api/v1/profile` | Nutzerprofil lesen/schreiben |
| GET | `/api/v1/health` | Health-Check |

## Grundprinzipien

- Keine stillen Profiländerungen — jede Lernänderung braucht Nutzer-Bestätigung
- Dauerpräferenz und Session-Wunsch werden strikt getrennt
- Transport-Provider mit automatischem Fallback auf Heuristik bei Netzwerkfehlern
- Dual-Storage: JSON als Source-of-Truth, Markdown als menschenlesbare Spiegelung

## Status

Alle 8 Pipeline-Agents implementiert. Transport nutzt echte Provider. Frontend
funktioniert inkl. SSE-Streaming und Proposal-Chat. Offene Punkte in [`TODO.md`](TODO.md).
