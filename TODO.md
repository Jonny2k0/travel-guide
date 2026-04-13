# TODO

## Offen

- [ ] **BotFactory Testing** — Automatisiertes Testing mit ausgedachten Personas. Jede Persona hat eine Persönlichkeit (gespeichert als MD-File), simuliert echtes Nutzerverhalten durch das gesamte System (Interview → Ergebnisse → Verfeinerung). Agent-Mode: Bots interagieren mit der API und loggen ihre Erfahrungen. Ziel: realistische Belastungstests + UX-Probleme finden.
- [ ] **Wetter-API SeasonAgent** — Kurzfristprognosen (< 30 Tage), z.B. Open-Meteo (kostenlos)
- [ ] **Weitere Transport-Provider** — ResRobot (SJ/Schweden), Rome2Rio (Multi-Modal Fallback)
- [ ] **Phase 6: Lernendes System** — Regeln aktualisieren, Reisetagebuch, Katalog automatisch erweitern
- [ ] **Filter-Slider überarbeiten** — Filter funktionieren technisch, aber die Werte ergeben keinen Sinn (Slider-Ranges passen nicht zu den Daten, UX unklar). Sinnvolle Defaults und bessere Verknüpfung mit den tatsächlichen Trail-/Transport-Daten nötig.
- [ ] **Fähren-Daten** — Keine freie API vorhanden, ggf. Scraping oder Rome2Rio als Fallback
- [ ] **Anthropic API-Anbindung** — Low-Prio: API-Key über console.anthropic.com einrichten für LLM-Features (Interview mit aufbauenden Fragen, kreative Regionen-Vorschläge, Proposal-Chat). Funktioniert aktuell alles auch ohne — nur regelbasiert.

## Erledigt

- [x] **Frontend / UI** — HTML-Testoberfläche unter `frontend/index.html`, serviert auf `http://localhost:8000`
- [x] **LLM-Integration IntakeAgent** — Claude API für Freitext-Parsing, Regex als Fallback
- [x] **LLM-Integration RegionAgent** — Claude API für kreative Regionenvorschläge über Katalog hinaus
