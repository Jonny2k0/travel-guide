# Learning Protocol — Multi-Agent System Design

Implizite Learnings aus dem Reiseführer-Projekt, übertragbar auf andere Multi-Agent-Systeme.

## Architektur

### Pipeline mit geteiltem Kontext statt Message-Passing
Alle Agents arbeiten auf einem gemeinsamen `AgentContext`-Objekt, das durch die Pipeline fließt. Jeder Agent liest was er braucht und schreibt seine Ergebnisse zurück. Das ist simpler als Message-Queues zwischen Agents und macht den Datenfluss nachvollziehbar — man kann jederzeit den Context dumpen und sehen was jeder Agent beigetragen hat.

### NotImplementedError als Skip-Signal
Während der Entwicklung werfen unfertige Agents `NotImplementedError`. Der PipelineRunner fängt das und überspringt sie mit einer Warnung. Das ermöglicht inkrementelle Entwicklung — man kann einen Agent nach dem anderen implementieren und die Pipeline liefert trotzdem Teilergebnisse. Ohne dieses Pattern wäre die Pipeline erst nutzbar wenn alle 8 Agents fertig sind.

### Heuristik zuerst, dann echte Daten, dann LLM
Jeder Agent wurde in drei Stufen implementiert:
1. **Stub** (NotImplementedError) — Pipeline läuft, Agent wird übersprungen
2. **Heuristik** — deterministische Logik mit Katalogdaten/Tabellen, testbar ohne Netzwerk
3. **Echte Provider / LLM** — externe APIs mit automatischem Fallback auf Heuristik

Dieses Pattern erlaubt: Tests ohne Netzwerk, Entwicklung ohne API-Keys, graceful degradation in Produktion.

### Storage als Protocol, nicht als Basisklasse
`StorageBackend` ist ein Python Protocol (structural typing), keine ABC. Agents hängen von der Form der Schnittstelle ab, nicht von einer Klassenhierarchie. Das macht Mocking in Tests trivial und erlaubt später den Austausch (z.B. SQLite statt Dateien) ohne jede Agent-Klasse anzufassen.

### Dual-Write: JSON als Source-of-Truth, Markdown als Ansicht
Jede persistierte Entity wird in JSON (für Agents/Code) und Markdown (für Menschen) geschrieben. JSON wird zuerst geschrieben — wenn das Markdown-Rendering fehlschlägt, sind die Daten trotzdem sicher. Markdown ist eine abgeleitete Ansicht, nie die Quelle.

## Agent-Design

### Klare Input/Output-Grenzen pro Agent
Jeder Agent dokumentiert in seinem Docstring exakt welche Felder er aus dem Context liest und welche er schreibt. Das ist wichtiger als die Implementierung — es definiert den Vertrag, gegen den andere Agents und Tests arbeiten.

### Pipeline-Halt bei Rückfragen
Wenn der IntakeAgent feststellt, dass Pflichtfelder fehlen, setzt er `follow_up_questions` und gibt den Context zurück ohne `session_request` zu setzen. Der PipelineRunner erkennt das und stoppt — kein weiterer Agent läuft. Das ist besser als alle Agents mit unvollständigen Daten durchlaufen zu lassen.

### Keine stillen Profiländerungen
Agents dürfen beobachten und Vorschläge machen ("Du planst oft lange Touren — soll ich das als Präferenz merken?"), aber NIEMALS das Nutzerprofil eigenständig ändern. Jede Änderung braucht explizite Bestätigung. Das baut Vertrauen auf.

### Verwerfungsregeln vor Scoring
Der RankingAgent wendet zuerst harte Verwerfungsregeln an (Buchbarkeit=nein, Saison<0.2, Rückreise nicht belastbar) und scored erst die verbleibenden Kandidaten. Das verhindert, dass ein schlechter Vorschlag durch hohe Scores in anderen Dimensionen trotzdem Top-3 wird.

## Entwicklungsansatz

### Datenmodelle zuerst, dann Agents
Die Pydantic-Modelle (SessionRequest, RegionCandidate, TransportOption, etc.) wurden vor den Agents definiert. Das zwingt dazu, den Datenfluss durchzudenken bevor man Logik schreibt. Änderungen an Modellen später sind teuer weil sie alle Agents betreffen.

### Tests pro Agent + ein End-to-End-Test
Jeder Agent hat eigene Unit-Tests mit isoliertem Storage (tmp_path). Zusätzlich gibt es einen Pipeline-Integrationstest der alle 8 Agents durchlaufen lässt und prüft ob am Ende ein vollständiges Ergebnis herauskommt. Der E2E-Test fängt Integrationsprobleme die Unit-Tests nicht sehen.

