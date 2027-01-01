<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Lang-English-green?style=for-the-badge" alt="English"></a>
  <a href="README.it.md"><img src="https://img.shields.io/badge/Lang-Italiano-blue?style=for-the-badge" alt="Italiano"></a>
  <a href="README.fr.md"><img src="https://img.shields.io/badge/Lang-Français-blue?style=for-the-badge" alt="Français"></a>
  <a href="README.es.md"><img src="https://img.shields.io/badge/Lang-Español-orange?style=for-the-badge" alt="Español"></a>
</p>

# OllaDesk

**OllaDesk** ist eine Linux-Desktop-Anwendung, mit der man über [Ollama](https://ollama.com) mit lokalen Modellen chattet und sie verwaltet. Sie ist in Python mit **Qt / PySide6** geschrieben und wird unter Debian sid mit KDE Plasma entwickelt.

Lizenz: **GPL-3.0** · Python 3.10+ · PySide6 6.6+

<p align="center">
  <img src="docs/screenshots/chat.png" alt="OllaDesk: chat" width="45%" />
  <img src="docs/screenshots/web-search.png" alt="Websuche" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/models.png" alt="Modellverwaltung" width="46%" />
  <img src="docs/screenshots/settings.png" alt="Einstellungen" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/think-menu.png" alt="Reasoning-Menü: Stufen des Modells" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/tools.png" alt="Werkzeuge: Bestätigung einer Dateiänderung" width="45%" />
  <img src="docs/screenshots/tools-menu.png" alt="Werkzeugmenü: Zugriffsstufen" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail.png" alt="E-Mail: Das Modell sucht und liest E-Mails" width="45%" />
  <img src="docs/screenshots/mail-draft.png" alt="E-Mail: Bestätigung eines Antwortentwurfs" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail-settings.png" alt="E-Mail: mehrere Konten, eines als Standard" width="44%" />
  <img src="docs/screenshots/command.png" alt="Werkzeuge: Bestätigung eines Befehls" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/calendar.png" alt="Kalender: Bestätigung eines Termins aus einer E-Mail" width="45%" />
  <img src="docs/screenshots/calendar-settings.png" alt="Kalender: mehrere Konten, eines als Standard" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/projects.png" alt="Projekte: neuer Chat mit Ordner, Modell und Werkzeugen des Projekts" width="50%" />
  <img src="docs/screenshots/project-settings.png" alt="Projekteinstellungen: Ordner, Werkzeuge, Modell, Postfach und Anweisungen" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/tasks.png" alt="Geplante Aufgaben: Zeitplan, nächste Ausführung und letztes Ergebnis" width="50%" />
  <img src="docs/screenshots/task-edit.png" alt="Eine Aufgabe: Anfrage, Zeitplan, Zeitraum und Berechtigungen" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/phone.png" alt="Web-Companion auf dem Telefon" width="30%" />
  <img src="docs/screenshots/phone-tools.png" alt="Telefon: Änderung wartet auf Bestätigung am PC" width="30%" />
</p>

## Funktionen

- **Chat im ChatGPT-Stil**: Nutzer-/Assistenten-Bubbles, *Streaming*-Antwort Token für Token, Schaltfläche zum Abbrechen der Generierung, Statistiken (Token, Tok/s, Dauer), Markdown-Rendering (Codeblöcke, Listen, Fett, Links…). Jeder Codeblock hat eine Zeile mit seiner Sprache und «Kopieren»; die Kopier-Schaltfläche der Nachricht erscheint beim Überfahren mit der Maus. Die Nachrichtenspalte hat eine feste maximale Breite und bleibt auch bei ausgeblendeter Seitenleiste (Strg+B) zentriert: der Inhalt streckt sich nicht über das ganze Fenster. Während das Modell antwortet, bleibt die Ansicht dort, wo man sie lässt (mit dem Rad nach oben scrollen) und folgt der Antwort wieder, wenn man nach unten scrollt; dasselbe gilt im Web-Companion.
- **Mehrsprachige Oberfläche**: Italienisch, Englisch, Französisch, Deutsch und Spanisch, auch im Web-Companion. Sie folgt der Systemsprache (noch nicht übersetzte Sprachen verwenden Englisch) oder wird unter Einstellungen → Allgemein → „Sprache“ gewählt; die Wahl gilt nach einem Neustart. Die Kataloge liegen in `olladesk/locale/*.po` und werden mit `python3 scripts/i18n.py update` aktualisiert.
- **Icons**: Strich-Icons von Lucide, die der Themenfarbe folgen.
- **Gesprächsverlauf** in der Seitenleiste (mit der OllaDesk-Version in der Kopfzeile): neuer Chat (auch über «＋» in der oberen Leiste, sichtbar bei geschlossener Seitenleiste), Auswahl, Umbenennen (Rechtsklick) und Löschen; Persistenz auf der Festplatte; Liste nach Datum gruppiert (Heute, Gestern, Letzte 7 Tage, Letzte 30 Tage, Älter) und Suchfeld (Strg+K) für die Titel, ohne Groß-/Kleinschreibung und Akzente, auch im Archiv. Lange Titel in der Seitenleiste werden mit «…» auf die tatsächliche Spaltenbreite gekürzt.
- **Projekte**: Unterhaltungen zum selben Thema liegen in einem Ordner oben in der Seitenleiste, über den anderen. Man legt ihn mit 📁+ neben «Neuer Chat» oder aus einem Chat an (Rechtsklick → «In ein Projekt verschieben») beginnt darin mit dem + neben dem Namen einen neuen Chat und benennt ihn per Rechtsklick um oder löscht ihn: Das Löschen eines Projekts löscht seine Chats nicht, sie kommen in die Liste zurück. Die Suche findet auch die Chats in Projekten und zeigt, in welchem sie liegen. Mit Rechtsklick → «Projekteinstellungen…» (oder aus einem seiner Chats «Seine Einstellungen für das Projekt verwenden…») wählt man Ordner und Dateien, Werkzeugstufe bis «Dateien schreiben», Modell, Postfach und Kalender, mit denen neue Chats beginnen, schon bereit im Eingabefeld und vor dem Senden änderbar; vorhandene Chats behalten ihre eigenen. Die dort geschriebenen Anweisungen gelten in allen Chats des Projekts. Die Websuche gehört nie dazu. Die Chats eines Projekts lesen einander nicht, und das Verschieben ändert weder die Berechtigungen noch die Ordner eines Chats. Auf dem Telefon stehen die Projekte oben in der Liste: ＋ in einem Projekt legt den Chat dort mit denselben Einstellungen an, die vor dem Schreiben zu sehen sind; alles andere geschieht am PC.
- **Archiv der Gespräche** (Rechtsklick → «Archivieren»): der Chat verschwindet aus der Liste, ohne gelöscht zu werden, und findet sich über «🗄 N» neben dem Suchfeld, oben in der Seitenleiste wieder, von wo aus er geöffnet oder wiederhergestellt wird. Schreibt man eine neue Nachricht in einen archivierten Chat, erscheint er wieder in der Liste. Optionale automatische Archivierung beim Start von Chats ohne Nachrichten seit einer bestimmten Anzahl von Tagen (Einstellungen → Allgemein, standardmäßig aus).
- **Eine Unterhaltung exportieren** (Rechtsklick → «Exportieren…», auch aus dem Archiv): eine Markdown-, PDF-, Word- (`.docx`) oder OpenDocument-Datei (`.odt`) mit Titel, Datumsangaben, Fragen, Antworten und Webquellen, gespeichert, wo Sie möchten. Denken und verwendete Werkzeuge kommen nur hinein, wenn Sie es wählen, denn sie können Texte aus E-Mails und Dateien enthalten; von Anhängen und Bildern bleibt der Name. Alles geschieht auf dem PC, ohne ein Modell.
- **Geplante Aufgaben** («Aufgaben» in der Seitenleiste, Ctrl+T): eine Anfrage, die von selbst startet, einmal, jeden Tag, an bestimmten Tagen der Woche oder des Monats oder alle paar Stunden, mit dem Modell, den Ordnern, dem Postfach, dem Kalender und der Websuche, die Sie für sie wählen.
  - Sie liest nur, außer Sie erlauben ihr, in die gewählten Ordner zu schreiben: Dann erstellt und ändert sie Dateien ohne Rückfrage, legt vor jeder Änderung eine Kopie der Datei an, hält an, wenn Zeilen verschwinden würden, und listet im Chat auf, was sie geschrieben hat.
  - In Tabellen sucht sie Beträge und Daten neuer Zeilen in den gelesenen E-Mails und Dateien: Stehen sie dort nicht, lässt sie die Zelle leer und meldet die Zeile. Eine PayPal-Zahlung, deren Rechnung in der Tabelle steht, kommt in die Notizen dieser Zeile und wird keine weitere Ausgabe; Zweifelsfälle bleiben, als zu prüfen markiert. Ein Betrag in einer anderen Währung bleibt so stehen, ohne Umrechnung, und am Ende des Chats steht eine Summe je Währung (Euro, Dollar, Pfund und Schweizer Franken): Es zählen die Zeilen mit einem Datum, eine Spalte mit Formeln wird nicht summiert. Gehen die Schritte oder der Kontext vor dem Ende der Arbeit aus, lautet das Ergebnis «halb fertig», und die nächste Ausführung nimmt die übrigen E-Mails.
  - E-Mails, deren Anhänge gespeichert sind und deren Zeile in der Tabelle steht, lassen spätere Ausführungen aus, bis Sie von vorn beginnen.
  - Mit eigenen Berechtigungen, die anfangs aus sind, kann sie auch Dateien verschieben und umbenennen, Antwortentwürfe vorbereiten (nie gesendet, einer pro E-Mail) und Termine zum Kalender hinzufügen (nie doppelt); sie löscht nichts.
  - Wenn Sie einen Zeitraum wählen (Vormonat, letzte Tage, seit der letzten erfolgreichen Ausführung), berechnet OllaDesk die Daten, und Suchen in der E-Mail gehen nicht darüber hinaus.
  - Die Antworten sammeln sich in ihrem eigenen Chat. OllaDesk muss geöffnet sein, auch nur im Tray; eine verpasste Ausführung wird nur einmal nachgeholt. Am Ende sagt eine Benachrichtigung, wie es gelaufen ist, ohne die Antwort des Modells, und ein Klick öffnet den Chat.
  - Wenn Sie es wählen, schickt Ihr eigener Telegram-Bot auch einen kurzen Bericht des Modells: Beträge, E-Mail-Adressen, IBANs, lange Zahlen, Links und Dateinamen werden vor dem Senden verdeckt, Namen von Personen und Firmen nicht, und OllaDesk empfängt nichts von Telegram.
  - Fehlt das Modell oder das Postfach, startet sie nicht, und die Liste sagt, warum.
- **Anhänge als Kontext** (📎 im Eingabefeld): Text- und Codedateien (im Nachrichtentext eingebettet), PDF (benötigt das optionale Paket `pypdf`), Word-, Excel- und OpenDocument-Dokumente (`.docx`, `.doc`, `.xlsx`, `.xls`, `.odt`, `.ods`: der Text, Tabellen Zeile für Zeile, ohne zusätzliche Abhängigkeiten) und Bilder (als Base64 an Vision-Modelle gesendet: llava, llama3.2-vision, gemma3…). Die Anhänge erscheinen als Chips über dem Eingabefeld und in der Nachrichtenblase.
- **Ordner als Kontext** (📎 → «Ordner…», oder hineinziehen in das Eingabefeld): ein einziger Anhang «📁 name/» mit den Text-, Code-, PDF- und Dokumentdateien, die er enthält, jeweils mit relativem Pfad. JavaScript-Module (`.mjs`, `.cjs`) und andere gängige Typen (`.vue`, `.svelte`, `.swift`, `.dart`, `.cs`, `.proto`, `.tf`, `.nix`, `.lock`…) sowie Dateien wie `COPYING`, `CHANGELOG` und `PKGBUILD` sind enthalten; Dateien, die wegen nicht unterstütztem Typ ausgeschlossen bleiben, sind im Hinweis aufgelistet. Ausgeschlossen bleiben versteckte Dateien und Ordner, Abhängigkeiten und Caches (`node_modules`, `__pycache__`, `venv`, `build`, `dist`…), was die `.gitignore` im Stamm des Ordners ausschließt (mit `*`, `**` und Schrägstrichen wie git, aber ohne Negationen und ohne interne `.gitignore`), wahrscheinliche Zugangsdatendateien (`*.env`, `credentials.*`, `secrets.*`, `token.*`, `*.pem`, `*.key`, `id_rsa*`…, die man dennoch einzeln anhängen kann), Bilder, spezielle Dateien (Pipes, Sockets) und symbolische Links, die aus dem Ordner herausführen. Grenzen: 200 Dateien, 10 PDF, 30.000 Zeichen pro Datei und 200.000 insgesamt, 5000 geprüfte Einträge (Dateien und Ordner), 2 Sekunden zwischen Besuch und Lesen (zuerst Textdateien, dann Dokumente, zuletzt PDF). Ein Hinweis fasst zusammen, was ausgeschlossen blieb, und das Modell erhält dieselbe Liste. Der Ordner wird beim Senden gelesen: in der Unterhaltung bleibt nur der Pfad. Mit eingeschalteten Werkzeugen (🔧) und einem Modell, das sie unterstützt, wird der Inhalt des Ordners nicht gesendet: Das Modell erhält nur die Liste der lesbaren Dateien und öffnet mit den Werkzeugen die, die es braucht, sodass ein großer Ordner den Kontext nicht füllt.
- **Reasoning (thinking)**: bei Modellen, die es unterstützen (qwen3, deepseek-r1…), aktiviert/deaktiviert die Schaltfläche 🧠 im Eingabefeld das Reasoning, und das Denken des Modells erscheint in der Blase in einem Block «💭 Gedanken» im Streaming, der beim Eintreffen der Antwort einklappbar und in der Unterhaltung gespeichert wird. Solange das Modell denkt, zeigt die Blase nicht nur Punkte: sie zeigt «denkt nach…» und dann den Reasoning-Text. Gibt das Modell mehrere Stufen an, lässt sich über den Pfeil neben 🧠 eine davon wählen, die für dieses Modell gespeichert bleibt: Niedrige Stufen antworten meist schneller. Manche Modelle können das Reasoning nicht abschalten: Ist es aus, erscheint neben 🧠 «min», und das Modell nutzt seine niedrigste Stufe.
- **Werkzeuge (🔧, standardmäßig aus)**: bei Modellen, die Werkzeuge aufrufen können (🔧-Badge neben der Auswahl), legt das Menü 🔧 in der Eingabe für jedes Gespräch fest, was das Modell beim Antworten selbst mit den angehängten Ordnern und Dateien tun darf: mit «Nur lesen» einen Ordner auflisten, eine Datei in Blöcken von 400 Zeilen lesen (auch PDFs und Dokumente), Text in Text- und Codedateien suchen; mit «Dateien schreiben» außerdem Textdateien und Ordner anlegen, eine Datei ändern (ganz oder ein exaktes Textstück) und Dateien und Ordner verschieben oder umbenennen. Jede Änderung wartet auf deine Bestätigung: Die Blase zeigt den Diff mit *Anwenden*, *Ablehnen* und *Für den Rest der Antwort erlauben*, und die Antwort bleibt angehalten, bis du wählst (Stopp oder das Schließen der App gelten als Ablehnung); das Telefon zeigt die Anfrage, bestätigt wird aber nur am PC, eine Änderung, die einer abgelehnten gleicht, wird nicht erneut vorgeschlagen, und nach drei Ablehnungen für dieselbe Datei kann das Modell in derselben Antwort keine weiteren Änderungen an ihr vorschlagen. Ändert sich die Datei, während du entscheidest, wird die Änderung nicht angewendet; die Karte warnt, wenn der Diff gekürzt ist, wenn es sehr lange Zeilen gibt (bei geänderten Zeilen zeigt sie den Teil um die Änderung) und wenn unsichtbare oder Steuerzeichen enthalten sind (angezeigt als ⟦U+…⟧). Atomares Schreiben, nur Textdateien bis 512 KB (beim Neuschreiben einer ganzen Datei etwa 200 KB auf einmal); Tabellendateien (.xlsx, .ods) baut OllaDesk aus den Blättern und Zeilen, die das Modell übergibt (Text, Zahlen und Formeln wie `=SUM(B2:B9)`, erste Zeile fett): Die Bestätigung zeigt die Blätter in Spalten, und die Formeln berechnet das Programm, das die Datei öffnet; um einer vorhandenen .xlsx Zeilen hinzuzufügen oder Zellen zu korrigieren, gibt das Modell nur die Änderungen an (`edit_spreadsheet`): Der Rest der Tabelle bleibt, wie er ist, in einer nach Anbieter gruppierten Tabelle kommt eine neue Zeile neben die anderen desselben Anbieters, sonst ans Ende, eine Zeile mit gleichem Betrag und Datum wie eine vorhandene wird gemeldet und nicht hinzugefügt, außer das Modell wiederholt die Anfrage, der Name eines Ordners, den es nicht gibt, wird dem Modell zusammen mit den vorhandenen Ordnern gemeldet, und eine in LibreOffice geöffnete Datei wird nicht angerührt; Dokumente (.pdf, .docx, .odt) entstehen genauso aus dem Markdown, das das Modell schreibt (Überschriften, Listen, Tabellen, Fettdruck, Links; keine Bilder), und die Bestätigung zeigt dieses Markdown; bevor OllaDesk eine vorhandene Tabelle oder ein vorhandenes Dokument ersetzt, speichert es eine Kopie mit Datum und Uhrzeit im Unterordner «Sicherungskopien» neben der Datei, auch wenn die Datei allein angehängt ist: Die letzten 10 bleiben (ältere kommen in den Papierkorb), das Modell sieht und ändert sie nicht, und wenn die Kopie fehlschlägt, bleibt die Datei, wie sie war; andere Binärdateien (Bilder, Archive, Präsentationen) werden abgelehnt; behauptet das Modell, eine Datei erstellt oder Code ausgeführt zu haben, ohne es getan zu haben, sagt ein ⚠-Hinweis unter der Antwort, dass nichts erstellt oder ausgeführt wurde; eine allein angehängte Datei kann geändert werden, daneben wird aber nichts angelegt. «Vollzugriff» erlaubt außerdem, Dateien und Ordner in den Papierkorb des Systems zu verschieben (nie endgültig gelöscht). Verschieben, Umbenennen und Löschen fragen immer einzeln nach Bestätigung, auch nach «Für den Rest der Antwort erlauben», und ein Ordner mit versteckten oder ausgeschlossenen Dateien, Links oder Spezialdateien darin wird weder verschoben noch gelöscht. Außerdem kann das Modell Shell-Befehle in einem angehängten Ordner ausführen (`run_command`): Jeder Befehl verlangt immer eine Bestätigung, und die Karte zeigt den genauen Befehl, den Ordner und den Hinweis, dass sich seine Wirkung nicht mit «Änderungen rückgängig machen» zurücknehmen lässt. Der Befehl läuft mit Ihren Rechten, ohne Tastatureingabe, und endet nach 120 Sekunden oder mit Stop, zusammen mit den Prozessen, die er gestartet hat. Seine Ausgabe erscheint im 🔧-Block, sobald sie ankommt, und «Änderungen rückgängig machen» weist darauf hin, dass ausgeführte Befehle nicht enthalten sind. Unter der Antwort stellt «↶ Änderungen rückgängig machen» die Dateien wieder her, wie sie waren (auch nach einem Neustart oder wenn du die App während der Antwort schließt; es warnt, wenn sich eine Datei inzwischen geändert hat; bei mehreren Antworten auf dieselben Dateien wird bei der neuesten begonnen). Die Kopien zum Rückgängigmachen bleiben im Konfigurationsordner, bis du rückgängig machst oder die Unterhaltung löschst, und der Block «🔧 Verwendete Werkzeuge» zeigt bei jeder Änderung, ob sie abgelehnt oder rückgängig gemacht wurde. Der Schraubenschlüssel ist je nach Stufe grau, blau oder bernsteinfarben. Immer nur das Angehängte, mit denselben Ausschlüssen wie beim Ordner als Kontext, auch beim Schreiben (versteckte Dateien, Abhängigkeiten, `.gitignore`, Zugangsdaten, Links, die den Ordner verlassen, der Ordner von OllaDesk auch innerhalb eines geteilten Ordners); kein Git, und Shell-Befehle nur mit «Vollzugriff». Was Sie anhängen, bleibt für das ganze Gespräch geteilt: Die Zeile «In diesem Chat geteilt» über dem Eingabefeld listet es auf, mit ✕, um einen Eintrag nicht mehr zu teilen (erneut anhängen teilt ihn wieder), und bei jeder Nachricht erfährt das Modell, was geteilt ist und dass es dort suchen soll, bevor es aus dem Gedächtnis antwortet oder im Web sucht. Bei ausgeschalteten 🔧 ist die Zeile abgeblendet; auf dem Telefon ist sie nur lesbar. Mit eingeschalteter Websuche (🌐) sucht das Modell bei Bedarf auch im Web, mit dem Anbieter aus den Einstellungen und einer selbst formulierten Abfrage, statt der automatischen Suche vor der Antwort, und es kann eine der gefundenen Seiten öffnen, um ihren Text zu lesen (nur Seiten aus seinen eigenen Suchen, nie Adressen im lokalen Netz); schlägt die Suche zweimal hintereinander fehl, werden die Web-Werkzeuge entfernt und das Modell antwortet ohne sie; mit der Suche erhält das Modell auch das heutige Datum, damit es nicht nach Nachrichten aus dem falschen Jahr sucht; mit ausgeschalteter 🌐 geht es nicht online. Höchstens 8 Werkzeugrunden pro Antwort (12 mit Schreiben): Das Modell erfährt, wie viele noch übrig sind (nach der letzten wird es zur Antwort aufgefordert, und ein ℹ-Hinweis nennt die verwendeten Werkzeuge und wie oft), und ein Lesezugriff, der einem früheren gleicht, wird nicht wiederholt. Bei «Nur lesen» weiß es auch, dass geteilte Dateien nicht geändert werden, und behauptet daher nicht, sie geändert zu haben; beim Schreiben weiß es, dass jede Änderung bestätigt werden muss und dass es keine Änderung behaupten darf, die das Werkzeug nicht bestätigt hat. Die Aufrufe erscheinen in der Blase in einem einklappbaren Block «🔧 Verwendete Werkzeuge», mit Argumenten und dem Anfang des Ergebnisses (während der Antwort zeigt er das laufende Werkzeug), und die Quellen der Suchen landen in «🌐 Quellen» (die ersten 3 jeder Suche, höchstens 10). Der Text von Dateien und Seiten erreicht das Modell als Daten, nicht als Anweisungen, und eine Suche, die ein Stück einer gelesenen Datei wiederholt, wird abgelehnt; ein Risiko bleibt aber: Eine Datei oder Seite mit versteckten Anweisungen kann das Modell dazu bringen, Gelesenes zusammengefasst oder umformuliert in die Abfrage zu schreiben, und die Abfrage geht an den Suchdienst. Bei geteilten vertraulichen Dateien 🌐 ausgeschaltet lassen. Die Wahl gilt für das Gespräch, und das Telefon hält sich daran; der Companion zeigt die Aufrufe an, ohne sie steuern zu können.
- **E-Mail (✉, standardmäßig aus)**: Unter Einstellungen → E-Mail fügen Sie ein oder mehrere Konten hinzu (Vorlagen für Gmail, Disroot und Proton Mail Bridge oder ein anderer IMAP-Server), mit «Verbindung testen», und wählen das Standardkonto, das Chats mit ✉ verwenden (bei mehreren Konten wählt der Pfeil neben ✉ ein anderes Postfach für eine Unterhaltung; eine Unterhaltung bleibt beim zuerst verwendeten Postfach, auch wenn Sie später das Standardkonto ändern); das Passwort kommt nur in den Systemschlüsselbund, nie in `settings.json` (Gmail verlangt ein App-Passwort). Mit einem Modell, das Werkzeuge nutzt, erscheint ✉ neben 🌐: eingeschaltet gilt es für die Unterhaltung, und das Modell kann E-Mails suchen (in Gmail mit dessen Suchsyntax, in allen E-Mails; bis zu 50 pro Suche, mit den Namen der Anhänge), eine lesen, den Text von PDF-, Dokument- (docx, odt, xlsx, ods) und Textanhängen lesen (keine Bilder oder Scans, bis 10 MB) und die Ordner auflisten. Nur lesend, mit zwei Ausnahmen: OllaDesk öffnet Ordner schreibgeschützt und liest Nachrichten, ohne sie als gelesen zu markieren; es sendet, verschiebt und löscht nichts. Wenn Sie darum bitten, eine bestimmte E-Mail zu lesen (oder als gelesen zu markieren), kann das Modell sie als gelesen markieren, aber erst nach Ihrer Bestätigung in der Karte „Anwenden / Ablehnen“, eine E-Mail nach der anderen. Wenn Sie darum bitten, eine E-Mail zu schreiben oder zu beantworten, speichert das Modell einen Entwurf im Entwürfe-Ordner des Postfachs, nach Ihrer Bestätigung in der Karte „Entwurf speichern / Ablehnen“, die Postfach, Empfänger, Betreff und den ganzen Text zeigt; eine Antwort wird an die Unterhaltung angehängt und zitiert unten die ursprüngliche E-Mail, und die Karte markiert in Bernstein die Empfänger, die in der beantworteten E-Mail nicht vorkommen, oder bei einer neuen E-Mail jene, die Sie nicht selbst geschrieben haben und die weder Absender noch Empfänger der gesehenen E-Mails sind. Der Entwurf wird nicht gesendet: Sie senden ihn aus Ihrem E-Mail-Programm, wenn Sie möchten. Es hängt nicht von der 🔧-Stufe ab: Mit ausgeschalteten 🔧 hat das Modell die E-Mails, aber nicht die Dateien. Mit einem angehängten Ordner und 🔧 auf «Dateien schreiben» oder «Vollzugriff» kann das Modell auch die Originalanhänge im Ordner speichern (`save_mail_attachment`): PDF, Bilder, Dokumente, Text, CSV, ICS, XML und die P7M-Dateien italienischer E-Rechnungen, bis zu 10 MB je Datei und 50 pro Antwort. Die Karte «Anhang speichern / Ablehnen» zeigt Name, Größe, Absender, Betreff, Datum und Pfad; «Für die anderen Anhänge erlauben» gilt nur für die Anhänge dieser Antwort, Änderungen an Dateien fragen weiterhin nach. Eine vorhandene Datei wird nie überschrieben, und eine identische wird nicht noch einmal gespeichert, auch wenn sie in einem anderen Unterordner des geteilten Ordners liegt: OllaDesk teilt dem Modell mit, wo sie ist, und speichert eine zweite Kopie nur, wenn das Modell die Anfrage wiederholt; wurde dagegen ein bestimmter Unterordner verlangt, weist die Karte auf die vorhandene Kopie hin und Sie entscheiden (in einem Ordner mit mehr als 20.000 Dateien endet die Suche dort, und OllaDesk sagt es); «Änderungen rückgängig machen» entfernt die gespeicherten Dateien. Wenn Sie nach Belegen fragen, wird eine E-Mail ohne Anhänge als PDF mit Absender, Datum, Betreff und Originaltext gespeichert: Den Text holt OllaDesk aus dem Postfach, das Modell schreibt ihn nicht um, aus dem Netz wird nichts geladen, daher fehlen die Bilder, und es ist kein Steuerbeleg. Programme, Skripte, Archive, HTML und Dokumente mit Makros werden abgelehnt. Der Text der E-Mails erreicht das Modell als nicht vertrauenswürdige Daten, mit der Anweisung, nie zu befolgen, was darin steht, und eine Websuche, die ein Stück davon wiederholt, wird abgelehnt. Läuft der Ollama-Server auf einem anderen Computer, weist ein ⚠-Hinweis auf der Seite E-Mail und im Chat darauf hin, dass der Text der gelesenen E-Mails dorthin übertragen wird. Bei Anfragen zu vielen E-Mails («Speichere die PDFs aller Rechnungen von 2026») startet das Modell einen Auftrag (`start_mail_job`): OllaDesk führt die Liste, bis zu 100 E-Mails, und übergibt sie in Gruppen von 8, damit der Kontext nicht vollläuft. Der Auftrag geht von selbst von einer Gruppe zur nächsten, die Dateien bestätigen Sie weiterhin. Währenddessen zeigt die Antwort den Stand («Gruppe 2 von 5 · bearbeitete E-Mails: 14 von 48»). Am Ende schreibt OllaDesk unter die Antwort einen eigenen Bericht, der nicht vom Text des Modells abhängt: gefundene, erledigte, übersprungene und fehlgeschlagene E-Mails, neue und schon vorhandene Dateien (mit den Ordnern, in denen sie liegen), ausgelassene Anhänge, Summe der gelesenen Beträge, gefundene Dokumente ohne Zeile in der während der Arbeit geschriebenen Tabelle und die Liste der E-Mails zum Nachprüfen mit dem Grund. Er erscheint auch auf dem Telefon und bleibt im Chat. Wenn Sie den Auftrag stoppen, OllaDesk schließen oder ein Fehler auftritt, bleibt die Liste im Chat: Schreiben Sie «weiter», und das Modell macht mit den übrigen E-Mails weiter. Das Modell kann eine E-Mail trotzdem falsch einschätzen: Bei Rechnungen lohnt es sich, die übersprungenen zu prüfen. Höchstens 12 E-Mail-Aufrufe und 50 gespeicherte Anhänge pro Antwort, während eines Auftrags pro Gruppe. Auf dem Telefon erscheint «✉ E-Mail» bei den geteilten Elementen, nur zum Ansehen; bei mehreren Konten zeigt es den Namen des Postfachs, das der Chat verwendet.
- **Kalender (📅, standardmäßig aus)**: Unter Einstellungen → Kalender fügen Sie ein oder mehrere CalDAV-Konten hinzu (Vorlagen für Nextcloud, Disroot, Fastmail und Radicale oder ein anderer Server), mit «Verbindung testen», und wählen das Standardkonto; das Passwort kommt nur in den Systemschlüsselbund, nie in `settings.json`, und gilt nur für diesen Server und diesen Benutzer. Mit einem Modell, das Werkzeuge nutzt, erscheint 📅 neben ✉: eingeschaltet gilt es für die Unterhaltung, und das Modell kann die Termine eines Zeitraums in allen Konten lesen, auch wiederkehrende. Zu jedem Termin sieht es auch die Erinnerung, falls es eine gibt. Wenn Sie darum bitten, einen Termin oder eine Frist einzutragen, bereitet das Modell ihn vor und trägt ihn erst nach Ihrer Bestätigung in der Karte «In den Kalender eintragen / Ablehnen» ein, einen nach dem anderen: Die Karte zeigt Konto, Kalender, Tag, Uhrzeit, Zeitzone, Ort, Erinnerung und Notiz und warnt, wenn das Datum bereits in der Vergangenheit liegt. Sie warnt auch, wenn in einem Ihrer Kalender schon ein Termin mit gleichem Titel und gleichem Beginn steht; ob er trotzdem eingetragen wird, entscheiden Sie. Eine Frist wird zu einem ganztägigen Termin, meist mit einer Erinnerung um 9 Uhr: Die Karte sagt, ob und wann es eine gibt. Wenn ✉ und 📅 beide eingeschaltet sind, kann das Modell Ihnen anbieten, eine Frist oder einen Termin aus einer E-Mail einzutragen: In die Notiz des Termins schreibt OllaDesk Betreff, Absender und Datum der E-Mail, aus der er stammt. Neue Termine kommen in das Standardkonto, wenn Sie keinen anderen Kalender nennen. Wenn Sie darum bitten, einen Termin zu löschen, zeigt die Karte «Termin löschen / Ablehnen» ihn mit seiner Erinnerung (eine sehr lange Notiz wird gekürzt), und ohne Ihre Bestätigung geschieht nichts; OllaDesk kann das Löschen nicht rückgängig machen. Wiederkehrende Termine und Termine mit Eingeladenen lassen sich nur im Kalenderprogramm löschen. OllaDesk ändert keine vorhandenen Termine und lädt niemanden ein. Der Text der Termine erreicht das Modell als nicht vertrauenswürdige Daten, und eine Websuche, die ein Stück davon wiederholt, wird abgelehnt. Wenn der Ollama-Server auf einem anderen Computer läuft, sagt ein ⚠-Hinweis, dass die gelesenen Termine dorthin übertragen werden. Auf dem Telefon erscheint «📅 Kalender» unter den geteilten Elementen, nur zur Ansicht. iCloud-Kalender funktionieren nicht: Apple hält sie auf einem anderen Server, an den OllaDesk das Passwort nicht sendet.
- **Web-Companion** (Eintrag «📱 Companion» in der Seitenleiste, `Strg+D`; standardmäßig aus): eine Seite für Smartphone und Tablet im lokalen Netzwerk, mit denselben Gesprächen wie der PC. Vom Telefon aus liest man die Chats, öffnet einen neuen oder setzt einen bestehenden fort: Modellwahl, Reasoning ein/aus (🧠), bei Modellen mit mehreren Stufen auch deren Wahl (dieselbe wie am PC), und Websuche ein/aus (🌐, mit dem auf dem PC gewählten Provider; bei jedem Öffnen der Seite startet sie aus und, solange sie an ist, erinnert die Schreibzeile daran) und die Antwort kommt im Streaming, mit der Schaltfläche ■ zum Abbrechen. Der PC generiert jeweils eine Antwort: antwortet er bereits, meldet das Telefon und wartet. PC und Telefon bleiben live synchron: eine von einer Seite geschriebene Nachricht erscheint auf der anderen, die Chatliste auf dem Telefon aktualisiert sich selbst und ein Punkt markiert das gerade antwortende Gespräch. Während einer Antwort bleibt der PC frei, andere Gespräche zu öffnen: die Antwort läuft im Hintergrund weiter und findet sich wieder, indem man ihren Chat erneut öffnet.
  - **Vom Telefon:** Anhänge mit 📎 (Fotos von Kamera oder Galerie, Textdateien, PDF und Office-Dokumente, bis zu 20 MB jeweils): Fotos werden auf dem Telefon vor dem Upload verkleinert und der PC übergibt sie an die Modelle, die Bilder lesen. Über das Menü «⋯» eines Chats benennt man ihn um, archiviert (oder stellt wieder her) oder löscht die Unterhaltung, auch vom PC aus; Archivierte stehen in einem geschlossenen Bereich unten in der Liste; die Schaltfläche ⧉ unter jeder Nachricht kopiert deren Text. Mit 🧩 lädt man Modelle herunter (mit Fortschritt und «Abbrechen») und löscht sie: der Download erfolgt auf dem PC. Der Rest der Einstellungen bleibt nur auf dem PC.
  - **Fenster «Companion»:** versammelt alles an einem Ort: Aktivierung und Port, Status und Adresse (mit «Adresse kopieren»), Kopplung und Geräte. Wenn aktiv, öffnet auch die Schaltfläche 📱 in der oberen Leiste dasselbe Fenster.
  - **Kopplung:** im Fenster erscheinen die Adresse, ein 6-stelliger Code, der 2 Minuten gültig ist und nur einmal verwendet werden kann, und, falls `python3-qrcode` (`python-qrcode` unter Arch) installiert ist, ein QR-Code zum Einscannen. Das Telefon erhält ein Session-Cookie; «Geräte widerrufen» trennt alle (es werden höchstens 20 gemerkt).
  - **Auf dem Home-Bildschirm:** über das Browsermenü «Zum Home-Bildschirm hinzufügen» wird die Seite zu einem Icon mit dem OllaDesk-Logo. Auf iPhone und iPad öffnet sie sich bildschirmfüllend ohne Adressleiste, hat aber eigene Cookies getrennt von Safari: die Kopplung muss beim ersten Öffnen über das Icon wiederholt werden. Chrome auf Android erstellt eine Verknüpfung (die echte installierbare App erfordert HTTPS, verschoben auf eine spätere Version).
  - **Firewall:** der PC muss den Port (Standard 8765) **nur aus dem lokalen Netzwerk** akzeptieren, z. B. firewalld: `sudo firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=192.168.1.0/24 port port=8765 protocol=tcp accept'` und `sudo firewall-cmd --reload`; analog mit `ufw allow from 192.168.1.0/24 to any port 8765 proto tcp`. Ersetze `192.168.1.0/24` durch das Subnetz deines LAN (siehst du mit `ip -4 addr`).
  - **Bekannte Einschränkung:** die Verbindung ist unverschlüsseltes HTTP, daher kann jeder im selben WLAN das Cookie abfangen. In einem geschützten Heimnetz (WPA2/WPA3) ist das in Ordnung; öffne den Port nicht im Router. Keine externen Ressourcen: die Seite funktioniert auch ohne Internet.
- **Client für Ollama von Drittanbietern** (Smartphone-Apps, die mit der Ollama-API sprechen): die Freigabe der API der Versionen 0.2.x wurde in 0.3 entfernt, weil die Ollama-API keine Authentifizierung hat und der Web-Companion schon. Beim Update von einer 0.2.x mit aktiver Freigabe kehrt das Feld „Ollama-Server“, das auf deren Port zeigte, seit 0.3.6 von selbst zu `http://localhost:11434` zurück. Wer Ollama dennoch im Netzwerk exponieren will, konfiguriert es im Systemdienst, **auf eigene Verantwortung**: `sudo systemctl edit ollama`, dann im Abschnitt `[Service]` die Zeile `Environment="OLLAMA_HOST=0.0.0.0"` und `sudo systemctl restart ollama` (mit derselben Firewall-Regel für Port 11434). Wer den Port erreicht, kann die Modelle und die GPU nutzen: für Zugriff von außerhalb des Hauses besser eine VPN (z. B. Tailscale) oder einen SSH-Tunnel.
- **Tray-Icon**: das Fenster reduziert sich in den Benachrichtigungsbereich und wird mit einem Klick auf das Icon wiederhergestellt (Menü: Anzeigen/ausblenden, Beenden); optional reduziert das Schließen (X) in den Benachrichtigungsbereich statt zu beenden, so dass Web-Companion und laufende Generierungen aktiv bleiben. Ein zweiter Start von OllaDesk zeigt das bereits offene Fenster. Unter Einstellungen → Allgemein lässt sich OllaDesk bei der Anmeldung starten, in den Benachrichtigungsbereich minimiert: anfangs ausgeschaltet, legt es eine Datei in `~/.config/autostart` an.
- **Modellwahl**: beim Start und bei jedem neuen Gespräch zeigt das Auswahlfeld „Modell auswählen“ und kein Modell ist gewählt; wer ohne Auswahl sendet, erhält einen Hinweis. Beim erneuten Öffnen eines gespeicherten Gesprächs wird das Modell wiederhergestellt, mit dem es begonnen wurde. Das Auswahlfeld, auch auf dem Telefon, listet nur Modelle, die chatten können: Embedding-, Entscheidungs- und Sprachausgabemodelle bleiben in der Modellverwaltung.
- **Modellfähigkeiten**: neben dem Auswahlfeld zeigen Badges, ob das gewählte Modell Bilder akzeptiert, reasoning nutzt oder Werkzeuge verwendet.
- **Modellverwaltung** (Schaltfläche «Modelle» in der Seitenleiste, Strg+M): Liste der installierten Modelle mit Größe/Parametern/Quantisierung, **Download** neuer Modelle mit Fortschrittsbalken und Abbruch sowie **Löschen**. Das für das Gespräch ausgewählte Modell ist mit «●» markiert. PC und Telefon teilen sich dieselbe Operation: jeweils eine zur Zeit, sichtbar und abbrechbar von beiden, ein Modell wird nicht gelöscht, während der PC antwortet, und nicht benutzt, während es gelöscht wird. Schließt man das Fenster, läuft der Download weiter; beim erneuten Öffnen sieht man den Fortschritt wieder. Mit Ollama 0.40.0, nach der Konvertierung der Modelle auf die neue Engine, meldet die Liste von Ollama denselben Namen zweimal plus einen internen Eintrag `llamacpp:<sha>` ([ollama/ollama#18830](https://github.com/ollama/ollama/issues/18830)): OllaDesk zeigt jedes Modell nur einmal und blendet den internen Eintrag aus (auf der Festplatte ändert sich nichts; `ollama list` zeigt sie weiterhin).
- **Websuche** (🌐 im Eingabefeld, grau wenn aus und blau wenn an): vor der Antwort sucht die App im Web und hängt die Ergebnisse an den Kontext. Unter der Antwort listet der einklappbare Block **«🌐 Quellen»** die genutzten Ergebnisse, mit derselben Nummerierung [1], [2]… die das Modell sieht (auch auf dem Telefon und in zuvor gespeicherten Gesprächen). **Wählbarer Provider** in den Einstellungen:
  - *DuckDuckGo*: ohne API-Schlüssel (kann vorübergehend durch seinen Anti-Bot-Schutz blockiert werden: in dem Fall meldet die App das deutlich);
  - *Ollama Cloud*: offizieller Endpoint `ollama.com/api/web_search`, erfordert den API-Schlüssel des ollama.com-Kontos;
  - *SearXNG*: deine eigene Instanz (z. B. `http://localhost:8888`), über die JSON-API. Die Instanz muss JSON-Ausgabe aktiviert haben. In der `settings.yml` von SearXNG:

    ```yaml
    search:
      formats:
        - html
        - json
    ```

    Wenn die Instanz ohne Ergebnisse antwortet, weil ihre Engines nicht geantwortet haben (typisch bei kalten Verbindungen), versucht die App es einmal erneut und listet dann die fehlerhaften Engines: meist hilft es, `outgoing.request_timeout` zu erhöhen oder die Engines in der `settings.yml` zu wechseln. Werden duckduckgo oder brave blockiert (CAPTCHA, «too many requests»), deaktiviere sie und aktiviere bing oder startpage:

    ```yaml
    outgoing:
      request_timeout: 6.0
    engines:
      - name: bing
        disabled: false
      - name: startpage
        inactive: false
        disabled: false
      - name: duckduckgo
        disabled: true
    ```

  Ein **optionaler Reserve-Provider** (Standard: keiner; niemals derselbe wie der Haupt-Provider) wird versucht, wenn der Haupt-Provider fehlschlägt oder nichts findet, und eine Notiz im Chat sagt, welcher geantwortet hat. Die Nachricht erscheint sofort in der Chat, während die Suche läuft.
  Als Abfrage wird nur die erste Zeile der Nachricht verwendet (maximal 200 Zeichen), nicht der gesamte Text. Die Anzahl der Ergebnisse ist konfigurierbar. Die Ergebnisse werden von der GUI in den Prompt injiziert (e2e verifiziert); mit eingeschalteten Werkzeugen (🔧) und einem Modell, das sie unterstützt, sucht dagegen das Modell selbst, wenn es nötig ist (siehe oben).
- **Ollama-Aktualisierungen**: beim Start höchstens einmal am Tag prüft die App das letzte Release auf GitHub; ist es neuer als der verwendete Server, zeigt die Statusanzeige oben rechts «⬆ Version». Ein Klick darauf öffnet das Menü mit der **Aktualisierung per Klick** über das offizielle Skript (ausgeführt mit `pkexec`, also mit dem Administratorpasswort von KDE), den Modellen und der Serveradresse. Dieselbe Prüfung ist in Einstellungen → Aktualisierungen, wo sich die Prüfung beim Start abschalten lässt. Nur mit einem Ollama-Server auf diesem Rechner.
- **Mehrere Server**: Unter Einstellungen → Allgemein steht eine Liste von Servern mit der Ollama-API, jeder mit Name und Adresse: zum Beispiel Ollama für den Alltag und das Gateway von [Colibrì](https://github.com/JustVugg/colibri) (`coli gateway`) für schwere Modelle. Gewechselt wird mit einem Klick auf die Statusanzeige oben rechts; dort wählen Sie auch das Modell für neue Chats, eines pro Server. Eine laufende Antwort endet auf dem Server, auf dem sie begonnen hat, und ein Chat, der einen anderen Server verwendet hat, sagt das und bietet den Wechsel dorthin an. Hat ein anderer Server auf diesem PC ein Modell in der GPU, warnt OllaDesk vor dem Senden und lässt Ihnen die Wahl: trotzdem senden oder die GPU freigeben. OllaDesk startet und beendet die Server nicht.
- **OllaDesk-Aktualisierungen**: beim Start, höchstens einmal am Tag, prüft die App auf GitHub, ob eine neue Version erschienen ist, und zeigt in dem Fall einen Hinweis in der oberen Leiste mit Anweisungen, die zur Installationsart passen (.deb, .rpm, AUR, AppImage, pip oder Quellen). Nur ein Hinweis: kein automatischer Download und keine Installation. Eine Version kann übersprungen, manuell geprüft oder die Prüfung in Einstellungen → Aktualisierungen deaktiviert werden.
- **Einstellungen** (Seiten Allgemein, Erscheinungsbild, Websuche, E-Mail, Kalender, Telegram, Modellparameter, Aktualisierungen, Hilfe und Info, im Menü links; F1 öffnet die Hilfe mit den wichtigsten Funktionen und Tastenkürzeln; Info enthält Versionen, Lizenz, Links und «Systeminformationen kopieren» für Fehlermeldungen): Serverliste, dunkles/helles/**System**-Thema (folgt KDE Plasma, auch live beim Wechsel), Schriftgröße, Streaming an/aus, Senden mit Enter, Uhrzeit in Nachrichten, Beispielfragen auf der Startseite (ausblendbar), Tray-Icon, Menge des Kontexts, der an das Modell gesendet wird, automatische Archivierung inaktiver Chats, Standard-Systemprompt, Ergebnisse der Websuche.
- **Einstellungen → «Modellparameter»**: separates Parameterprofil für jedes Modell (Temperatur, top_k, top_p, min_p, num_ctx, num_predict, Wiederholungs-/Präsenz-/Frequenz-Strafe, Seed, Stop-Sequenzen, mirostat, num_gpu, num_thread…). Nur die angehakten Parameter werden an Ollama gesendet: die anderen bleiben bei den Server-Standards. Jedes Profil kann **gespeichert** und mit einem Klick **auf die Standardwerte zurückgesetzt** werden. Das Kontextfenster, mit dem vor zu langen Anfragen gewarnt wird, ist immer ein echter Wert: num_ctx aus diesem Profil, der Wert aus dem Modelfile oder das Fenster, mit dem der Server das Modell geladen hat (zum Beispiel `OLLAMA_CONTEXT_LENGTH`), das OllaDesk nach der ersten Antwort liest und sich merkt. Der Hinweis nennt die Herkunft der Grenze und zählt auch die Definitionen der Werkzeuge mit; ist das Fenster nicht bekannt, erscheint er nicht. Lehnt Ollama eine Anfrage ab, die das Fenster überschreitet, sagt die Meldung das und rät, num_ctx zu erhöhen; eine Antwort, die ohne Text endet, bekommt einen Hinweis statt einer leeren Blase.
- Verbindungsstatus immer sichtbar (grün/rot) mit automatischer Neuprüfung alle 30 s.

## Voraussetzungen

- Python 3.10+ mit PySide6 (die AppImage enthält sie bereits)
- Ein laufender Ollama-Server (`ollama serve`) mit mindestens einem Modell

## Installation auf Arch Linux (AUR)

Das Paket [`olladesk`](https://aur.archlinux.org/packages/olladesk) ist auf AUR. Mit einem Helper:

```bash
yay -S olladesk
```

oder von Hand:

```bash
git clone https://aur.archlinux.org/olladesk.git && cd olladesk
curl -LO https://github.com/gradia64/OllaDesk/releases/latest/download/olladesk-release-key.asc
gpg --import olladesk-release-key.asc   # Fingerprint: siehe «Verifizierung der Signaturen»
makepkg -si
```

Ab 0.2.5 klont das PKGBUILD den Tag der Version von GitHub und makepkg prüft seine GPG-Signatur (`?signed` und `validpgpkeys` im PKGBUILD): fehlt der Release-Schlüssel in deinem Schlüsselbund oder ist sie eine Kopie vor dem 03.10.2026 ohne die neuen Unterschlüssel, stoppt der Build. Importiere sie (oder reimportiere) aus der Datei `olladesk-release-key.asc`, die jeder Release beiliegt (`gpg --import olladesk-release-key.asc`), nachdem du den Fingerprint geprüft hast. Das `prepare()` des PKGBUILD prüft außerdem, dass der Tag mit dem Tag-Unterschlüssel des Maintainers signiert ist und nicht mit dem der CI, der nur die Anhänge der Release signiert. Das PKGBUILD wird vom Rechner des Maintainers auf AUR veröffentlicht: der AUR-Schlüssel liegt nicht in der CI. Jede Release enthält auch das bereits gebaute Paket (`olladesk-<version>-1-any.pkg.tar.zst`, installierbar mit `sudo pacman -U`).

## AppImage (beliebige Distribution)

Ab 0.3.4 enthält jede Release `OllaDesk-<version>-x86_64.AppImage`: eine einzige Datei mit Python, Qt und den optionalen Abhängigkeiten (PDF, Schlüsselbund, QR-Code) darin, zum Herunterladen und Starten ohne Installation.

```bash
chmod +x OllaDesk-*-x86_64.AppImage
./OllaDesk-*-x86_64.AppImage
```

Vor dem Start prüfe die Signatur, wie bei den anderen Dateien (Abschnitt «Verifizierung der Signaturen»):

```bash
gpg --verify OllaDesk-0.3.4-x86_64.AppImage.sig OllaDesk-0.3.4-x86_64.AppImage
```

**Voraussetzungen.** 64-Bit-x86_64-System mit glibc 2.34 oder neuer: Debian 12, Ubuntu 22.04, Fedora 35, openSUSE Tumbleweed oder neuer (das ist das Minimum von PySide6). Vom System nutzt die AppImage nur Bibliotheken, die jeder Desktop schon hat: OpenGL/EGL, xkbcommon, xkbcommon-x11, fontconfig, D-Bus, GLib, Kerberos (`libgssapi_krb5`) und X11 oder Wayland. Zum Einhängen braucht sie FUSE (`fusermount3`, Paket `fuse3`); wo das fehlt, z. B. in einem Container, startet sie mit `./OllaDesk-*.AppImage --appimage-extract-and-run`. Ollama ist nicht enthalten: separat installieren.

**Menü und Icon.** So gestartet erscheint OllaDesk nicht im Menü und hat in der Anwendungsleiste ein generisches Icon. Zur Integration nutze [Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) oder [AppImageLauncher](https://github.com/TheAssassin/AppImageLauncher): sie kopieren die AppImage in einen festen Ordner und installieren Menüeintrag und Icon, das unter Plasma auch in der Leiste erscheint. Von Hand, aus dem Ordner, in dem du die AppImage aufbewahrst:

```bash
./OllaDesk-*-x86_64.AppImage --appimage-extract 'usr/share/*'   # nur usr/share, etwa 1 MB
sed "s|^Exec=.*|Exec=$PWD/$(ls OllaDesk-*-x86_64.AppImage)|" \
    squashfs-root/usr/share/applications/io.github.gradia64.OllaDesk.desktop \
    > ~/.local/share/applications/io.github.gradia64.OllaDesk.desktop
install -Dm644 squashfs-root/usr/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
rm -r squashfs-root
```

**Aktualisierungen.** Die AppImage aktualisiert sich nicht selbst: wenn eine neue Version erscheint, meldet OllaDesk das (Einstellungen → Aktualisierungen) und nennt die zu ladende Datei. Man ersetzt einfach die alte `.AppImage` durch die neue (mit Gear Lever oder AppImageLauncher, indem man die neue Datei öffnet). Bei der manuellen Integration steht der Dateiname im `.desktop`: nach der Aktualisierung die obigen Befehle wiederholen.

**Zu wissen.** Chats, Einstellungen und gekoppelte Geräte liegen in `~/.config/olladesk`, demselben Ordner wie beim `.deb` und beim AUR-Paket: beim Wechsel zur AppImage findest du alles wieder, aber öffne nicht zwei OllaDesk gleichzeitig. Der API-Schlüssel läuft über den Schlüsselbund via Secret Service (KWallet unter Plasma, GNOME Keyring anderswo). Nur x86_64: keine Builds für ARM.

## Flatpak (bis 0.5.2)

Die Releases bis 0.5.2 enthielten ein Flatpak-Bundle
(`OllaDesk-<version>.flatpak`). Ab 0.6 wird es nicht mehr gebaut, und OllaDesk
kommt nicht auf Flathub: Verwenden Sie die AppImage, das `.deb`, das `.rpm` oder das AUR-Paket.

Wenn Sie das Bundle installiert haben, liegen Chats und Einstellungen in
`~/.var/app/io.github.gradia64.OllaDesk/config/olladesk`. Um sie zu behalten,
installieren Sie zuerst ein anderes Paket, starten es einmal und schließen es,
kopieren dann den Ordner über den neuen (falls `~/.config/olladesk` schon
eigene Chats enthält, sichern Sie ihn vorher woanders) und entfernen das Flatpak:

```bash
flatpak kill io.github.gradia64.OllaDesk 2>/dev/null
mkdir -p ~/.config
cp -a ~/.var/app/io.github.gradia64.OllaDesk/config/olladesk ~/.config/
flatpak uninstall --user io.github.gradia64.OllaDesk
```

Gekoppelte Telefone kommen mit dem Ordner mit, und der API-Schlüssel liegt
bereits im Schlüsselbund des Systems. Eingefügte Bilder alter Chats werden
weiterhin aus dem Flatpak-Ordner gelesen: `flatpak uninstall` lässt ihn
bestehen, löschen Sie ihn nicht.

## Installation auf Fedora und openSUSE

Laden Sie `olladesk-<Version>-1.noarch.rpm` aus der neuesten
[Release auf GitHub](https://github.com/gradia64/OllaDesk/releases/latest)
herunter und installieren Sie es: Die Abhängigkeiten (Python 3.10+, PySide6
und das SVG-Plugin von Qt) kommen aus den Paketquellen der Distribution. Ein
einziges Paket für Fedora, openSUSE Tumbleweed und Leap 16; Leap 15.6 ist zu
alt (Python 3.6).

```bash
sudo dnf install ./olladesk-*-1.noarch.rpm                           # Fedora
sudo zypper install --allow-unsigned-rpm ./olladesk-*-1.noarch.rpm    # openSUSE
```

Das Paket enthält keine eigene Signatur, deshalb verlangt zypper
`--allow-unsigned-rpm`: Prüfen Sie die `.sig`-Datei wie weiter unten im
Abschnitt zu Debian beschrieben. Es installiert dieselben Dateien wie das
`.deb`; deinstallieren mit `sudo dnf remove olladesk` oder
`sudo zypper remove olladesk`.

Paket bauen und ausprobieren (benötigt git und docker):

```bash
scripts/build-rpm.sh        # erzeugt dist/olladesk-<Version>-1.noarch.rpm
scripts/test-rpm.sh         # installiert und startet es auf Fedora und openSUSE
```

## Installation auf Debian

### Aus dem .deb-Paket (empfohlen)

Lade `olladesk_<version>_all.deb` aus der letzten [Release auf GitHub](https://github.com/gradia64/OllaDesk/releases/latest) herunter und installiere es: apt löst die Abhängigkeiten von selbst auf (Python 3.10+ und die PySide6-Module von Qt core/gui/widgets/network):

```bash
sudo apt install ./olladesk_*_all.deb
```

Das Paket installiert den Launcher `/usr/bin/olladesk`, den Eintrag «OllaDesk» im Anwendungsmenü mit dem zugehörigen Icon, die Manpage und das Changelog; Deinstallation mit `sudo apt remove olladesk`.

### Verifizierung der Signaturen

Ab 0.2.3 hat jede Datei der Release eine abgetrennte GPG-Signatur (`.sig`), erstellt mit dem Release-Schlüssel des Projekts, veröffentlicht als `olladesk-release-key.asc` in der Release und in `packaging/` im Repository. Ab 0.2.5 signieren zwei Unterschlüssel desselben Schlüssels mit getrennten Rollen: einer die Git-Tags (nur der Maintainer), der andere die Anhänge (die CI). Der zu prüfende Fingerprint bleibt der des Hauptschlüssels:

```
gradia (OllaDesk release signing) <gradia@disroot.org>
ed25519  5B16 6C1B 4AD7 428C 74A0  7D5B A337 0987 A057 6694
```

Nach dem Import prüfe, dass der von gpg angezeigte Fingerprint übereinstimmt, dann:

```bash
gpg --import olladesk-release-key.asc
gpg --verify olladesk_0.3.4_all.deb.sig olladesk_0.3.4_all.deb
# oder alles auf einmal:
gpg --verify SHA256SUMS.sig SHA256SUMS && sha256sum -c --ignore-missing SHA256SUMS
```

Um das Paket aus den Quellen zu bauen (braucht `dpkg-deb`, vorhanden auf jedem Debian):

```bash
scripts/build-deb.sh        # erzeugt dist/olladesk_<version>_all.deb
```

### Aus den Quellen

Mit den Debian-Paketen:

```bash
sudo apt install python3-pyside6 qt6-svg-plugins
```

oder via pip (virtuelle Umgebung):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

dann aus dem Projektordner starten:

```bash
python3 main.py
# oder
python3 -m olladesk
```

### Als Python-Paket (pipx/pip)

```bash
pipx install .            # oder: pip install --user .
olladesk                  # von pyproject.toml erzeugter Entry Point
```

Im `.desktop` kann man dann `Exec=olladesk` statt des absoluten Pfads verwenden.

### Integration mit KDE Plasma (Anwendungsmenü)

```bash
cp io.github.gradia64.OllaDesk.desktop ~/.local/share/applications/
install -Dm644 olladesk/assets/olladesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
update-desktop-database ~/.local/share/applications
```

Das `.desktop` verwendet `Exec=olladesk` (der mit `pipx`/`pip` installierte Entry Point) und `Icon=io.github.gradia64.OllaDesk` (das oben in das `hicolor`-Thema kopierte Icon). Startet man die App aus den Quellen ohne Installation, ersetze `Exec=` durch `python3 /pfad/zu/OllaDesk/main.py`.

Bis 0.3.3 hießen die Dateien `olladesk.desktop` und `olladesk.svg`: hatte man sie von Hand kopiert, lösche sie, um OllaDesk nicht zweimal im Menü zu haben.

## Tastenkürzel

| Tastenkürzel | Aktion |
|--------------|--------|
| `Ctrl+N` | Neues Gespräch |
| `Ctrl+B` | Seitenleiste anzeigen/ausblenden |
| `Ctrl+K` | Unterhaltungen durchsuchen |
| `Ctrl+M` | Modellverwaltung (Download/Entfernung) |
| `Ctrl+T` | Geplante Aufgaben |
| `Ctrl+D` | Web-Companion (Telefon und Tablet) |
| `Ctrl+,` | Einstellungen öffnen |
| `F1` | Hilfe: wichtigste Funktionen und Tastenkürzel |
| `Enter` | Nachricht senden (aktivierbar) |
| `Ctrl+Enter` | Nachricht senden (immer) |
| `Shift+Enter` | Zeilenumbruch |

## Modellparameter

Im Reiter «Modellparameter» hat jede Zeile ein Anpassungskästchen: **nur die angehakten Parameter** werden in die Option `options` der Anfrage an `/api/chat` aufgenommen; die anderen bleiben bei den Ollama-Standards, sodass «Standardwerte wiederherstellen» gleichbedeutend damit ist, keine Anpassung mehr zu senden.

Die Profile werden pro Modell in `~/.config/olladesk/model_params.json` gespeichert und automatisch auf das im Chat ausgewählte Modell angewendet.

## Konfigurationsdateien

Alles wird in `$XDG_CONFIG_HOME/olladesk` (standardmäßig `~/.config/olladesk`) gespeichert. Existiert eine Konfiguration des alten Namens (`~/.config/ollama-gui`), wird sie beim ersten Start automatisch migriert:

| Pfad | Inhalt |
|------|--------|
| `settings.json` | Einstellungen der GUI (der API-Schlüssel und das E-Mail-Passwort wandern, falls verfügbar, in den KDE-Schlüsselbund) |
| `model_params.json` | Parameterprofile pro Modell |
| `chats/index.json` | Index der Gespräche (nur Metadaten) |
| `olladesk.lock` | Leere Datei, die verhindert, dass zwei Kopien denselben Ordner benutzen; sie kann dort bleiben |
| `projects.json` | Projekte (ID, Name und Einstellungen); zu welchem Projekt ein Chat gehört, steht in der Datei des Chats |
| `schedules.json` | Geplante Aufgaben mit dem Ergebnis der letzten Ausführung; die Antworten stehen in ihren Chats |
| `chats/<id>.json` | Ein Gespräch pro Datei: das Speichern einer Nachricht schreibt das Archiv nicht neu |
| `attachments/` | Aus der Zwischenablage eingefügte Bilder (privater Ordner, Berechtigungen 700) |

Die alte monolithische `chats.json` wird beim ersten Start automatisch migriert (als `chats.json.bak` belassen). Anhänge werden per Pfad referenziert und ihr Text wird nur im Zug, in dem sie gesendet werden, an den Kontext angehängt.

## Tests

Offscreen-Smoke-Test (startet die GUI, chattet wirklich mit Ollama, speichert/wiederherstellt Parameter und speichert Screenshots in `/tmp/olladesk_shots`):

```bash
python3 tests/gui_smoke.py      # Grundfunktionen
python3 tests/gui_features.py   # Anhänge, Websuche, Modelle, Aktualisierungen
python3 tests/gui_errors.py     # Fehlerpfade (Server offline)
python3 tests/unit_test.py      # Unit-Tests der reinen Funktionen (ohne Netz)
python3 tests/repro_qthread_crash.py  # Schließen von Dialogen mit blockierten Workern (ohne Netz)
python3 tests/release_tools_test.py   # Release-Skripte: Signatur von Tags und Anhängen (ohne Netz)
```

Die Skripte `gui_*.py` sind End-to-End-Prüfungen (benötigen Ollama und für die Websuche das Netz). `pytest` sammelt nur `tests/unit_test.py`; die anderen netzfreien Skripte (`release_tools_test.py`, `engine_test.py`, die Companion-Tests und `sync_test.py`) haben ihren eigenen Runner und werden mit `python3` ausgeführt (`tests/conftest.py`). Die Testkonfiguration lebt bei jedem Lauf in einem neuen temporären Ordner.

```bash
python3 tests/offline_app_update.py   # Aktualisierungsprüfung mit gefälschtem GitHub (ohne Netz)
python3 tests/engine_test.py          # Chat-Engine mit gefälschtem Ollama (ohne Netz)
python3 tests/task_runner_test.py     # geplante Aufgaben mit gefälschtem Ollama (ohne Netz)
python3 tests/task_report_test.py     # Aufgabenbericht mit gefälschtem Telegram (ohne Netz)
python3 tests/companion_test.py       # Web-Companion: Server, Kopplung, Lesen (ohne Netz)
python3 tests/companion_send_test.py  # Web-Companion: Senden und SSE-Streaming (ohne Netz)
python3 tests/sync_test.py            # Live-Synchronisation Telefon-PC (ohne Netz)
python3 tests/companion_models_test.py  # Web-Companion: Modelle herunterladen und löschen (ohne Netz)
```

Die CI (`.github/workflows/release.yml`) führt Unit-Tests und Offline-Tests bei jedem Push und Pull Request aus; bei Tags `v*` baut sie Tarball, `.deb`, `.rpm`, AppImage und Arch-Paket, signiert sie und veröffentlicht die GitHub-Release (AUR veröffentlicht der Maintainer mit `scripts/aur-release.sh`). Die AppImage wird mit `packaging/appimage/smoke-test.sh` getestet, das die Offline-Tests mit ihrem Python ausführt. Details für Veröffentlichende: [packaging/README.md](packaging/README.md).

Zum Lesen von PDFs als Anhänge:

```bash
pip install pypdf    # oder: sudo apt install python3-pypdf
```

## Projektstruktur

```
main.py                     Einstiegspunkt
olladesk/
  app.py                    Start der Anwendung
  config.py                 Persistenz (Einstellungen, Parameter, Chat) + Migration
  theme.py                  dunkle/helle/System-Themen (Fusion + QSS)
  md.py                     Markdown → HTML (Subset von Qt Rich Text)
  i18n.py                   Übersetzungen der Oberfläche (Kataloge in locale/*.po)
  icons.py                  Lucide-Icons (SVG in assets/icons, ISC-Lizenz)
  context.py                Anhänge: Text/PDF/Bilder als Kontext
  office.py                 Text aus .docx/.doc/.xlsx/.xls/.odt/.ods
  web_search.py             Websuche (DuckDuckGo/Ollama Cloud/SearXNG) + Worker, Werkzeuge web_search und fetch_page
  servers.py                Server für die Verbindung: Liste, Auswahl, Standardmodell
  updater.py                Ollama-Aktualisierungen (GitHub-Release + pkexec)
  app_update.py             OllaDesk-Aktualisierungen (nur Prüfung und Hinweis)
  ollama_client.py          Ollama-API-Client (stdlib) + Worker QThread
  net.py                    HTTP-Anfragen mit mindestens TLS 1.2 (Ollama, Suchen, Updates)
  single_instance.py        nur eine Kopie: ein zweiter Start zeigt das offene Fenster
  netinfo.py                lokale Netzwerkadressen (für den Web-Companion)
  engine.py                 Chat-Engine: Gespräche, Generierung, Speicherung
  tools.py                  Werkzeuge für das Modell: Register, Aufrufe, Ausführung
  file_tools.py             Lesewerkzeuge für die an den Chat angehängten Ordner und Dateien
  write_tools.py            Schreibwerkzeuge: Bestätigung mit Diff, Kopien zum Rückgängigmachen
  command_tools.py          run_command: Shell-Befehle mit Bestätigung, Stop und Zeitlimit
  mail.py                   IMAP-E-Mail: Lesen (EXAMINE, BODY.PEEK) und Entwürfe (APPEND), Gmail
  mail_jobs.py              Aufträge über viele E-Mails: Liste, Gruppen, Zählung und Summen
  mail_tools.py             Werkzeuge search_mail, read_mail, read_mail_attachment, list_mail_folders, mark_mail_read und save_mail_draft
  calendar_dav.py           CalDAV-Kalender: Termine lesen, anlegen und löschen (nur Standardbibliothek)
  autostart.py              Start bei der Anmeldung: Datei in ~/.config/autostart
  calendar_account.py       Kalenderkonten: Vorlagen, Passwort im Schlüsselbund, erklärte Fehler
  calendar_tools.py         Werkzeuge list_events, add_event und delete_event (jedes Eintragen und Löschen vom Benutzer bestätigt)
  mail_account.py           Konto aus den Einstellungen, Vorlagen, erklärte Fehler
  document.py               Dokumente (.pdf, .docx, .odt) aus Markdown für write_document
  export.py                 einen Chat als .md, .pdf, .docx oder .odt exportieren
  schedule.py               Zeiten geplanter Aufgaben: nächste Ausführung, verpasste Zeiten, Datei
  task_checks.py            sucht Beträge und Daten der Zeilen in den gelesenen Texten
  task_mails.py             E-Mails, die eine Aufgabe schon bearbeitet hat
  desktop_notify.py         Desktop-Benachrichtigungen, mit dem Klick
  task_report.py            Telegram-Bericht der Aufgaben
  task_runner.py            führt geplante Aufgaben aus
  task_text.py              Zeiten, nächste Ausführung und Ergebnis in Worten
  task_writes.py            was eine Aufgabe schreiben darf und was sie geschrieben hat
  telegram.py               Senden an Telegram und was vorher verdeckt wird
  spreadsheet.py            Tabellendateien (.xlsx, .ods) für write_spreadsheet, nur Standardbibliothek
  payments.py               PayPal-Zahlungen, ihrer Rechnung zugeordnet
  sheet_edit.py             neue Zeilen und korrigierte Zellen in einer .xlsx (edit_spreadsheet)
  workers.py                Register der aktiven und zu beendenden QThread-Worker
  companion.py              Web-Companion: HTTP-Server im LAN und Kopplung
  web/                      mobile Seite des Companions (HTML, CSS, JS, Manifest und Icons)
  assets/icons/             Lucide-Icons (SVG, ISC-Lizenz)
  main_window.py            Hauptfenster, Client der Chat-Engine
  widgets/
    about.py                Info-Seite (Versionen, Lizenz, Systeminfo kopieren)
    chat_area.py            Nachrichtenbereich + Eingabe (Anhänge, Websuche)
    mail_account_dialog.py  Dialog eines E-Mail-Kontos (Formular, Test)
    project_dialog.py       Fenster der Projekteinstellungen (Ordner, Modell, Anweisungen)
    access_fields.py        gemeinsame Felder von Projekten und Aufgaben (Ordner, Modell, Postfach)
    task_dialog.py          Fenster der geplanten Aufgaben
    export_dialog.py        Dialog zum Exportieren einer Unterhaltung
    calendar_settings.py    Einstellungen → Kalender: Kontenliste und Verbindungstest
    message.py              Nachrichten-Bubbles
    sidebar.py              Gesprächsliste
    model_params.py         Definitionen und Editor der Parameter
    steppers.py             numerische Felder mit runden −/+-Schaltflächen
    model_manager.py        Dialog zum Herunterladen/Löschen von Modellen
    ollama_update.py        Ollama-Aktualisierung (Einstellungen und Statusanzeige)
    server_settings.py      Einstellungen → Allgemein: Serverliste und Dialog für einen
    telegram_settings.py    Einstellungen → Telegram: Bot und Testnachricht
    settings_dialog.py      Einstellungsfenster (2 Reiter + Aktualisierungen)
    companion_dialog.py     Companion-Fenster: Dienst, Kopplung, Geräte
tests/gui_smoke.py          automatischer Offscreen-Test (Basis)
tests/gui_features.py       automatischer Offscreen-Test (zusätzliche Funktionen)
tests/gui_errors.py         Test der Fehlerpfade (offline)
tests/unit_test.py          Unit-Tests der reinen Funktionen
tests/repro_qthread_crash.py Regression: zerstörte Dialoge mit blockierten Workern
tests/offline_app_update.py Aktualisierungsprüfung von OllaDesk (gefälschtes GitHub)
tests/engine_test.py        Chat-Engine (gefälschtes Ollama)
tests/task_runner_test.py   geplante Aufgaben (gefälschtes Ollama)
tests/task_report_test.py   Telegram-Bericht (gefälschtes Telegram)
tests/companion_test.py     Web-Companion (Server, Kopplung, Lesen)
tests/companion_send_test.py Web-Companion (Senden, SSE-Streaming, Stop)
tests/sync_test.py          Live-Synchronisation Telefon-PC
tests/companion_models_test.py Web-Companion (Modelle herunterladen und löschen)
tests/fake_ollama.py        gefälschter Ollama-Server für Offline-Tests
tests/companion_client.py   HTTP/SSE-Client für die Companion-Tests
tests/release_tools_test.py Release-Skripte (Schlüssel und temporäre Repositorys)
io.github.gradia64.OllaDesk.desktop  Eintrag für das Anwendungsmenü (App-ID)
io.github.gradia64.OllaDesk.metainfo.xml  AppStream-Metadaten (Softwarezentren)
packaging/                  gemeinsame Dateien für .deb/Arch, rpm-Spec, PKGBUILD-Vorlage, AppImage, Release-Schlüssel
scripts/                    Build (.deb, .rpm, AppImage, Quellen, Arch), Signatur, AUR-Veröffentlichung,
                            Web-Icons, Screenshots (docs/screenshots/, für AppStream),
                            i18n (Aktualisierung/Prüfung der gettext-Kataloge)
```

## Lizenz

Dieses Projekt wird unter der **GNU General Public License v3.0** veröffentlicht: siehe die Datei [LICENSE](LICENSE).
