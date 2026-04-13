# Interview-Protokoll: Reiseplaner für Campingreisen per ÖPNV / Flug

## Status
- Erstellt am: 2026-04-12
- Zweck: Strukturierte Anforderungsaufnahme als Kontextdatei für die spätere Konzeption und Implementierung

## Projektziel (aus dem bisherigen Briefing)
Ein Reiseplaner für Campingreisen, der:
- Anreise per Bus, Bahn und ggf. Flug berücksichtigt
- nicht mit festen Zielorten arbeitet, sondern Alternativen generiert und vergleicht
- Reisezeitraum und Reisedauer flexibel aus Wetterlage, Saison, Anreiseaufwand und Aktivitätsprofil ableitet
- User-Präferenzen langfristig speichert, aber bei schlechter Eignung für den gewünschten Zeitraum sinnvolle Alternativen vorschlägt
- auf zuverlässige Datenquellen und APIs statt reinem Web-Scraping setzt

---

## Interviewfragen
*(Noch unbeantwortet)*

### 1. Hauptziel und Nutzen
1. Was soll der Reiseplaner in einem Satz für dich leisten?
2. Was ist wichtiger: möglichst gute Zielvorschläge, möglichst gute Transportoptionen oder möglichst gute Wetter-/Saisonlogik?
3. Soll das Tool eher inspirieren ("wo könnte ich hin?") oder eher konkrete Reiseentscheidungen vorbereiten?

### 2. Zielgruppe
4. Ist das Tool nur für dich oder für mehrere Nutzer gedacht?
5. Soll es eher für Einsteiger im Camping funktionieren, für erfahrene Outdoor-Leute oder für beides?
6. Soll es später Benutzerkonten geben oder erstmal nur ein lokales Profil?

### 3. Reisearten
7. Geht es nur um Camping mit Zelt oder auch um Van, Hütte, Trekkinghütten, Biwak, Glamping?
8. Sind Mehrtageswanderungen mit Etappen ein Kernfall oder eher Standcamping mit Tageswanderungen?
9. Soll Wildcampen-relevante Information berücksichtigt werden oder nur legale Camping-/Stellplätze?

### 4. Verkehrsmittel und Mobilität
10. Welche Anreiseformen sollen in Version 1 sicher unterstützt werden: Bahn, Fernbus, Nahverkehr, Flug?
11. Sollen Kombinationen möglich sein, z. B. Bahn + Bus + letzte Meile zu Fuß?
12. Soll die "letzte Meile" per Fußweg, Taxi, Fahrrad, Shuttle oder Mietwagen berücksichtigt werden?
13. Soll Flug nur als Ausnahme gelten oder vollwertig mit Bahn/Bus konkurrieren?
14. Gibt es No-Gos, z. B. kein Nachtbus, keine zu knappen Umstiege, keine Billigairlines?

### 5. Startpunkt und Suchraum
15. Von wo startet die Reise typischerweise? Immer derselbe Wohnort oder variabel?
16. Welcher geografische Suchraum ist relevant: Deutschland, Europa, weltweit?
17. Soll der Planer zuerst Regionen finden und daraus konkrete Ziele ableiten, oder direkt konkrete Orte/Plätze?

### 6. Wetter- und Saisonlogik
18. Welche Wetterkriterien sollen prinzipiell einfließen?
19. Wie wichtig sind Temperaturgrenzen im Vergleich zu Niederschlag, Wind, Schneelage und Luftfeuchtigkeit?
20. Sollen historische Klimadaten für Vorselektion genutzt werden?
21. Soll zusätzlich eine kurzfristige Wetterprognose für die konkrete Buchungs-/Abreiseentscheidung einfließen?
22. Wie sollen Grenzwerte modelliert werden: harte Ausschlüsse, weiche Bewertung oder beides?
23. Sollen Extremwetter, Waldbrandrisiko, Gewitterrisiko oder Pollen/UV ebenfalls berücksichtigt werden?