### Regionen-Katalog als Seed-Daten
Statt Regionen zur Laufzeit zu generieren, gibt es einen statischen Katalog (JSON) mit ~15 europäischen Trekking-Regionen inkl. Tags, besten Monaten, Anreise-Hubs. Der RegionAgent scored und filtert diesen Katalog. Das macht das Verhalten reproduzierbar und testbar. LLM-Vorschläge ergänzen den Katalog, ersetzen ihn nicht.

### Transport-Provider als austauschbare Module
Jeder Transport-Anbieter (DB, Flixbus) ist ein eigenes Modul mit einheitlicher `search()`-Schnittstelle. Der TransportAgent ruft alle Provider parallel ab und kombiniert die Ergebnisse. Neue Anbieter (SJ, Rome2Rio) sind ein neues File + eine Zeile im TransportAgent — kein Refactoring nötig.

## Was ich anders machen würde

### Streaming von Anfang an einplanen
Die Pipeline läuft synchron durch alle Agents und gibt erst am Ende ein Ergebnis zurück. Für eine gute UX braucht man per-Agent-Fortschrittsmeldungen. Das nachzurüsten (SSE/Callbacks) ist machbar aber wäre einfacher gewesen wenn der PipelineRunner von Anfang an ein Event-System gehabt hätte.

### Session-State für Iteration früher modellieren
Die Pipeline ist aktuell ein One-Shot: Anfrage rein, Ergebnis raus. Iteratives Verfeinern ("entferne #3, mehr wie #1") erfordert nachträglich neue Felder im AgentContext und neue API-Endpunkte. Hätte man den iterativen Flow von Anfang an mitgedacht, wäre das Context-Modell sauberer.

### Frontend nicht bis zuletzt aufschieben
Ein minimales Frontend früher hätte die UX-Lücken (kein Drill-Down, kein Weitermachen) früher sichtbar gemacht und die Backend-API-Gestaltung beeinflusst.

## Nachträglich gelernt (Iteration 2)

### SSE-Streaming via Callback nachgerüstet — gut machbar
Den PipelineRunner um einen optionalen `on_event`-Callback zu erweitern war überraschend sauber: ein Parameter mit Default `None`, 4 Stellen im Loop wo Events emittiert werden. Alle bestehenden Tests liefen ohne Änderung weiter (der Callback ist optional). SSE über `StreamingResponse` mit `asyncio.Queue` ist robuster als WebSockets für diesen Use-Case (Fire-and-Forget Events, keine bidirektionale Kommunikation nötig).

### Per-Entity-Chat als generisches Pattern
Einen LLM-Chat-Endpunkt pro Vorschlag zu bauen folgt einem Pattern das auf jede Entity in einem Multi-Agent-System übertragbar ist: Lade die Entity-Daten, baue einen System-Prompt der alle Felder enthält, stelle eine Frage. Der Fallback ohne API-Key (strukturierte Daten direkt anzeigen statt LLM-Antwort) ist wichtig — das Feature muss auch offline funktionieren.

### Iteration über den Context, nicht über die API-Ebene
Die Refine-Logik (keep/discard/freitext) wird über neue Felder im AgentContext modelliert, nicht als separater API-Flow. Der RankingAgent prüft `discarded_proposals` und `kept_proposals` und passt sein Scoring an. Das ist besser als einen eigenen Refine-Agent zu bauen, weil die bestehende Pipeline-Infrastruktur wiederverwendet wird.

### Externe API-Calls: parallel + Circuit-Breaker von Anfang an
Der TransportAgent fragt 2 Provider × 2 Richtungen × N Regionen ab. Sequentiell dauert das bei 6 Regionen ~40+ Sekunden. Mit `asyncio.gather()` auf drei Ebenen (Provider-Calls pro Region + Regionen untereinander) sinkt das auf die Dauer des langsamsten einzelnen Calls. Dazu gehört ein Circuit-Breaker: wenn ein Provider beim ersten Call mit Connection-Error scheitert (DNS, Timeout), wird er für die gesamte Session deaktiviert statt bei jeder Region erneut zu scheitern. Das reduzierte die Testzeit von 150s auf 18s — 8x schneller. **Learning: bei Agents die externe APIs aufrufen, immer parallel + Circuit-Breaker einplanen, auch wenn es zunächst "nur ein paar Calls" sind.**
