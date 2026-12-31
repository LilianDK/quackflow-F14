# Release Notes

<!-- Hier pflegen. Aufbau: "## Abschnitt", "### Unterabschnitt" (z. B. eine Version), Stichpunkte mit "- ",
     sonst normaler Absatz. Neue Versionen oben unter "## Versionen" eintragen.
     Der Text erscheint in der App beim Klick auf das Info-Symbol neben der Versionsnummer.
     Die englische Fassung steht in RELEASE_NOTES.en.md und bekommt dieselben Versionen. -->

## Zusammenfassung

quackflow-F14 liest Werte aus PDF-Dokumenten aus. Anwender:innen legen fest, welche Werte gesucht werden (Variablen), speichern diese Einstellungen als Profil je Kunde, laden PDFs oder ZIP-Archive hoch und erhalten eine Ergebnistabelle, die gefundenen Stellen orange markiert im PDF und einen Excel-Export. Die Extraktion läuft über ein KI-Modell auf der internen Infrastruktur oder ohne KI über Suchmuster (reguläre Ausdrücke). Tabellen mit mehreren Positionen werden Zeile für Zeile ausgelesen. Die Anwendung besteht aus einer Web-App und einem Microservice für PDFs und wird als Docker-Images per Helm und Argo CD in Kubernetes betrieben. Eine Anbindung an eine Public Cloud besteht nicht.

## Funktionen als User Stories

### Dokumente hochladen
- Als Anwender:in möchte ich mehrere PDFs gleichzeitig per Ziehen und Ablegen oder per Klick hochladen, damit ich viele Dokumente in einem Durchgang auswerten kann.
- Als Anwender:in möchte ich ZIP-Archive hochladen, aus denen die enthaltenen PDFs automatisch entpackt werden (auch aus Unterordnern und ZIPs im ZIP), damit ich gesammelte Ablagen nicht vorher entpacken muss.
- Als Anwender:in möchte ich erfahren, welche Dateien im Archiv übersprungen wurden und warum (kein PDF, zu groß, passwortgeschützt), damit mir nichts unbemerkt fehlt.
- Als Anwender:in möchte ich, dass die Dokumente nacheinander verarbeitet werden und ich den Fortschritt je Dokument sehe, damit die KI nicht überlastet wird und ich weiß, was noch läuft.
- Als Anwender:in möchte ich einen Hinweis erhalten, wenn ein PDF keinen Text enthält (z. B. eingescannt), damit ich weiß, warum nichts gefunden wurde.

### Variablen festlegen
- Als Anwender:in möchte ich Variablen mit Name und Typ (Text, Alphanumerisch, Zahl, Datum, Ja/Nein) anlegen, ändern und löschen, damit ich genau die Werte bekomme, die ich brauche.
- Als Anwender:in möchte ich je Variable einen Hinweis für die KI hinterlegen (z. B. „netto, nicht brutto“), damit die KI den richtigen Wert wählt.
- Als Anwender:in möchte ich eine Variable als „je Position“ kennzeichnen, damit aus Tabellen jede Zeile (z. B. Leistungskategorie, Menge, Einzelpreis) als eigene Ergebniszeile ausgelesen wird, während Werte wie die Abrufnummer in jeder Zeile stehen.
- Als Anwender:in möchte ich eine Variable als „mehrfach“ kennzeichnen, damit mehrere Werte eines Dokuments (z. B. Projekt-IDs) allen Positionen zugeordnet werden und ich nach jeder Kombination filtern kann.
- Als Anwender:in möchte ich optional ein Suchmuster (regulärer Ausdruck) je Variable angeben, damit Werte auch ohne KI zuverlässig gefunden werden.
- Als Anwender:in möchte ich, dass Typen automatisch vereinheitlicht werden (Datum als TT.MM.JJJJ, Zahlen mit Dezimalkomma oder -punkt, Kennungen ohne Leerzeichen in Großbuchstaben), damit die Ergebnisse vergleichbar sind.
- Als Anwender:in möchte ich, dass nach dem Ändern der Variablen alle bereits hochgeladenen Dokumente neu ausgewertet werden, damit Tabelle und Variablen immer zusammenpassen.
- Als Anwender:in möchte ich, dass Variablen und System-Prompt dauerhaft für meinen Browser gespeichert werden, damit ich niemandem die Einstellungen ändere, der gleichzeitig andere Dokumente auswertet.

