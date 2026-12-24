# Gottesdienste per RSS – Mistelfeld, Klosterlangheim, Vierzehnheiligen

Drei unabhängige RSS-2.0-Feeds aus den offiziellen Online-Gottesdienstordnungen, gedacht für das FRITZ!Fon C6. Kostenloser Betrieb mit einem öffentlichen GitHub-Repository und GitHub Pages; kein Server, kein API-Key, keine regelmäßige Terminpflege.

## 1. Schnellinstallation unter Windows

ZIP vollständig entpacken, einschließlich `.github`. Git und GitHub CLI installieren, falls noch nicht vorhanden:

```powershell
winget install --id Git.Git -e
winget install --id GitHub.cli -e
```

Danach ein neues PowerShell-Fenster im entpackten Projektordner öffnen:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Publish-GitHub.ps1
```

Das Skript meldet dich bei Bedarf interaktiv bei GitHub an, bittet vor der öffentlichen Veröffentlichung um Bestätigung, legt ein **neues** Repository `gottesdienste-rss` an, lädt den Code hoch, aktiviert Pages mit GitHub Actions und startet den Workflow. Es braucht keinen persönlichen Zugriffstoken in den Dateien. Das Skript setzt keine globale Git-Identität. Der Name kann mit `-Repository anderer-name` angepasst werden. Eine bereits vorhandene Repository-Kopie wird nicht überschrieben.

Sind GitHub Actions aufgrund von Kontoregeln eingeschränkt oder schlägt die Pages-Aktivierung fehl, verwende Abschnitt 2. Die Veröffentlichung kann einige Minuten dauern. Prüfe den ersten Lauf im Reiter **Actions** und anschließend die drei XML-Adressen im Browser. Das Skript selbst ist vorbereitet, aber wurde nicht gegen ein GitHub-Konto ausgeführt.

## 2. Alternative manuelle Veröffentlichung

1. Bei https://github.com/new ein **öffentliches, leeres** Repository `gottesdienste-rss` erstellen. Kein automatisch erzeugtes README nötig. Im entpackten Ordner die Projektdateien inklusive `.github/workflows/feeds.yml` hochladen, am einfachsten mit Git:
   ```powershell
   git init -b main
   git add .github .gitignore feeds.py requirements.txt tests state/.gitkeep README.md Publish-GitHub.ps1
   git commit -m "Initiales Gottesdienst-RSS-Projekt"
   git remote add origin https://github.com/DEIN-BENUTZERNAME/gottesdienste-rss.git
   git push -u origin main
   ```
   Bei Bedarf vorher die Git-Identität setzen und dich beim Push authentifizieren. `site/` ist nur eine lokale Live-Vorschau und soll nicht eingecheckt werden.
2. Repository → **Settings → Pages → Build and deployment → Source: GitHub Actions**. Nicht `Deploy from a branch` wählen.
3. Repository → **Actions → Gottesdienste aktualisieren → Run workflow → main**. Falls Actions deaktiviert sind, aktivieren. Wenn GitHub wegen einer Kontorichtlinie das Schreiben durch Actions blockiert, unter Settings → Actions → General die Berechtigungen prüfen; der Workflow fordert explizit `contents: write`, `pages: write` und `id-token: write` an. Keine Branch-Schutzregel einrichten, die den Cache-Commit des Bots verhindert (oder Workflow entsprechend anpassen).
4. Warten, bis der erste Workflow erfolgreich durchgelaufen ist. Die Pages-URL steht im Deploy-Schritt oder unter Settings → Pages.

## 3. RSS-Adressen

Nach erfolgreicher Veröffentlichung (Platzhalter durch den tatsächlich verwendeten Benutzernamen ersetzen):

| Ort | Adresse |
|---|---|
| Mistelfeld | `https://DEIN-BENUTZERNAME.github.io/gottesdienste-rss/mistelfeld.xml` |
| Klosterlangheim | `https://DEIN-BENUTZERNAME.github.io/gottesdienste-rss/klosterlangheim.xml` |
| Vierzehnheiligen | `https://DEIN-BENUTZERNAME.github.io/gottesdienste-rss/vierzehnheiligen.xml` |

Die Startseite `https://DEIN-BENUTZERNAME.github.io/gottesdienste-rss/` enthält alle drei Feed-Links, Terminlisten und den Datenstand. `status.json` enthält maschinenlesbare Abrufstatus und Terminanzahlen. Wenn bereits eine eigene GitHub-Pages-Domain besteht, die tatsächliche Pages-URL aus den Einstellungen verwenden.

## 4. FRITZ!Box 7490 / FRITZ!Fon C6

1. `http://fritz.box` öffnen und anmelden.
2. Je nach FRITZ!OS: **Telefonie → Telefoniegeräte → RSS-Nachrichten** oder **DECT → Internetdienste → RSS-Nachrichten** aufrufen.
3. **Anderer RSS-Feed** wählen und jeweils den Namen (z. B. „Mistelfeld“) und die vollständige HTTPS-Adresse eintragen. Dreimal wiederholen.
4. Das C6 auswählen, Aktualisierungsintervall festlegen (z. B. 6 Stunden, sofern angeboten), speichern. Benachrichtigungs-LED nach Wunsch aktivieren oder ausschalten.
5. Am C6: Menü → Internetdienste → RSS-Nachrichten → gewünschten Ort wählen. Alternativ die Taste 0 lange drücken.
6. Sichtprüfung: Sind Umlaute, Datum/Uhrzeit und die nächsten Termine lesbar? Der physische C6-Test ist noch offen. Das Feed-Format ist bewusst schlicht: RSS 2.0, UTF-8, Kurz-Titel, Klartextbeschreibung und stabile GUID; keine Medien, keine eingebetteten HTML-Elemente. `pubDate` wird bewusst nicht als zukünftiges Veranstaltungsdatum missbraucht. Manche RSS-Reader können Sortierung und Anzahl angezeigter Meldungen begrenzen; das tatsächliche C6-Verhalten prüfen.