### 7. Reisedauer und Timing
24. Soll der Planer den besten Reisezeitraum aktiv vorschlagen, auch wenn der User nur "irgendwann im Frühjahr" sagt?
25. Soll er verschiedene Dauern simulieren, z. B. Wochenende, 5 Tage, 10 Tage?
26. Wie soll die empfohlene Reisedauer hergeleitet werden: aus Wanderstrecken, Anreiseaufwand, Kosten, Regionstyp?
27. Soll eine lange Anreise automatisch eine längere Mindestaufenthaltsdauer rechtfertigen?
28. Sollen Ferien, Feiertage und Wochenenden in die Planung einbezogen werden?

### 8. Outdoor-/Aktivitätsprofil
29. Welche Aktivitäten sollen zentral berücksichtigt werden: Wandern, Trekking, Baden, Kanu, Bikepacking, Klettern?
30. Soll Terrain klassifiziert werden, z. B. flach, Mittelgebirge, hochalpin, Küste, Wald?
31. Sollen körperliche Anforderungen oder Fitnesslevel berücksichtigt werden?
32. Sollen maximale Tageskilometer, Höhenmeter oder Etappenlängen definierbar sein?
33. Sollen Ruhe-/Regentage in längere Reisen eingeplant werden?

### 9. Equipment und Komfort
34. Welche Ausrüstung soll speicherbar sein?
35. Sollen fehlende Ausrüstungsgegenstände aktiv zu Alternativvorschlägen führen?
36. Soll das System Reisen vermeiden, die spezielles Equipment erfordern, das nicht vorhanden ist?
37. Wie wichtig sind Komfortfaktoren wie Dusche, Toilette, Strom, Trinkwasser, Einkaufsmöglichkeiten?
38. Soll zwischen minimalistischer Outdoor-Reise und komfortabler Campingplatz-Reise unterschieden werden?

### 10. Budget und Buchbarkeit
39. Soll ein Budget berücksichtigt werden?
40. Sollen Transportkosten, Campingplatzkosten und ggf. Zusatzkosten getrennt dargestellt werden?
41. Soll der Planer nur Empfehlungen geben oder auch buchungsnahe Ergebnisse erzeugen?
42. Sollen nur direkt buchbare Optionen gezeigt werden oder auch "theoretisch gute" Ziele?

### 11. Datenquellen und technische Architektur
43. Welche Priorität haben diese Datenbereiche: Transport, Wetter, Campingplätze, Wanderwege, Gelände?
44. Hast du schon bevorzugte APIs oder Anbieter im Kopf?
45. Sollen Coding Agents eigenständig mehrere APIs orchestrieren und Szenarien simulieren?
46. Soll das System deterministisch nachvollziehbar sein oder dürfen LLM-Agenten heuristisch gewichten?
47. Wie wichtig ist Transparenz der Entscheidung: Score je Kriterium, Begründung, Ranking?

### 12. Personalisierung und Speicherlogik
48. Welche Präferenzen sollen langfristig gespeichert werden?
49. Soll es feste Präferenzen und flexible Session-Präferenzen geben?
50. Soll das System aktiv sagen: "Normalerweise magst du X, aber im gewünschten Zeitraum passt Y besser"?
51. Wie stark soll es von bisherigen Entscheidungen lernen?
52. Soll der Nutzer Präferenzen jederzeit überschreiben können?

### 13. Ausgabeformat und UX
53. Wie soll ein Ergebnis aussehen: Ranking, Kartenansicht, Reise-Steckbriefe, Vergleichstabelle?
54. Sollen Alternativen als "beste Matches" oder als bewusst kontrastierende Optionen angezeigt werden?
55. Soll der Planer eher wenige kuratierte Vorschläge oder viele Optionen liefern?
56. Sollen Unsicherheiten explizit markiert werden, z. B. bei Wetter oder Verfügbarkeit?

### 14. Technischer Rahmen des Produkts
57. Denkst du an eine Web-App, Desktop-App, Notebook-Prototyp oder API-first Backend?
58. Soll zuerst ein MVP entstehen? Wenn ja, was muss im MVP unbedingt drin sein?
59. Welche Sprache / welches Backend-Ökosystem bevorzugst du?
60. Soll es lokal laufen oder mit Cloud-Diensten?

### 15. Erfolgskriterien
61. Woran würdest du erkennen, dass der Reiseplaner gut funktioniert?
62. Was wären typische Fehlentscheidungen, die das System unbedingt vermeiden muss?
63. Was wäre für dich ein beeindruckendes erstes Ergebnis des Systems?