### Extraction Profile
- Als Anwender:in möchte ich Variablen und System-Prompt als Profil mit Kunde, Name, Beschreibung, Ersteller, Datum und erprobtem LLM speichern, damit ich sie für dieselbe Art von PDF wiederverwenden kann.
- Als Anwender:in möchte ich gespeicherte Profile aller Kolleg:innen nach Kunde, Name oder Variable durchsuchen und laden, damit ich zu meinen PDFs schnell die passenden Einstellungen finde.
- Als Anwender:in möchte ich per „+ Neues Profil“ mit leeren Variablen und dem Standard-Prompt beginnen und vorher gewarnt werden, wenn ungespeicherte Einstellungen verloren gingen, damit ich ein Profil sauber von Grund auf anlegen kann.
- Als Fachverantwortliche:r möchte ich, dass jede Änderung an einem Profil eine neue Version ergibt und ältere Versionen ladbar bleiben, damit nachvollziehbar ist, was sich je Kunde und Profil geändert hat.
- Als Anwender:in möchte ich einen Hinweis erhalten, wenn ein Profil mit einem anderen LLM erprobt wurde als dem, das gerade läuft, damit ich die Ergebnisse besonders prüfe.
- Als Fachverantwortliche:r möchte ich nicht mehr benötigte Profile archivieren und wiederherstellen, damit die Liste übersichtlich bleibt und nichts verloren geht.

### KI steuern
- Als Fachverantwortliche:r möchte ich den System-Prompt bearbeiten und auf den Standard zurücksetzen, damit ich der KI Besonderheiten einer Dokumentart erklären kann.
- Als Fachverantwortliche:r möchte ich, dass die App das Antwortformat passend zu den Variablen immer selbst vorgibt und erzwingt, damit ein eigener Prompt die Ergebnistabelle nicht durcheinanderbringt.
- Als Anwender:in möchte ich zwischen „Automatisch“, „KI“ und „Keine KI“ wählen, damit ich je nach Lage KI, Suchmuster oder beides nutze; die Wahl soll sich der Browser merken.
- Als Anwender:in möchte ich im Modus „Automatisch“, dass Werte, die die KI nicht findet, per Suchmuster ergänzt werden und bei einem KI-Ausfall ganz auf Suchmuster umgeschaltet wird, damit ich trotzdem ein Ergebnis erhalte.
- Als Anwender:in möchte ich verständliche Hinweise, wenn die KI nichts findet, ein falsches Format liefert oder der Text für das Modell gekürzt wurde, damit ich die Ursache erkenne.
- Als Betrieb möchte ich jedes OpenAI-kompatible Modell im internen Netz (z. B. Ollama oder vLLM) über Umgebungsvariablen bzw. Helm-Werte anbinden, damit keine Daten das Haus verlassen.
- Als Anwender:in möchte ich oben eine Statusmeldung sehen, ob PDF-Dienst und KI erreichbar sind und das Modell vorhanden ist, damit ich Störungen sofort erkenne.

### Ergebnisse prüfen und exportieren
- Als Anwender:in möchte ich eine Ergebnistabelle mit meinen Variablen als Spalten und einer Zeile je Dokument, je Position bzw. je Kombination sehen, damit ich alle Werte auf einen Blick habe.
- Als Anwender:in möchte ich je Dokument Seitenzahl, Anzahl Positionen, Status, verwendete Methode und Hinweise sehen, damit ich die Qualität einschätzen kann.
- Als Anwender:in möchte ich ein Dokument in der Tabelle anklicken und rechts das PDF sehen, in dem die gefundenen Werte orange markiert sind (auch über mehrere Zeilen umbrochene Tabellenzellen), damit ich jeden Wert schnell an der Quelle prüfen kann.
- Als Anwender:in möchte ich in der Tabelle erkennen, welche Werte im PDF markiert wurden, damit ich weiß, wo ich genauer hinsehen muss.
- Als Anwender:in möchte ich alle Ergebnisse als Excel-Datei exportieren, mit echten Datumswerten, Kennungen als Text, einer Zeile je Position und einem zweiten Blatt mit den Variablendefinitionen, damit ich weiterarbeiten und nachvollziehen kann, wie ausgelesen wurde.
- Als Anwender:in möchte ich die Ergebnisliste leeren, damit ich mit einem neuen Stapel beginnen kann.

