# Allokatr: vom Ergebnis zum Einstieg

Einzelperson mit mehreren Depots. Keine Nutzungsstatistik: alle Häufigkeiten sind Annahmen. Priorität nach Beitrag zur Anlageentscheidung, Wiederholung und Schaden eines Fehlers. P0 = Ausgangsdaten oder unwiderrufliche Entscheidung, P1 = laufende Steuerung, P2 = gelegentliche Vorbereitung. „Wechsel“ zählt Seitenwechsel ab genanntem Einstieg, keine Dialoge. Klickzahlen sind Wegvergleiche ohne Texteingabe, keine Zeitmessungen.

## Kleinste vollständige Abläufe

|Priorität / Takt / Risiko|Ergebnis und notwendige Grundlage|App übernimmt → Nutzer entscheidet → Nachweis|
|---|---|---|
|P0 monatlich / falscher Bestand|Brokerbestand aktualisiert; Datei und Vollständigkeit müssen bekannt sein|Format erkennen, Auswirkungen und Auftrag anzeigen → Datei liefern, Abgleichmodus prüfen und bestätigen → Importbeleg mit Kurswarnungen und zugehörigem Entwurf|
|P0 bei Änderungen / falsche Bewertung|Position stimmt; Stückzahl, Zuordnung und Kurs oder manueller Wert|Ausgewähltes Depot und verfügbare Stammdaten einsetzen → fehlende Werte ergänzen → gespeicherte Zeile und Summe prüfen|
|P0 monatlich / Entscheidung eingefroren|Nachvollziehbarer Monatsabschluss aus datiertem Bestand, Regeln und Kapital|Entwurf, Blockaden, offene Entscheidungen und Restgeld ermitteln → Lücken klären, Kapital und Vorschläge beurteilen → abschließen, schreibgeschützten Stand exportieren|
|P0 selten / Datenverlust|Richtiges Konto wiederhergestellt; aktuelle Sicherung und passendes Archiv|Konto, Umfang und Sicherungszugang zeigen → Archiv auswählen und Ersetzen bestätigen → aktualisierten Bestand prüfen|
|P1 häufig / falscher Handlungsbedarf|Handlungsbedarf erkennen; Bestand, Cash, Kurslücken, Ziele, Entwurf|Status bündeln → nur bei Bedarf direkt zur betroffenen Aufgabe → korrigierter Stand bzw. fortgesetzter Entwurf|
|P1 vor Anlage / Verkäufe|Finanzierbarer Vorschlag; Verteilung, Kapitalmodus, Betrag|Gespeicherte Ziele verwenden, Käufe, Verkäufe und Rest berechnen → nur Änderungen und Verkaufsbereitschaft angeben → Vorschlag prüfen, keine Order|
|P1 regelmäßig / Scheingenauigkeit|Abweichung oder Klumpen verstanden; Auswahl, Bewertungsbasis und Grenzwerte|Tabelle und Grafik koppeln, unbekannte Werte ausweisen → Bereich und Cash-Basis wählen → betroffene Daten korrigieren oder Ziel ändern|
|P2 gelegentlich / Zielüberschreibung|Vergleichbares Szenario ohne Bestandsänderung; Basis und Annahmen|Bestand überlagern oder kopieren, Auswirkungen und Übertragbarkeit prüfen → Annahmen ändern, benennen, ggf. Übernahme bestätigen → gespeichertes Szenario oder Plan|
|P2 selten / falsches Konto|Richtiger Arbeitsbereich; gültige Sitzung|Einzelkonto öffnen, sonst Auswahl oder Erstellung → nur bei mehreren Konten wählen → Übersicht im gewählten Konto|

## Seiten und Bedienwege