---

## Antworten

### Runde 1 – Nutzerantworten

#### 1. Hauptziel und Nutzen
1. **Was soll der Reiseplaner in einem Satz leisten?**  
   Der Reiseplaner soll automatisiert sinnvolle Reisevorschläge für mehrtägige Biwaktouren erzeugen, damit nicht manuell viele Webseiten durchsucht und Optionen auf einem Notizzettel verglichen werden müssen.

2. **Was ist wichtiger?**  
   Höchste Priorität haben:
   - Transportlogik
   - Preisvergleich der Anreise
   - Saisonlogik  
   Zielvorschläge sollen begründet verglichen werden.

3. **Inspirations- oder Entscheidungswerkzeug?**  
   Eher konkrete, automatisiert recherchierte und begründet verglichene Reisealternativen als bloße Inspiration.

#### 2. Zielgruppe
4. **Nur für dich oder mehrere Nutzer?**  
   Nur für den Nutzer selbst.

5. **Benutzerkonten / App-Kontext**  
   Geplant ist ein App-Aufbau mit API-Key-Anbindung an Claude Code oder ChatGPT Subscription, damit Agents Recherche und Vergleich durchführen können.

#### 3. Reisearten
6. **Welche Reisearten?**  
   Schwerpunkt sind mehrtägige Biwaktouren mit kompletter Ausrüstung im Rucksack.  
   Unterstützte Unterkunfts-/Übernachtungsarten perspektivisch:
   - Zeltcamping
   - Van als Option
   - Hütte
   - Trekkinghütte
   - Biwak

7. **Standcamping oder Etappentour?**  
   Mehrtageswanderung mit Etappen, alles wird im Rucksack getragen.

8. **Wildcamping / draußen schlafen**  
   Nutzer möchte draußen im Wald mit Zelt schlafen. Rechtliche Rahmenbedingungen müssen später je Region berücksichtigt werden.

#### 4. Verkehrsmittel und Mobilität
9. **Welche Anreiseformen in Version 1?**  
   - Bahn.de
   - Flixtrain
   - Busse  
   Flug später, da die Verknüpfung verschiedener APIs komplexer ist.

10. **Rolle von Flug?**  
    Flug ist Ausnahmefall, kann aber für Ziele wie Teneriffa notwendig sein.

11. **Startpunkt / Default**  
    Standort variabel, Defaultwert: Oldenburg.

12. **Suchraum**  
    Europa.

#### 5. Wetter- und Saisonlogik
13. **Wetter-/Saisonidee**  
    Die Region soll zur Jahreszeit sinnvoll für Wanderungen geeignet sein.  
    Beispiele:
    - nicht im Winter in die Alpen
    - nicht in teurer Ferien-/Hochsaison auf Inseln fliegen  
    Gewünscht ist eher Offseason für günstige Flüge, solange das Wetter noch gut fürs Wandern geeignet ist.

14. **Wie mit Grenzfällen umgehen?**  
    Grenzfälle sollen nicht hart ausgeschlossen werden, sondern dem Nutzer beschrieben und diskutiert werden.

15. **Soll das System gute Reisezeiten aktiv vorschlagen?**  
    Ja, das System soll selbstständig recherchieren, gute Reisezeiten identifizieren und vorschlagen.

#### 6. Outdoor-/Aktivitätsprofil
16. **Aktivitäten**  
    - Wandern
    - Trekking

17. **Terrain-Präferenzen**  
    - Mittelgebirge
    - alpin
    - Wald

18. **Fitness / Belastungslimits**  
    Keine Einschränkung nötig; alles darf berücksichtigt werden, Nutzer ist fit.

#### 7. Equipment und Komfort
19. **Verfügbares Equipment – vorläufige Annahme**  
    Es soll zunächst davon ausgegangen werden, dass alles vorhanden ist, was benötigt wird, insbesondere:
    - Rucksack
    - Zelt
    - Hängematte
    - verschiedene Schlafsäcke
    - Wanderkleidung
    - Regenkleidung
    - Isolationskleidung