### Oberfläche
- Als Anwender:in möchte ich eine aufgeräumte Oberfläche mit aufklappbaren Bereichen (Variablen, System-Prompt, PDF hochladen), Ergebnistabelle links und PDF-Ansicht rechts, damit ich ohne Umwege arbeiten kann.
- Als Anwender:in möchte ich, dass eine Entenfamilie mit der Flagge „extraktion ongoing“ über den Bildschirm läuft, solange die KI ein Dokument liest, damit ich auf einen Blick sehe, dass die Extraktion noch läuft, und nebenbei weiterarbeiten kann.
- Als Anwender:in möchte ich zwischen hellem und dunklem Farbschema wechseln, das sich der Browser merkt, damit die Anzeige zu meiner Umgebung passt.
- Als Anwender:in möchte ich oben eine Einleitung zu Zweck, Grenzen und Sicherheitseinstufung lesen, damit ich weiß, wofür ich die Anwendung nutzen darf.
- Als Anwender:in möchte ich in der Kopfzeile die Versionsnummer sehen und per Info-Symbol diese Release Notes öffnen, damit ich weiß, welcher Stand läuft und was sich geändert hat.
- Als Fachverantwortliche:r möchte ich Farben, Schriftgrößen und Abstände an einer zentralen Stelle (theme.css) anpassen, damit das Aussehen ohne Programmierkenntnisse änderbar ist.

### Betrieb und Sicherheit
- Als Betrieb möchte ich die Anwendung als zwei Docker-Images (App und PDF-Dienst) erhalten, die bei jedem Merge automatisch gebaut und auf Docker Hub veröffentlicht werden, damit Updates ohne Handarbeit bereitstehen.
- Als Betrieb möchte ich ein Helm-Chart mit Argo-CD-Anbindung, das den neuen Image-Tag automatisch übernimmt (GitOps), damit jede Änderung nachvollziehbar im Cluster landet.
- Als Betrieb möchte ich, dass die App auch unter einem Unterpfad hinter einem Proxy läuft, damit sie sich in bestehende Portale einfügt.
- Als Betrieb möchte ich, dass Zugangsdaten in einem Kubernetes-Secret liegen, Container ohne Root-Rechte laufen und Einstellungen auf einem dauerhaften Volume gespeichert werden, damit der Betrieb sicher und stabil ist.
- Als Betrieb möchte ich optional ein Tracing mit Langfuse einschalten, bei dem Dokumentinhalte ausgeblendet werden können, damit ich Laufzeiten und Fehler analysieren kann, ohne Inhalte preiszugeben.
- Als Betrieb möchte ich Größenbegrenzungen für Uploads und Archive, damit übergroße oder präparierte Dateien den Dienst nicht lahmlegen.
- Als Informationssicherheit möchte ich eine Software-Stückliste (SBOM) der Python-Pakete und der Docker-Images, damit Abhängigkeiten und Lizenzen geprüft werden können.
- Als Entwicklung möchte ich automatische Tests für App und PDF-Dienst, die bei jedem Push laufen, damit Änderungen nichts kaputt machen.

## Versionen

### 1.18.0
- Hinweise zu den Variablen sowie Beschreibungen und Notizen der Profile gibt es jetzt auf Deutsch und Englisch: Wer einen Text in einer Sprache ändert, überschreibt damit die andere Fassung. Das eigene Sprachmodell übersetzt im Hintergrund und holt nach, was ohne Verbindung liegen bleibt
- Bei der Extraktion bekommt die KI weiterhin genau den Wortlaut, den jemand geschrieben hat
- Unter „Übersetzungen“ steht zu jeder Übersetzung Quelle, Richtung, Zeitpunkt, Modell, Version der Anweisung und bei Profilen die Person

### 1.17.0
- Die ganze App gibt es jetzt auch auf Englisch: Der Knopf „EN“ oder „DE“ oben rechts schaltet die Sprache um, der Browser merkt sich die Wahl

### 1.16.3
- Oben auf jeder Seite steht jetzt der Hinweis, dass quackflow-F14 ein Prototyp ist und gerade nutzerzentrierte Tests laufen

### 1.16.2
- Python-Pakete von App und PDF-Dienst aktualisiert, darunter die Bibliotheken zum Lesen und Markieren von PDFs. An der Bedienung ändert sich nichts

