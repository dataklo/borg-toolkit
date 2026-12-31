# Borg Toolkit auf einer frischen VM

Am einfachsten auf Debian 12/13 oder Ubuntu 24.04 mit systemd, Borg 1.2–1.x und einem eigenen Admin-Zugang. Alle Schritte beginnen auf einem leeren System. Du brauchst weder die alte VM noch deren Konfiguration.

## 1. Toolkit installieren

Übertrage das geprüfte Paket auf die neue VM. Lege auch die zugehörige Datei `borg-toolkit-v2-rc3.tar.gz.sha256` daneben. Starte im Verzeichnis beider Dateien und fahre nur bei gültiger Prüfsumme fort. Der Zielordner `/opt/borg-toolkit` soll noch nicht existieren. Prüfe vorher mit `systemctl list-timers --all`, ob generische Unit-Namen wie `backup.timer` schon belegt sind.

```bash
sha256sum --check borg-toolkit-v2-rc3.tar.gz.sha256
sudo mkdir -p /opt
sudo tar -xzf borg-toolkit-v2-rc3.tar.gz --no-same-owner -C /opt
cd /opt/borg-toolkit
sudo ./install.sh
sudo ./install-web.sh
sudo systemctl status borg-web.service borg-toolkit-runner.socket --no-pager
sudo cat /etc/borg-toolkit/web.password
```

Der Installer fragt optional nach Telegram, ntfy und einer NFS-Quelle. Überspringe die Felder bei Bedarf mit Enter. Bei einer frischen Installation erzeugt er automatisch eine zufällige Borg-Passphrase in `/etc/borg-toolkit/env`. Sichere den Wert von `BORG_PASSPHRASE` **vor der ersten Sicherung** im Passwortmanager und zusätzlich unabhängig vom Server. Das Webpasswort ist separat. Keine der beiden Angaben gehört in Screenshots oder Tickets.

Öffne auf deinem eigenen Rechner einen Tunnel. Ersetze den Benutzernamen und den Hostnamen.

```bash
ssh -N -L 127.0.0.1:8787:127.0.0.1:8787 admin@backup-server
```

Öffne `http://127.0.0.1:8787` und melde dich mit `borg` und dem Webpasswort an. Der Tunnel muss geöffnet bleiben. Gib Port 8787 nicht im Netz frei.

## 2. Quellen und Standorte

1. Öffne **Standorte → Quelle einrichten**. Wähle den Quelltyp und kopiere die generierten Befehle auf die VM. Ein lokaler Quellpfad bezieht sich auf den Backup-Server. Bei SMB die Zugangsdaten ausschließlich auf dem Server hinterlegen. Ein erster Systemcheck ohne freigegebene Ziele meldet noch einen Fehler.
2. Wähle **Standort anlegen** und gib dem Ziel eine kurze, eindeutige Kennung wie `archiv-finnland`. Nutze für jedes Ziel ein eigenes leeres Repository außerhalb der Quellverzeichnisse. Prüfe bei externen Datenträgern, dass der richtige Datenträger dauerhaft am vorgesehenen Pfad eingebunden ist.
3. Lege Profil, Quellen und ggf. Anbieterquote fest. Eine leere Quellenauswahl bedeutet alle konfigurierten Quellen einschließlich später hinzugefügter. Ein gesetztes Häkchen bei „Räumlich getrennte Kopie“ ist deine eigene Angabe. Die Übersicht unter den Zielen zeigt pro Quelle die Zuordnungen und erfolgreichen Sicherungen. Verwende für SMB-Quellen und SMB-Ziele getrennte Freigaben.
4. Kopiere den Freigabebefehl der Standortkarte und führe ihn auf dem Server aus. Kontrolliere die Adresse und bestätige mit der Kennung. Bei SSH den angezeigten öffentlichen Schlüssel beim Hoster hinterlegen und den Hostschlüssel vor der ersten Verbindung prüfen. Anbieternamen, Port, Pfad und SSH-Benutzer der Anleitung des Hosters entnehmen. Bei SMB zuerst `sudo /opt/borg-toolkit/bin/smb-credentials.sh KENNUNG` ausführen. Die Datei `/etc/borg-toolkit/creds/KENNUNG.cred` erhält Modus 600. Verwende getrennte Kennungen für Quelle und Ziel.
5. Lege den exportierten Repo-Schlüssel aus `/var/lib/borg-toolkit/keys/KENNUNG.key` sicher außerhalb der VM ab. Wiederhole die Schritte für jedes Ziel und aktualisiere die Übersicht.

Beispiel für eine lokale Quelle und die Freigabe eines bereits im Browser angelegten Standorts

```bash
sudo /opt/borg-toolkit/bin/sourcectl.sh add-local dokumente /srv/dokumente
sudo /opt/borg-toolkit/bin/activate.sh archiv-finnland
```