20. **Spätere Verfeinerung geplant**  
    Eine spätere Funktion für saisonales Gear bzw. ein **Gear-List-Maker** soll berücksichtigt werden.

21. **Umgang mit Spezialausrüstung**  
    Falls Spezialausrüstung benötigt wird, soll das System diese zunächst transparent auflisten.  
    Der Nutzer kann dann in der App schrittweise angeben:
    - habe ich
    - habe ich nicht  
    So soll das System im Verlauf lernen.

22. **Komfort / Versorgung unterwegs**  
    - Einkaufsmöglichkeiten sind nicht zwingend nötig
    - eine Woche Essen tragen ist möglich
    - Zugang zu Wasser ist wichtig
    - Wasserfilter ist vorhanden und wurde bereits in den Alpen und in Norwegen genutzt
    - Dusche und Toilette sind unwichtig

23. **Gewünschte Varianten bei Tourenstil**  
    Reisevorschläge sollen Unterschiede transparent machen, z. B.:
    - abgelegene Tour mit viel Ruhe
    - Hüttentour / Tour mit täglicher Einkehrmöglichkeit  
    Solche Details sollen bei den Vorschlägen aktiv aufgelistet werden.

#### 8. Budget und Buchbarkeit
24. **Budget**  
    Kein festes Budgetlimit; Preise sollen aber immer genannt werden.

25. **Buchung / Verlässlichkeit**  
    Ein Hauptziel des Projekts sind **Buchungsvorschläge**.  
    Diese müssen beim Vergleich der Optionen berücksichtigt werden.  
    Das System soll zuverlässig funktionieren.

26. **Validierung echter Buchbarkeit**  
    Gewünscht ist eventuell eine iterative Funktion, die überprüft, wie gut Vorschläge tatsächlich echte buchbare Routen abbilden.

#### 9. Erste Architekturhinweise aus den Antworten
27. **Datenbeschaffung**  
    Keine unzuverlässige reine AI-Webscraping-Logik; stattdessen Coding Agents mit echten Reiseanbieter-APIs.

28. **Vergleichslogik**  
    System soll mehrere Alternativen begründet vergleichen, nicht nur ein einzelnes Ziel liefern.

29. **Personalisierung**  
    Präferenzen sollen über mehrere Planungen hinweg gespeichert werden, später feinjustierbar.

#### 10. Offene Projektidee, explizit gemerkt
30. **Zusatzfunktion für später**  
    Ein saisonaler Gear-Manager / Gear-List-Maker soll als spätere Erweiterung mitgedacht werden.

### Runde 2 – Nutzerantworten

#### 11. Ergebnisstruktur und Vergleichslogik
31. **Regionenvergleich im gleichen Zeitraum**  
    Wenn mehrere Regionen für denselben Zeitraum sinnvoll sind, sollen sie gemeinsam in Planung und Vergleich berücksichtigt werden.

32. **Bevorzugte Ergebniseinheit**  
    Bevorzugt wird ein **kompletter Reisevorschlag** inklusive:
    - Anreise
    - Tourfenster
    - Alternativen
    - Vor- und Nachteilen

33. **Anzahl der Vorschläge**  
    In der Planungsphase zunächst ca. **10 Vorschläge mit Ranking**, die dann schrittweise verfeinert werden.

34. **Begründungsformat**  
    Sowohl **Score je Kriterium** als auch **Textbegründung**.

#### 12. Bewertungskriterien
35. **Wichtige Kriterien im Vergleich**  
    - Saison-Eignung: wichtig
    - Buchbarkeit / reale Funktionalität der Anreise: sehr wichtig
    - Preis: nicht limitierend, aber immer nennen
    - Legalität von Biwak/Wildcamping: erwähnen, aber nicht als Ausschluss
    - Robustheit / Zuverlässigkeit der Verbindung: sehr wichtig

36. **Legalität von Biwak / Wildcamping**  
    Kein hartes Kriterium; Hinweise reichen.

37. **Umgang mit rechtlichen Grauzonen**  
    Grauzonen dürfen genannt werden, aber mit Warnhinweisen sowie idealerweise mit belegten Community-Erfahrungen und Berichten.