### 1.16.1
- Sicherheit: Die Docker-Images basieren jetzt auf Docker Hardened Images. Sie enthalten weder Shell noch Paketmanager und laufen ohne Root-Rechte. An der Bedienung ändert sich nichts

### 1.16.0
Dieses Release bringt zwei Neuerungen: Einstellungen lassen sich als Extraction Profile je Kunde speichern, mit Versionen verwalten und passend zum PDF laden. Und während die KI liest, zeigt eine Entenfamilie auf dem Bildschirm, dass die Extraktion läuft.

- Extraction Profile: Variablen und System-Prompt je Kunde unter einem Namen speichern und passend zum PDF laden, mit Beschreibung, Ersteller, Datum und dem LLM, mit dem das Profil erprobt wurde. Läuft gerade ein anderes LLM, erscheint ein Hinweis
- „+ Neues Profil“ beginnt mit leeren Variablen und dem Standard-Prompt. Gingen dabei ungespeicherte Einstellungen verloren, warnt die App vorher
- Versionen: Änderungen an einem Profil werden als nächste Version gespeichert, ältere bleiben erhalten und ladbar. Die Unterschiede zur Vorversion werden angezeigt
- Profile sind für alle sichtbar, nach Kunde gruppiert und durchsuchbar. Sie werden archiviert statt gelöscht
- Enten: Läuft nichts, sitzen die Entchen nebeneinander auf der Statusmeldung. Sobald die KI ein Dokument liest, stehen sie auf und laufen mit der Flagge „extraktion ongoing“ über den Bildschirm, danach kommen sie zurück. Die App bleibt dabei normal bedienbar. Wer im Betriebssystem Bewegungen reduziert hat, sieht die Entchen sitzen bleiben und während des Laufs die Flagge zeigen
- Geändert: Variablen und System-Prompt gelten jetzt je Browser statt für alle. Die bisherigen gemeinsamen Einstellungen sind der Startwert. Geteilt werden Einstellungen über Profile
- Geändert: Variablen und System-Prompt stehen unter der Überschrift „Profil konfigurieren“

### 1.15.0
- Variablen „mehrfach“: mehrere Werte je Dokument, die alle für jede Position gelten (z. B. mehrere Projekt-IDs für alle Leistungskategorien). Tabelle und Excel zeigen eine Zeile je Kombination
- Statt des Hakens „je Position“ gibt es je Variable die Auswahl „einmal“, „mehrfach“ oder „je Position“. Gespeicherte Variablen werden automatisch übernommen
- „mehrfach“ funktioniert auch ohne KI: Das Suchmuster nimmt alle verschiedenen Treffer, bei Kennungen, Zahlen und Daten auch aus Aufzählungen wie „P-100, P-200 und P-300“

### 1.14.0
- Lehnt der KI-Server den Zugriff ab, zeigt die App, ob kein API-Schlüssel angekommen ist oder ein vorhandener abgelehnt wird, mit Hinweisen auf typische Fehler. Der Schlüssel selbst wird nie angezeigt
- Leerzeichen, Zeilenumbrüche, Anführungszeichen und „Bearer“ um den API-Schlüssel herum werden automatisch entfernt

### 1.13.0
- Zertifikatsprüfung der KI-Verbindung heißt wie bei firefly-ARC: LLM_VERIFY_TLS bzw. im Chart llm.verifyTls (die bisherigen Namen gelten weiter)
- Verständlicher Hinweis, wenn das Zertifikat des KI-Servers nicht anerkannt wird

### 1.12.0
- Code aufgeräumt und in kleinere Module aufgeteilt, automatische Tests für App und Extractor
- Regex: IBAN mit Leerzeichen wird vollständig erkannt

### 1.11.0
- Info-Symbol neben der Versionsnummer zeigt diese Release Notes

### 1.10.0
- KI-Verbindung kommt nur noch aus der .env, der Abschnitt in der Oberfläche entfällt
- Spalten der Ergebnistabelle sind immer die definierten Variablen

### 1.9.2
- Ente als Favicon

### 1.9.1
- Ergebnistabelle wieder links neben der PDF-Ansicht

### 1.9.0
- Variablen „je Position“: alle Zeilen einer Tabelle werden ausgelesen, eine Ergebniszeile je Position
- Hinweis für die KI je Variable, ausführlicherer Standard-System-Prompt
- Bessere Markierung im PDF (umbrochene Tabellenzellen, 687,00 und 687.00)
- Versionsnummer in der Kopfzeile