Neue Zieladressen erfordern diese einmalige Freigabe, damit ein Zugriff auf das Dashboard allein keine Sicherungen auf einen fremden Server umleiten kann. Der Webdienst hat keinen Zugriff auf die Borg-Passphrase oder die privaten SSH-Schlüssel. Profile sind danach im Browser veränderbar. Zum Wechsel der Zieladresse einen neuen Standort anlegen und den alten pausieren.

## 3. Ein Beispiel für mehrere Kopien

| Ziel | Zeitplan in Serverzeit | Kompression | Aufbewahrung |
|---|---|---|---|
| Separates lokales Laufwerk | täglich 02:30 | LZ4 oder Zstd 3 | zunächst alle |
| Räumlich getrennter Borg-Host | Samstag 02:30 | Zstd 6 | zunächst alle |
| Teurer Archivspeicher | am 1. jedes Monats 02:30 | Zstd 19 | nach Restore-Test z. B. 12 Archive |
| Zusätzliches getrenntes Medium | manuell, danach aushängen und trennen | Zstd 3 | je nach Kapazität |

Ein Monatsziel allein kann bei Verlust des Servers fast einen Monat Änderungen kosten. Für besonders wichtige Quellen ist eine häufigere externe Kopie sinnvoll. 3-2-1 umfasst die Originaldaten, zwei unabhängige Kopien, zwei Medientypen und mindestens einen externen Standort. Eine zusätzliche Offline- oder unveränderliche Kopie und getestete Restores schützen auch bei kompromittierter VM. Erzwinge Unveränderlichkeit beim Hoster. Die Option „Nur anhängen“ allein reicht dafür nicht.

Borg dedupliziert automatisch innerhalb jedes Repositorys. Beginne mit **Standard**. Kleinere Blöcke können sich bei vielen kleinen Änderungen in großen Dateien lohnen. Sie benötigen mehr RAM und Metadaten. Ein Wechsel kann vorübergehend mehr Platz belegen. Zstd 19 wirkt auf neue Blöcke und braucht viel CPU. Vergleiche unter **Verlauf** die neu gespeicherten Bytes und die Laufzeiten. Fotos, Videos und andere schon komprimierte Daten profitieren oft nur wenig.

## 4. Prüfen und einschalten

1. **Systemcheck → Quellen und Ziele → Jetzt prüfen**. Behebe alle Fehler, auch doppelte Borg-IDs.
2. **Einstellungen**. Beginne mit zwei parallelen Jobs und wähle „5 Min. Abstand und 90 % einsetzen“. Speichere. Ein SSH-Upload-Limit von 0 lässt die Bandbreite frei.
3. **Übersicht → Backup starten → Alle aktiven Ziele**. Ein manueller Weblauf bereinigt keine Archive. Prüfe im Verlauf, ob jedes erwartete Ziel erfolgreich war.
4. **Restore**. Wähle Standort und Archiv, suche nach einer bekannten Datei oder öffne den Ordner und wähle die Datei aus. Starte erst den Probelauf und dann die echte Wiederherstellung. Vergleiche das Ergebnis unter dem angezeigten Serverpfad mit dem Original, z. B. mit `sudo cmp /srv/dokumente/test.txt /var/lib/borg-toolkit/restores/AUFTRAGS-ID/srv/dokumente/test.txt`. Wiederhole das für weitere Ziele.
5. **Speicher → Speicher messen**. Hinterlege nicht erkannte Quoten unter **Kapazität einstellen**. Prüfe unter **Standorte → Bearbeiten → Aufbewahrung** die Löschvorschau vor dem Speichern. Lass zunächst alle fünf Werte auf 0, damit alle Archive erhalten bleiben.
6. **Standorte → Timer aktivieren**. Damit laufen Zeitplan, Healthcheck, Kapazitätsmessung, Überwachung und die von dir aktivierten Restore-Tests. Der Timer prüft jede Minute die Fälligkeit. Ein verpasster Termin kann sofort nachgeholt werden. Die separaten Timer für Integrität und Restore-Test sind optional. Sie kontaktieren alle Repositories. Plane die Prüfungen außerhalb der Sicherungsfenster.
7. Teste Benachrichtigungen. Prüfe nach dem ersten automatischen Lauf erneut den Verlauf. Bewahre das Notfallarchiv und die Passphrase außerhalb des Servers auf.

## 5. Laufender Betrieb