#### 13. Routen- und Tourenlogik
38. **Tourquellen / Routingtiefe für erste Version**  
    Für den Start reicht eine einfachere Recherchelogik auf Basis von Region + Zugang + Geländecharakter.  
    Komoot ist als Recherchequelle für bekannte Tourtitel und Tourideen positiv bewertet.

39. **Bestehende Wege vs. zusammengesetzte Touren**  
    Beides soll möglich sein:
    - bestehende bekannte Touren
    - zusammengesetzte mehrtägige Strecken / Etappen

40. **Quellenpräferenz**  
    - Komoot: gut
    - AllTrails: gut
    - OpenStreetMap: okay

#### 14. Transportlogik und Robustheit
41. **Verbindungsfindung**  
    Das System soll aktiv verschiedene Reisekorridore ausprobieren, inklusive geschickter Kombinationen und Variantenfindung.

42. **Agentischer Ansatz für Suche**  
    Gewünscht sind Agent-Teams mit Voting, Kommunikation und Vergleich verschiedener Lösungsansätze zur Suche nach bestmöglichen Ergebnissen.

43. **Umstiege / Nachtverbindungen**  
    - Nachtverbindungen sind sogar bevorzugt
    - Anzahl Umstiege ist grundsätzlich egal
    - sehr knappe Umstiege sollen aber erwähnt werden

44. **Wichtigster Negativfaktor bei Anreise**  
    Am problematischsten sind **unsichere / nicht robuste Verbindungen**.  
    Preis ist zweitrangig, solange er transparent genannt wird.

45. **Alternativen bei schlechter Buchbarkeit**  
    Wenn eine Option schlecht buchbar ist, soll das System automatisch ähnliche, aber besser erreichbare/buchbare Alternativen vorschlagen.

#### 15. Personalisierung und Erinnerung
46. **Historie / Wiederverwendung alter Suchläufe**  
    Vergangene Suchläufe sollen gespeichert werden.  
    Beispielhafte gewünschte Funktion:
    - „Zeig mir wieder sowas wie Norwegen letztes Jahr, aber wärmer und billiger.“

47. **Erklärbarkeit / Logging**  
    Ein Debug-/Logging-Modus ist erwünscht, auch zur Evaluation innerhalb der Agent-Teams.

#### 16. Produktstrategie
48. **Prototyp vs. langfristige Architektur**  
    Zuerst ein funktionierender Prototyp, aber so aufgebaut, dass er langfristig ausbaubar bleibt.

49. **MVP-Pflichtfunktionen**  
    - Vergleich verschiedener Touren
    - Anreisevergleich mit verschiedenen Anbietern bzw. Reisekorridoren
    - System soll Nutzerpräferenzen lernen
    - System soll sich mit der Zeit verbessern

50. **Technische Richtung**  
    - Python-Backend bevorzugt
    - lokale oder Web-App
    - Python ist sinnvoll wegen Open-Source-Ökosystem und vorhandener APIs
    - persönliches Lernprojekt im Bereich KI + Software

51. **Nächster Schritt gewünscht**  
    Es soll nun zusätzlich eine strukturierte Produktanforderung / PRD in derselben Markdown-Datei aufgebaut werden.

---

## Vorläufige Produktanforderung / PRD (Arbeitsstand)

### 1. Arbeitstitel
**KI-gestützter Reiseplaner für mehrtägige Biwak- und Trekkingreisen in Europa**

### 2. Produktvision
Ein System, das auf Basis echter Transport- und Wetterdaten sowie nutzerbezogener Präferenzen mehrere realistische, buchungsnahe Reisevorschläge für Trekking- und Biwaktouren generiert, vergleicht, iterativ verfeinert und transparent begründet.

### 3. Kernproblem
Aktuell ist die Reiseplanung für solche Touren stark manuell:
- viele Webseiten müssen einzeln durchsucht werden
- Transportoptionen sind schwer vergleichbar
- Saison- und Wettertauglichkeit werden nicht systematisch berücksichtigt
- Alternativen müssen händisch zusammengestellt werden
- reale Buchbarkeit und Robustheit von Reisekorridoren werden oft zu spät sichtbar

