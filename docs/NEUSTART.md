# Borg Toolkit auf einer frischen VM

Am einfachsten auf Debian 12/13 oder Ubuntu Server 26.04 LTS Minimal mit systemd, Borg 1.2–1.x und einem eigenen Admin-Zugang. Alle Schritte beginnen auf einem leeren System. Du brauchst weder die alte VM noch deren Konfiguration.

## 1. Toolkit installieren

Ab RC15 im Ubuntu-Installer LVM mit LUKS-Verschlüsselung wählen. Die Toolkit-Verzeichnisse und aktiver Swap müssen verschlüsselt sein. Entsperrphrase sicher außerhalb der VM verwahren.

### Schnellstart mit Ubuntu 26.04 LTS

Für eine kleine VM mit einem Backup-Job mindestens 1 vCPU, 2 GiB RAM und 20 GiB Systemplatte vorsehen. Speicher für Sicherungen und Restores kommt hinzu. Starte den [Installationsbefehl aus der README](../README.md#ubuntu-server-2604-lts-minimal-mit-einem-befehl-installieren). Er aktualisiert das System und lädt alle benötigten Dateien. Weiter mit [Webzugang einrichten](#webzugang-einrichten).

### Alternative mit dem Ein-Datei-Installer

Lade das Artefakt `borg-toolkit-ubuntu` aus dem [erfolgreichen Lauf für main](https://github.com/dataklo/borg-toolkit/actions/workflows/checks.yml?query=branch%3Amain) und entpacke es auf deinem Rechner. Kopiere die beiden Dateien auf die leere Ubuntu-VM. Dort genügt eine Zeile im Download-Verzeichnis.

```bash
sha256sum --check borg-toolkit-ubuntu.run.sha256 && sudo bash -ec 'export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l; apt-get -o APT::Update::Error-Mode=any update; apt-get -y upgrade; apt-get -y install curl ca-certificates; bash ./borg-toolkit-ubuntu.run'
```

Nach dem Systemupgrade prüft der Installer die VM und das Paket. Er installiert die Abhängigkeiten und prüft anschließend die HTTPS-Verbindung. Weiter mit [Webzugang einrichten](#webzugang-einrichten).

### Alternative mit dem tar.gz-Paket

Übertrage das geprüfte Paket auf die neue VM. Lege auch die zugehörige Datei `toolkit.tar.gz.sha256` daneben. Starte im Verzeichnis beider Dateien und fahre nur bei gültiger Prüfsumme fort. Der Zielordner `/opt/borg-toolkit` soll noch nicht existieren. Prüfe vorher mit `systemctl list-timers --all`, ob generische Unit-Namen wie `backup.timer` schon belegt sind.

```bash
sha256sum --check toolkit.tar.gz.sha256
sudo mkdir -p /opt
sudo tar -xzf toolkit.tar.gz --no-same-owner -C /opt
cd /opt/borg-toolkit
sudo ./install.sh --web
sudo systemctl status borg-web.service borg-toolkit-runner.socket --no-pager
```

### Webzugang einrichten

Notiere dir den SHA-256-Fingerabdruck und den **Einrichtungscode** aus der Terminalausgabe. Der Code gilt 24 Stunden und kann nur einmal verwendet werden. Bei Verlust gibt `sudo ./bin/web-access.sh reset` einen neuen Code aus und setzt das Webpasswort zurück. `sudo ./bin/web-access.sh status` zeigt den Fingerabdruck erneut an.

Der Installer erzeugt eine zufällige Borg-Passphrase in `/etc/borg-toolkit/env`. Sichere `BORG_PASSPHRASE` **vor der ersten Sicherung** im Passwortmanager und unabhängig von der VM. Das Login-Passwort legst du gleich separat fest. Die Passphrase und der Einrichtungscode gehören weder in Screenshots noch in Tickets.

1. Öffne die angezeigte LAN-Adresse, etwa **https://192.168.1.50:8787**. Client und Server müssen im Netz `192.168.0.0/16` liegen. Der Browser warnt vor dem selbst signierten Zertifikat. Vergleiche den SHA-256-Fingerabdruck mit dem aus der Installation, bevor du Zugangsdaten eingibst. Bei einer Abweichung abbrechen.
2. Gib den Einrichtungscode ein. Wähle ein neues, einzigartiges Webpasswort mit mindestens 16 Zeichen und wiederhole es. Die Anzeige unter dem Eingabefeld gibt sofort Rückmeldung.
3. Behalte das selbst signierte Zertifikat oder lade ein eigenes mit dem passenden privaten Schlüssel hoch. Bei einem eigenen Hostnamen zuerst die Zuordnung zur LAN-IP oder zum SSH-Tunnel einrichten. Beachte die [Hinweise zu PEM-Dateien, Verlängerung und Zugang](../README.md#eigene-zertifikate-und-wiederherstellung-des-zugangs). Nach einem Wechsel erneut anmelden.
4. Wähle **Quelle einrichten**. Alle Einstellungen für die erste lokale Sicherung sind ab hier im Browser erreichbar.

![Passwort festlegen und prüfen](einrichtung.png)

Unter **Zugang → Passkeys** kannst du jetzt einen [YubiKey oder anderen Passkey als zweiten Faktor einrichten](../README.md#passkeys-als-zweiter-faktor-ab-rc7).

## 2. Quellen und Standorte

1. Gib der Quelle eine eindeutige Kennung wie `fotos`. Wähle einen bestehenden lokalen Ordner der VM wie `/srv/fotos` oder eine SMB- bzw. NFS-Freigabe. Bei SMB Benutzer, optionale Domäne und Passwort ergänzen. Bestätige mit dem Webpasswort. Netzwerkquellen werden erst beim Zugriff eingebunden. Nutze nur vertrauenswürdige Server.
2. Wähle **Standort anlegen** und gib dem Ziel eine eigene Kennung wie `archiv-finnland`. Nutze pro Ziel ein eigenes leeres Repository außerhalb der Quellverzeichnisse. Für lokale Verbindungen sind standardmäßig Unterordner in `/srv`, `/mnt` oder `/media` erlaubt. Der übergeordnete Ordner muss schon vorhanden sein, root gehören und vor fremden Änderungen geschützt sein. Prüfe bei externen Datenträgern, dass der richtige Datenträger dauerhaft am vorgesehenen Pfad eingebunden ist.
3. Bei **SSH / Borg-Host** unter **SSH-Endpunkt** zwischen Custom, Hetzner Storage Box, BorgBase und rsync.net wählen. [Adressen und SSH-Schlüssel einrichten](../README.md#ssh-endpunkte-ab-rc16). Lege Profil, Quellen und ggf. Anbieterquote fest. Eine leere Quellenauswahl bedeutet alle konfigurierten Quellen einschließlich später hinzugefügter. Ein gesetztes Häkchen bei „Räumlich getrennte Kopie“ ist deine eigene Angabe. Verwende für SMB-Quellen und SMB-Ziele getrennte Freigaben und Kennungen.
4. Wähle auf der Standortkarte **Standort freigeben**. Prüfe Adresse und Typ. Bei SSH den öffentlichen Schlüssel abrufen, beim Hoster hinterlegen und dessen Hostschlüssel vor der ersten Verbindung prüfen. Bei SMB die Zugangsdaten der Zielfreigabe eingeben. Bestätige mit deinem Webpasswort und wähle **Repository erstellen**. Bei aktiviertem Zeitplan kann das Ziel ab dem nächsten Termin gesichert werden.
5. Lege den exportierten Repo-Schlüssel aus `/var/lib/borg-toolkit/keys/KENNUNG.key` sicher außerhalb der VM ab. Wiederhole die Schritte für jedes Ziel und aktualisiere die Übersicht.

`--web` erteilt dem Webadministrator das Recht, neue Verbindungen freizugeben. Ohne diese Option bleiben die Freigabebefehle für die VM verfügbar. Für das experimentelle rclone-Ziel ist weiterhin eine Einrichtung auf dem Server nötig. Der Webdienst hat keinen Zugriff auf die Borg-Passphrase oder die privaten SSH-Schlüssel. Zum Ändern der Zieladresse einen neuen Standort anlegen und den alten pausieren.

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
7. Für E-Mail unter **Einstellungen → E-Mail-Benachrichtigungen → SMTP einrichten** den Versandserver, das Konto, den Absender und die Empfänger eintragen. Fehlermeldungen einschalten, mit dem Webpasswort speichern und eine Testmail senden. Die SMTP-Zugangsdaten sind im verschlüsselten Notfallarchiv enthalten. Prüfe nach dem ersten automatischen Lauf erneut den Verlauf. Bewahre das Notfallarchiv und die Passphrase außerhalb des Servers auf.

## 5. Laufender Betrieb

- **Standorte → Bearbeiten**. Wähle je Ziel, ob ein überlappender Termin übersprungen oder einmal nachgeholt wird. Beginne mit fünf Minuten Checkpoint-Abstand und drei weiteren Versuchen im Abstand von fünf Minuten. Bei einem abgebrochenen Lauf durchsucht Borg die Quellen erneut und verwendet bereits gespeicherte Blöcke weiter.
- **Zeitplan** bietet auch stündliche Läufe und mehrere Wochentage an. Für einen Wochenendplan unter „Wochentage“ Sa und So anklicken. Unter **Quellen** lassen sich je Ziel einzelne Muster wie `*.tmp` oder `Cache` ausschließen.
- **Schutz & Tests** meldet weniger als eine Datei oder einen Rückgang der Dateizahl um mindestens 50 % gegenüber dem letzten Erfolg als Fehler. Alle Archive bleiben bei diesem Lauf erhalten. Die Grenzen sind je Ziel einstellbar. Bei einem unerwarteten Rückgang zuerst Freigaben, Filter und Quelldaten prüfen. Ein neues Repository mit eigener Kennung anlegen, wenn sich der Speicher absichtlich ändert.
- **Schutz & Tests → Automatischer Restore-Test**. Aktiviere eine Stichprobe beispielsweise alle sieben Tage. Für das Monatsarchiv bietet sich der vollständige Lesetest mit Stichprobe und Abstand 0 an. Dann wird das letzte erfolgreiche Archiv anhand seiner ID geprüft. Bei großen Medien das Dateilimit anpassen. Eine Stichprobe stellt eine nicht leere reguläre Datei auf der VM wieder her und vergleicht Größe und SHA-256. Sie wird anschließend automatisch entfernt.
- **Systemcheck → Jetzt messen**. Prüfe jede Quelle und jedes Ziel. „Verbindung erkannt“ während laufender Jobs bestätigt nur den Zugriff auf den Speicher oder den SSH-Port. Sobald der Server frei ist, lässt sich die normale Borg-Prüfung erneut starten. Nutze **Restore testen** für eine sofortige Stichprobe.
- **Einstellungen**. Das Intervall für die Endpunktprüfung beträgt zunächst 15 Minuten, die Toolkit-Versionsprüfung läuft täglich. Die automatische APT-Prüfung ist zunächst aus. Bei Bedarf die Werte ändern oder mit 0 abschalten. Für Meldungen E-Mail, Telegram oder ntfy einrichten. Fällt die ganze VM aus, braucht es zusätzlich eine externe Überwachung.
- **Systemcheck → Nach Updates suchen**. Die Prüfung zeigt Versionsnummer und Git-Stand. Ab RC16 ist bei **Auf neueste Version aktualisieren** der aktuelle Stand auf GitHub vorausgewählt. **Andere Version wählen** zeigt die kompatiblen Revisionen. Nach einem Wechsel kannst du auch offline zur Vorversion zurückkehren. Die Verbindung lässt sich mit `sudo /opt/borg-toolkit/update.sh --check` testen.
- **Systemcheck → Systemupdates → Pakete prüfen**. Wähle **Backup-Werkzeuge** für BorgBackup und die Programme des Toolkits oder **Gesamte VM** für ein reguläres APT-Upgrade. Die Paketlisten kommen von deinen APT-Quellen. Prüfe unter **Pakete ansehen** die Versionen und bestätige erst im Wartungsfenster. Andere Dienste können neu starten. Die VM selbst wird nicht automatisch neu gestartet. [Details zu Updates](../README.md#updates-in-200-rc3)

## 6. Konfiguration sichern

Unter **Einstellungen → Notfallarchiv** die vollständige Toolkit-Konfiguration exportieren und die Wiederherstellungsphrase getrennt vom verschlüsselten Paket verwahren. Der Export über PuTTY funktioniert mit den folgenden Befehlen.

```bash
sudo /opt/borg-toolkit/bin/configctl.sh export /root/borg-notfall.btk
sudo /opt/borg-toolkit/bin/configctl.sh check /root/borg-notfall.btk
```

Auf einer frischen, verschlüsselten VM vor dem Anlegen von Quellen und Zielen importieren. Die eigentlichen Backup-Daten liegen weiterhin in den Borg-Repositories. Siehe [Notfallarchiv, S3 und Zugangsdaten](../README.md#notfallarchiv).

**Standorte → Profile exportieren** erzeugt weiterhin ein separates JSON mit Webeinstellungen und Standortprofilen ohne Zugangsdaten. **Profile importieren** bietet eine Vorschau und ersetzt nach Bestätigung nur die genannten Profile und Werte. Prüfe besonders die Aufbewahrung.