|Ort|Vorher → Zielweg und Begründung|
|---|---|
|`/`|Leere Kennzahlen, „Enrich“ erraten, Import suchen → Import oder manuelle Erfassung direkt öffnen (2 → 1 Klick, weiterhin ein Wechsel). Bei bestehenden Daten Kurslücken und Entwurf am Status, Abweichungen mit Plan und Konzentrationen verknüpft.|
|`/enrich` Holdings|Depotverwaltung vor der Tabelle, Depot erneut wählen → Pflege und Import zuerst, Depot vorbelegt (eine wiederholte Entscheidung entfällt). Verwaltung aufklappen. Cash, Kurse, Export und Suche bleiben zusammen; Massenaktionen nur bei Auswahl. Ersetzen kann auch fehlende Positionen löschen, Ergänzen kann verkaufte stehen lassen.|
|`/performance`|Zuordnung in Tabelle suchen und für Korrektur neu navigieren → Zeile steuert weiterhin Chart, direkte Pflege und Planung mit gleicher Depot-ID. Eigener Zweck: Entwicklung und Verteilung untersuchen.|
|`/concentrations`|Fehlende Bewertungen lesen, gesamte Tabelle durchsuchen → direkt zur Liste ohne Wert (ein Wechsel, keine Zeilensuche). Filter, Cash-Basis und Lücken sichtbar, Berechnung und Rohziele auf Wunsch. Eigener Zweck: Konzentration über mehrere Depots.|
|`/plan`|Budget, Regeln, Ziele, Zusammenfassung vor dem Ergebnis durchscrollen → Modus und Berechnung zuerst. Bei fehlenden Zielen direkt zur Eingabe, Budget und Grenzen bei Bedarf. Detailansicht und Exporte bleiben; keine zweite Zielpflege.|
|`/review`|Verlauf vor Arbeitsstand, offene Aktion erst beim Abschluss finden, nach Abschluss kein neuer Einstieg → Entwurf bevorzugen, Blockade oder erste offene Entscheidung direkt anspringen. Historie und Vergleich auf Wunsch. Abschluss bleibt explizit, neue Momentaufnahme nach Korrektur statt Überschreiben des alten Stands.|
|`/simulator`|Modusunterschied aus Bedienelementen erschließen → Wirkung beim Modus zeigen. Overlay und Sandbox bleiben getrennt von echten Zielen; Kopie, Speichern, Umbenennen, Löschen und geprüfte Übernahme erhalten.|
|`/account`|Für Backup Importdialog verlassen und neu öffnen → Sicherung im Dialog, bei Fehler Datei behalten. Kontowechsel, Name und getrennt bestätigte Lösch-/Resetfunktionen bleiben abseits des Tagesgeschäfts.|
|`/theme`, Altadressen|Komponentenmuster bleiben auf den Entwicklungsmodus beschränkt (Produktionsbuild: 404). `/builder` und `/rebalancer` führen zum Plan, `/auth/select` zum Einstieg. Keine parallelen Abläufe.|

## Neutrale Wireframes

`[ ]` Aktion, `▸` auf Wunsch, `→` Ergebnis. Auf schmalen Geräten Gruppen umbrechen.

```text
Overview | Holdings | Performance · Concentrations | Plan · Review | Simulator    [Konto]
Status   Bestand + Cash   Depots   Positionen / fehlende Kurse
leer: [Import CSV] [Add position]   sonst: [Bewertungen prüfen] [Entwurf fortsetzen]
Zielabweichung [Plan]               Grenzverletzung [Concentrations]

Holdings [Depot]   Cash [ändern]   [Import CSV] [Add position]
  Datei + Modus → Löschfolge → [bestätigen] [abbrechen] → Fortschritt → Review
  Depot vorbelegt + Kennung → fehlende Angaben → [speichern] → Zeile
Suche / Bewertungslücken  [Kurse]   ▸ Depots verwalten
Auswahl → Sammelaktionen   | editierbare Positionen

Performance [Depot] [Cash] → Tabelle ↔ Verlauf → [Holdings] [Plan]
Concentrations [Depots] [Cash] → Bewertungsbasis [Lücken prüfen]
▸ Methodik  ▸ Soll/Ist    Verteilungen / Heatmap

Plan [Depot] [Ziele bearbeiten] [Review]
Kapitalmodus [Betrag] → Vorschläge / Restgeld | Detailansicht
▸ Budget und Regeln    Ziele → Zusammenfassung / Export [zum Ergebnis]

Review [Stand] ▸ Verlauf  [neuer Entwurf]
Importbeleg / Blockaden → [erste offene Entscheidung] oder [Abschluss]
▸ Vergleich   Verletzungen   Kapital   Vorschläge → Restgeld → [festschreiben] [CSV]

Simulator [Overlay | Sandbox] → Wirkung → [Kopie] [Speichern]
Annahmen → Positionen / Fortschritt / Grafiken → [Übernahme prüfen] → Plan

Konto [Einstellungen | Gefahrenbereich]  [Export] [Import]
Import → Umfang [Sicherung] Datei [abbrechen | ersetzen] → Ergebnis oder Korrektur
```