### 4. Ziel des Systems
Das System soll:
- automatisch geeignete Regionen und Reisefenster identifizieren
- daraus konkrete Reisevorschläge mit Anreise und Tourkontext erzeugen
- mehrere Alternativen gleichzeitig vergleichen
- die tatsächliche Funktionalität und Buchbarkeit der Anreise stärker absichern
- Nutzerpräferenzen über Zeit lernen
- Grenzfälle transparent darstellen statt sie pauschal auszufiltern

### 5. Primärer Use Case
Der Nutzer möchte für einen flexiblen Zeitraum in Europa eine mehrtägige Trekking-/Biwaktour finden, die:
- zur Saison passt
- mit Bahn/Bus gut erreichbar ist
- robust planbar ist
- verschiedene alternative Zielregionen berücksichtigt
- Vor- und Nachteile transparent darstellt

### 6. Nutzerprofil (aktuell)
- Einzelnutzer
- erfahren und fit
- trägt vollständige Ausrüstung selbst
- offen für abgelegene Touren
- Komfort eher zweitrangig
- Wasserzugang relevant
- Preis nicht limitierend, aber transparent erwünscht
- rechtliche Grauzonen dürfen erwähnt werden

### 7. Ergebnisobjekt: „Reisevorschlag“
Ein Reisevorschlag besteht mindestens aus:
- Zielregion
- möglichem Tourfenster / Reisezeitraum
- empfohlener Reisedauer
- Anreisevarianten
- Preisangaben
- Robustheitseinschätzung der Anreise
- Saison-/Wettereinschätzung
- Tourstil / Geländecharakter
- Versorgungs- und Wasserhinweisen
- Hinweisen zu Legalität / Grauzonen
- Alternativen mit Vor- und Nachteilen

### 8. Ranking- und Vergleichslogik
Jeder Vorschlag soll:
- einen mehrkriteriellen Score erhalten
- textlich begründet werden
- mit anderen Vorschlägen vergleichbar sein
- in frühen Phasen ca. 10 Optionen liefern
- später iterativ verfeinert werden

### 9. Wichtige Bewertungsdimensionen
#### Hoch priorisiert
- reale Anreise- und Buchungsfunktionalität
- Robustheit der Verbindung
- Saison-Eignung
- Qualität des Reisefensters
- Vergleichbarkeit alternativer Regionen

#### Mittel priorisiert
- bekannte Touren / Community-Signale
- Abgeschiedenheit vs. Infrastruktur
- Wasserzugang
- Qualität der Alternativrouten

#### Niedrig priorisiert, aber anzuzeigen
- Preis
- Komfort
- Einkaufsmöglichkeiten
- Dusch-/Toilettensituation

### 10. Nicht-Ziele für die erste Version
- perfekte rechtliche Bewertung von Wildcamping in allen Ländern
- GPX-Analyse im Detail
- vollständige Fluglogik in V1
- vollautomatische Komplettbuchung ohne manuelle Kontrolle
- starre harte Ausschlusslogik bei Grenzfällen

### 11. Grobe Systemidee
#### 11.1 Pipeline
1. Nutzerwunsch / Zeitfenster / Ausgangsort erfassen  
2. Kandidatenregionen generieren  
3. Saison- und Wettertauglichkeit prüfen  
4. Transportkorridore und reale Verbindungen prüfen  
5. erste Tourideen / Regionstypen zuordnen  
6. 10 Vorschläge ranken  
7. Vorschläge iterativ verfeinern  
8. buchungsnahe Prüfung / Validierung durchführen  
9. Ergebnisse speichern und für spätere Präferenzanpassung nutzbar machen  

#### 11.2 Agenten-Idee
Mögliche spezialisierte Agents:
- Saison-/Wetter-Agent
- Transport-Agent
- Routing-/Regionen-Agent
- Buchbarkeits-/Validierungs-Agent
- Ranking-/Konsolidierungs-Agent
- Memory-/Preference-Agent

### 12. Speicherbare Nutzerpräferenzen
- bevorzugte Geländearten
- gewünschter Tourstil
- Ausgangsstandort-Default
- akzeptierte Transportcharakteristika
- bevorzugte Reiseformate
- Lernhistorie aus früheren Vorschlägen
- später: saisonales Gear-Profil / Gear-List-Maker