- **Standorte → Bearbeiten**. Wähle je Ziel, ob ein überlappender Termin übersprungen oder einmal nachgeholt wird. Beginne mit fünf Minuten Checkpoint-Abstand und drei weiteren Versuchen im Abstand von fünf Minuten. Bei einem abgebrochenen Lauf durchsucht Borg die Quellen erneut und verwendet bereits gespeicherte Blöcke weiter.
- **Zeitplan** bietet auch stündliche Läufe und mehrere Wochentage an. Für einen Wochenendplan unter „Wochentage“ Sa und So anklicken. Unter **Quellen** lassen sich je Ziel einzelne Muster wie `*.tmp` oder `Cache` ausschließen.
- **Schutz & Tests** meldet weniger als eine Datei oder einen Rückgang der Dateizahl um mindestens 50 % gegenüber dem letzten Erfolg als Fehler. Alle Archive bleiben bei diesem Lauf erhalten. Die Grenzen sind je Ziel einstellbar. Bei einem unerwarteten Rückgang zuerst Freigaben, Filter und Quelldaten prüfen. Ein neues Repository mit eigener Kennung anlegen, wenn sich der Speicher absichtlich ändert.
- **Schutz & Tests → Automatischer Restore-Test**. Aktiviere eine Stichprobe beispielsweise alle sieben Tage. Für das Monatsarchiv bietet sich der vollständige Lesetest mit Stichprobe und Abstand 0 an. Dann wird das letzte erfolgreiche Archiv anhand seiner ID geprüft. Bei großen Medien das Dateilimit anpassen. Eine Stichprobe stellt eine nicht leere reguläre Datei auf der VM wieder her und vergleicht Größe und SHA-256. Sie wird anschließend automatisch entfernt.
- **Systemcheck → Jetzt messen**. Prüfe jede Quelle und jedes Ziel. „Verbindung erkannt“ während laufender Jobs bestätigt nur den Zugriff auf den Speicher oder den SSH-Port. Sobald der Server frei ist, lässt sich die normale Borg-Prüfung erneut starten. Nutze **Restore testen** für eine sofortige Stichprobe.
- **Einstellungen**. Das Intervall für die Endpunktprüfung beträgt zunächst 15 Minuten, die Toolkit-Versionsprüfung läuft täglich. Die automatische APT-Prüfung ist zunächst aus. Bei Bedarf die Werte ändern oder mit 0 abschalten. Meldungen benötigen eingerichtetes Telegram oder ntfy. Fällt die ganze VM aus, braucht es zusätzlich eine externe Überwachung.
- **Systemcheck → Nach Updates suchen**. Die Prüfung zeigt Versionsnummer und Git-Stand. Für das private Repository muss root auf der VM Lesezugriff haben. Bei SSH einen eigenen nur lesenden Deploy Key und den verifizierten GitHub-Hostschlüssel für root einrichten und `TOOLKIT_GIT_SSH="1"` in `/etc/borg-toolkit/env` setzen. Mit `sudo /opt/borg-toolkit/update.sh --check` testen. Zum Aktualisieren das neue, geprüfte Paket in einen eigenen Ordner entpacken und nach einem Backup der Konfiguration in einem Wartungsfenster austauschen. Danach `sudo /opt/borg-toolkit/bin/install-units.sh` ausführen.
- **Systemcheck → Systemupdates → Pakete prüfen**. Wähle **Backup-Werkzeuge** für BorgBackup und die Programme des Toolkits oder **Gesamte VM** für ein reguläres APT-Upgrade. Die Paketlisten kommen von deinen APT-Quellen. Prüfe unter **Pakete ansehen** die Versionen und bestätige erst im Wartungsfenster. Andere Dienste können neu starten. Die VM selbst wird nicht automatisch neu gestartet. [Details zu Updates](../README.md#updates-in-200-rc3)

## 6. Konfiguration sichern

**Standorte → Exportieren** lädt das JSON mit Webeinstellungen und Standortprofilen. Es enthält Zieladressen, Kennungen und Quellennamen. **Importieren** bietet eine Vorschau und ersetzt nach Bestätigung nur die genannten Profile und Werte. Prüfe besonders die Aufbewahrung. Neue Standorte brauchen die Freigabe, Quellen müssen vorhanden sein.

Für eine vollständige Wiederherstellung der Toolkit-Konfiguration auf einem leeren Server zusätzlich als Administrator exportieren

```bash
sudo /opt/borg-toolkit/bin/configctl.sh export /root/borg-notfall.tar.gz
```

Dieses **unverschlüsselte Notfallarchiv** enthält die Passphrase, private SSH-Schlüssel des Toolkits, Repo-Schlüssel, Zugangsdaten, Webprofile, Quellen, Hooks und Zielkonfigurationen. Lege es auf einem separat verschlüsselten Offline-Medium ab. Eigene rclone-Konfigurationen, externe SSH-Dateien und systemd-Anpassungen getrennt sichern. Die eigentlichen Backup-Daten liegen weiterhin in den Borg-Repositories. Webpasswort, Messwerte und Verlauf sind vom Export ausgenommen.