## Abnahme am 12.12.2026

Lokaler Produktionsbuild mit Chrome, Flask und temporärer SQLite-Datenbank. Vorher sieben Gruppen in `tests/browser_account.py`; nachher dieselben Aufgaben und zwei zusätzliche Gruppen. Die Messbasis sind beobachtbare Bedienwege, keine Befragung.

|Aufgabe|Vergleich und beobachtetes Ergebnis|
|---|---|
|Einstieg und Pflege|Vom Status aus entfällt die Suche nach der Verwaltungsseite. Import abgebrochen → Bestand leer. Manuell erfasste Position mit zwei Anteilen → 80 € in Performance. Fehlgeschlagene Cash-Änderung → 123,45 € wieder sichtbar und gespeichert.|
|Import und Lücken|Beim Bestätigen steht jetzt die Wirkung statt „Upload“. Tastaturauswahl, Schließen und Wiederöffnen während der Verarbeitung → Beleg trotz simuliertem Kursausfall. Vom Beleg bzw. der Risikoanalyse zur gefilterten Tabelle: nur die unbewertete Position, nach Aufheben wieder beide.|
|Plan|Keine vorgeschaltete Budgetentscheidung. 200 € ohne Ziele → 200 € frei. Aus Plan direkt zur Depoterstellung, anschließend Depot in der Erfassung vorgewählt. Abbruch, Ziel 75 %, Speicherfehler, erneuter Versuch → 75 % nach Neuladen. Gleichverteilung ist ein Vorschlag.|
|Review|Übersicht öffnet denselben Importentwurf. Neuer Entwurf nach fehlgeschlagenem Versuch ohne erneuten Upload. Beitrag 50 € rückgängig gemacht, erneut gespeichert und nach Neuladen geprüft. Blockade explizit überstimmt → Abschluss schreibgeschützt, CSV-Download, ältere Version erreichbar.|
|Szenario / Archiv|Overlay mit zwei Beträgen bleibt nach Neuladen erhalten. 40 % nicht gehalten → Übernahme gesperrt, Plan identisch. Ungültiges Kontoarchiv → Fehlermeldung im Dialog; gültige Sicherung stellt Cash und Position wieder her.|

`tests/browser_concentrations.py`: elf synthetische Varianten inkl. ausstehendem Cash, fehlenden bzw. nullwertigen Positionen und gescheiterter Aktualisierung. Zusätzlich alle acht Produktseiten bei 390 und 1280 Pixeln auf Seitenüberlauf geprüft, drei Weiterleitungen und Produktions-404 für `/theme` aufgerufen. Tabellen können intern scrollen.

### Durchgängiger Vergleich: vom Ziel zum Monatsabschluss

`tests/browser_decisions.py` lief mit zwei getrennten Next-Produktionsbuilds (Git `8d17197` und lokaler Arbeitsstand) und je einer frischen Datenbank. Das Testdepot `core` enthielt acht Alpha und zwei Beta zu je 100 € mit aktuellen EUR-Kursen. Für den Zweipositionenfall wurden die Grenzen pro Aktie, Branche und Land bewusst auf 100 % gesetzt. Kapitalmodus: vorhandenes Kapital. Die App hat keine Order ausgeführt.