### 13. Vertrauen und Zuverlässigkeit
Ein zentrales Produktziel ist Zuverlässigkeit.  
Dazu soll das System:
- echte Datenquellen / APIs nutzen
- nicht auf unzuverlässiges Web-Scraping allein setzen
- Vorschläge iterativ gegen reale Buchbarkeit prüfen
- Unsicherheit und Risiko transparent anzeigen
- Logging / Debugging für Evaluation bereitstellen

### 14. Technische Leitplanken
- Python-Backend
- ausbaubarer Prototyp
- lokal oder Web-App
- agentische Orchestrierung möglich
- spätere Anbindung an LLM-gestützte Coding Agents / API-Key-Modelle

### 15. Bekannte zukünftige Erweiterungen
- Fluglogik für Inseln / Sonderziele
- saisonaler Gear-Manager / Gear-List-Maker
- bessere rechtliche Wissensbasis zu Biwak-/Wildcampingregeln
- Speicherung und Wiederverwendung früherer Suchläufe
- Feedback-Learning aus Nutzerentscheidungen

### Runde 3 – Nutzerantworten

#### 17. Eingabelogik und Interaktion
52. **Freier Prompt vs. Eingabemaske**  
    Gewünscht ist eine Mischung:
    - Interviewartige Eingabemaske
    - KI-Unterstützung
    - dynamische Folgefragen abhängig von bisherigen Antworten

53. **Pflichteingaben in V1**  
    Mindestens:
    - Startort
    - ungefährer Reisezeitraum  
    Wichtiger Zusatz: Auch Reisekandidaten mit leicht abweichendem Reisezeitraum sollen berücksichtigt werden, wenn sie deutlich günstiger oder wetterseitig besser sind.

54. **Flexible Zeitangaben**  
    Ja, flexible Angaben wie:
    - verlängertes Wochenende
    - Zeitraumfenster
    - variable Dauer  
    sollen unterstützt werden.

55. **Aktive Gegenvorschläge**  
    Ja, das System soll aktiv bessere Alternativen außerhalb des ursprünglich genannten Fensters vorschlagen.

#### 18. Wetter- und Prognoselogik
56. **Historische Daten vs. Kurzfristprognose**  
    Gewünscht ist eine Kombination aus:
    - historischen Klimadaten / saisonalen Heuristiken
    - Kurzfristprognosen für nahe Termine

57. **Ab wann Kurzfristprognosen relevant sind**  
    Unter 30 Tagen.

#### 19. Modi und Datenquellen
58. **Planungsmodus vs. Buchungsmodus**  
    Ja, diese Unterscheidung ist sinnvoll und gewünscht.

59. **Anzahl Datenquellen in V1**  
    Lieber wenige, aber verlässliche Quellen.

60. **Kostenpflichtige vs. freie APIs**  
    Bevorzugt werden freie Lösungen.  
    Wenn es keine brauchbaren freien APIs gibt, sind selbst gebaute API-Backends / Browser-gestützte Agentenansätze als Fallback denkbar.

61. **Preisvolatilität**  
    Soll geloggt werden.

62. **Confidence-Wert**  
    Nicht nötig; eher Overkill.

63. **Fragile Vorschläge**  
    Vorschläge sollen aktiv verworfen werden, wenn die Anreise zwar theoretisch existiert, aber zu fragil ist.

#### 20. Persistenz / Logging / Produktreife
64. **Memory / Speicherung im Prototyp**  
    Kein Minimalansatz wie nur Notebook-Speicher.  
    Gewünscht ist eine robuste, funktionale Lösung mit:
    - gutem Logging
    - agentischer Nutzbarkeit
    - strukturierter Persistenz
    - z. B. Markdown-Dateien oder ähnlichen Artefakten

65. **Interface-Ausschluss**  
    Kein Notebook-Prototyp.

66. **Architekturwunsch**  
    Weitere Verfeinerung vor finaler Architekturfestlegung; Umsetzung soll aber von Anfang an ernsthaft, robust und verlässlich gedacht werden.

### Runde 6 – Nutzerantworten

#### 28. Lernlogik, Speicherstruktur und Session-Dokumentation
93. **Struktur des Nutzerprofils**  
    Bevorzugt werden wenige stabile Regeln, die auf Nutzeranfrage geändert werden können.