Offizielle Anleitung: https://fritz.com/apps/knowledge-base/fritz-fon-m2/305_RSS-Nachrichten-am-FRITZ-Fon-empfangen (gilt laut Hersteller auch für C6).

## 5. Funktionsweise und Regeln

- Quellen: https://pfarrei-lichtenfels.de/gottesdienste/Gottesdienstordnung/ und https://vierzehnheiligen.de/gottesdienste/aktuelle-gottesdienstordnung/ .
- Server-seitig gerenderte OpenCms-Listen. Der Parser verwendet die tatsächlichen Orts-, Titel-, Uhrzeit- und Datumsfelder und folgt der Seitennummerierung bis zum Ende bzw. bis außerhalb des Zeitfensters. Keine erfundenen Termine und kein automatisches Wiederholen regulärer Gottesdienstzeiten.
- Exakte Ortszuordnung: Mistelfeld St. Andreas, Klosterlangheim St. Michael, Basilika Vierzehnheiligen. Andere Orte werden nicht veröffentlicht oder zwischengespeichert.
- 14 Kalendertage einschließlich heute, jeweils in Europe/Berlin; bereits begonnene/vergangene Termine entfallen beim nächsten Abruf. Chronologisch; quellspezifische Details stehen im Klartext. Titel enthalten den lokalen Wochentag, das Datum und die Uhrzeit. Reine Konzerte/Orgelkonzerte und die ausdrücklich als „Weihnachtliche Klänge“ gelistete Vorveranstaltung werden ausgeschlossen; liturgische Feiern mit Musik bleiben enthalten.
- Wenn die Quelle weniger als 14 Tage veröffentlicht, werden nur die vorhandenen Termine gezeigt. Eine leere, erfolgreich gelesene Ortsliste bedeutet nicht, dass garantiert kein Gottesdienst stattfindet.
- Workflow-Cron `17 */6 * * *`: 00:17, 06:17, 12:17, 18:17 UTC; in Deutschland im Winter 01:17/07:17/13:17/19:17, im Sommer 02:17/08:17/14:17/20:17. GitHub kann geplante Läufe verzögern oder in Ausnahmefällen auslassen. FRITZ!Box-Abrufintervall unabhängig.
- Bei einer unerreichbaren oder strukturell veränderten Quelle drei HTTP-Versuche bei Abruffehlern; bei unvollständiger/fehlerhafter Pagination wird kein Teilbestand als gültig übernommen. Je Quelle wird der letzte vollständige Datenstand in `state/` gesichert. Andere Quellen bleiben unabhängig. Aus dem Cache werden nur noch zukünftige Termine im 14-Tage-Fenster ausgegeben; Warnung im Feed und auf der Übersichtsseite. Bei der allerersten Störung ohne Cache wird ein leerer Feed mit Warnung erzeugt. Der Workflow zeigt nach dem gekennzeichneten Deployment einen Fehler, damit GitHub über die Störung informieren kann.
- Die regelmäßigen Cache-Commits halten das Repository aktiv; GitHub kann dennoch Zeitpläne bei 60 Tagen ohne Repository-Aktivität deaktivieren. Kontoeinstellungen, Quellenänderungen, mögliche Website-Zugriffsbeschränkungen und GitHub-Änderungen bleiben Wartungsrisiken. Bei längerer Unterbrechung „Run workflow“ bzw. „Enable workflow“ nutzen. Dokumentation: https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows .
- Die Feeds spiegeln öffentliche Termindaten wider und sind nicht offiziell von den Kirchen betrieben. Keine personenbezogenen Intentionen oder sonstige zusätzlichen Veranstaltungsdetails werden aus Detailseiten abgefragt. Für öffentliche Veröffentlichung gelten die Nutzungsbedingungen der Quellen; Termine ohne Gewähr, Änderungen der offiziellen Ordnung haben Vorrang. GitHub Pages ist für öffentliche Repositories im kostenlosen GitHub-Tarif verfügbar.

## 6. Lokale Tests und Vorschau (Python 3.12)

```powershell
py -3.12 -m pip install -r requirements.txt
py -3.12 -m unittest discover -s tests -v
py -3.12 feeds.py
py -3.12 -m http.server 8000 --directory site
```

Vorschau dann unter http://localhost:8000/ . Lokale HTTP-Adresse nicht als dauerhafte FRITZ!Box-Adresse verwenden. `site/` enthält die erzeugten Dateien und wird für Git ignoriert; `state/` enthält den automatisch gepflegten Cache.

Die automatisierten Tests decken Pagination, Ortsfilter, Sortierung/Zeitfenster über Jahreswechsel, Sommerzeit, Ausschluss von Konzerten, RSS-XML und UTF-8, Sonderzeichen, GUID-Stabilität, Fehler beim Abruf einer Folgeseite, Cache-Fallback und initialen Totalausfall ab. Alle acht Tests müssen beim Workflow laufen, bevor veröffentlicht wird. Ein Live-Test gegen die offiziellen Quellen wurde am 24.12.2026 durchgeführt. GitHub-Workflow und Hardware-Test können erst nach Veröffentlichung auf deinem Konto abschließend geprüft werden.