|Schritt|Vorher|Nachher und Nachweis|
|---|---|---|
|Ziel eingeben und sofort zum Simulator wechseln|75 % eingetragen, beim Wechsel blieb die gespeicherte Liste leer (`[]`). Nur mit Wartezeit ging es zuverlässig weiter.|Dieselbe Eingabe, derselbe Klick → `[75]` auf dem Server. Die App wartet auf die Bestätigung. Kein Nachsehen oder erneutes Eingeben.|
|Depot kopieren und 50/50 simulieren|Leeres „-“ vorausgewählt, Menü öffnen und `core` wählen; Feld zeigte nur die ID.|Bewertetes `core` mit Namen vorausgewählt. Zwei Auswahlklicks weniger. Je 500 € eingegeben, Vorschau zweimal 50 %. Abbruch ließ die Ziele identisch, Bestätigung speicherte beide Gewichte.|
|Folgen beurteilen|Plan über Navigation suchen, für Einzelwerte Depot erneut auswählen.|„Check proposed trades“ öffnet den Plan mit `core`. Summen direkt sichtbar, „Detailed Overview“ zeigt Alpha und Beta ohne neue Auswahl. Beide Builds errechneten 300 € Verkauf und 300 € Kauf.|
|Monatsentscheidung dokumentieren|Review über Navigation öffnen, Vorschläge in der Seite suchen.|Direkt aus dem Plan zur Monatsprüfung. Entwurf erzeugen, „Next undecided action (2 left)“ führt zum ersten offenen Vorschlag. Drei Alpha verkaufen, drei Beta kaufen. Beide Entscheidungen einzeln angenommen, 0 € Rest, keine Warnung und keine Ausnahme.|
|Abschluss belegen|Abschluss und Export bereits möglich.|Beide Builds: Abschluss nach Neuladen schreibgeschützt, zwei angenommene Entscheidungen im CSV. Archiv enthält die richtigen Seiten und Beträge. Die realen Stückzahlen im Testkonto bleiben 8 und 2.|

Die drei Seitenwechsel Plan → Simulator → Plan → Monatsprüfung bleiben: ausprobieren, die tatsächlichen Folgen prüfen und verbindlich dokumentieren sind verschiedene Entscheidungen. Die zusätzliche Bestätigung vor dem Überschreiben der Zielgewichte bleibt bewusst erhalten.

**Belastungsfälle im neuen Stand:** Eine angehaltene Speicherung von 81 % und eine weitere Eingabe von 86 % führten erst nach Bestätigung von 86 % zum Simulator. Bei HTTP 503 für 90 % blieb Plan mit Wiederholung sichtbar, serverseitig zunächst 86 %, anschließend 90 %. Gleichzeitiger Wechsel auf 95 % Ziel, „New Capital Only“ und 154,75 € → vor dem Öffnen von Holdings waren alle drei Werte gespeichert; bei Rückkehr wurde der Betrag angezeigt.

Reproduktion im Projekt nach dem Frontend-Build: `PLAYWRIGHT_CHANNEL=chrome venv/bin/python -m tests.browser_decisions`. Der Test startet eigene Dienste auf 8065 und 3301. Für den historischen Vergleich `run` mit dem separaten Frontend-Verzeichnis und `scenario=partial(check, baseline=True)` aufrufen.

Grenzen: keine echten Brokerdateien, Livekurse oder produktiven Konten. Nicht alle Löschfunktionen ausgeführt. Die Navigationstests betreffen App-Links, nicht erzwungenes Beenden des Browsers oder einen Netzausfall während Browser-Zurück. Bei mehreren ausgewählten Depots öffnet die Lückenprüfung ausdrücklich die kontoweite Liste. Die CSV-Vorauswahl bleibt „Ersetzen“; bei Teilbeständen bewusst „Add or update“ wählen.