94. **Self-Learning-Konzept**  
    Änderungen der Regeln sollen auch aus Dialogen mit dem System abgeleitet werden können.  
    Das Lernen soll also auf Beobachtungen aus Gesprächen basieren und dann explizit per Nachfrage abgesichert werden.

95. **Art des Lernens**  
    Bevorzugt: explizites Lernen per Nachfrage, ausgelöst durch beobachtete Muster in bisherigen Gesprächen.

96. **Speicherorganisation von Sessions**  
    Jede Planungssession soll sauber nachvollziehbar sein; daher sind getrennte Session-Dokumente sinnvoll.

97. **Logging-Inhalte**  
    Nicht nur Fakten, sondern auch nützliche Interpretationen sollen gespeichert werden.  
    Irrtümer sind akzeptabel, solange sie später änderbar bleiben.

98. **Reisehistorie / Tagebuchfunktion**  
    Vergangene Reisen sollen reichhaltig wie ein Tagebuch dokumentiert werden.  
    Besonders Rückreisen sollen genutzt werden, um im Interview gute Erfahrungsprofile aufzubauen, damit zukünftige Planungen besser werden.

99. **Dauerhafte vs. temporäre Präferenzen**  
    Diese Unterscheidung ist ausdrücklich gewünscht.

100. **Bewusste Abweichung vom Profil**  
    Das System darf Vorschläge machen, die nicht perfekt zum bisherigen Profil passen, wenn sie trotzdem reizvoll sein könnten.

101. **Strenge der Buchungsvalidierung**  
    Der Validator soll streng sein; unsinnige Vorschläge sollen nicht durchgelassen werden.

102. **Regionen-/Ideenkatalog**  
    Ein Beispielkatalog von Regionen soll aufgebaut und mit jeder Planungssession durch frische Recherche erweitert werden.

103. **Automatische Session-Zusammenfassung**  
    Am Ende jeder Session soll automatisch eine Markdown-Zusammenfassung erstellt werden mit:
    - Top 3
    - verworfenen Kandidaten
    - gelernten Dingen
    - offenen Fragen

---

## Vorläufige Verdichtung: Lern- und Speicherprinzipien

### A. Nutzerprofil
Das Nutzerprofil soll aus wenigen stabilen Regeln bestehen, z. B.:
- lange Nachtanreise kann okay sein
- abgelegene Touren sind attraktiv
- touristisch bequeme Touren meist nachrangig

Diese Regeln sollen:
- explizit änderbar sein
- aus Gesprächen heraus vorgeschlagen werden können
- nicht still und heimlich überschrieben werden

### B. Lernmechanismus
Bevorzugtes Prinzip:
1. System beobachtet Muster  
2. System schlägt Regeländerung oder Präferenzhypothese vor  
3. Nutzer bestätigt / korrigiert  
4. Regel wird aktualisiert und protokolliert  

### C. Gedächtnisarten
Es sollen mindestens drei Arten von Gedächtnis getrennt werden:

#### 1. Dauerhafte Präferenzen
Relativ stabile Regeln des Nutzers.

#### 2. Session-Kontext
Kurzfristige Wünsche und Abweichungen für die aktuelle Planung.

#### 3. Erfahrungs-/Reisetagebuch
Vergangene Touren mit qualitativer Reflexion, um künftige Planungen zu verbessern.

### D. Dokumentationsprinzip
Jede Session soll nachvollziehbar dokumentiert werden.  
Markdown eignet sich besonders für:
- lesbare Session-Zusammenfassungen
- Tagebuch-/Reflexionslogik
- offene Fragen und Learnings

Parallel sollte eine strukturierte Form für Agenten bestehen, z. B. JSON oder Datenbanktabellen.

### E. Validierungsprinzip
Die Buchungsvalidierung soll streng sein:
- theoretisch mögliche, aber praktisch schwache Verbindungen sollen herausfallen
- „unsicher“ ist erlaubt
- „nein“ soll verworfen werden

### F. Wissensaufbau
Ein wachsender Regionen- und Ideen-Katalog soll mit jeder Planungsrunde erweitert werden.  
Er kann langfristig als interner Wissensspeicher für gute Saison-Ziel-Kombinationen dienen.

