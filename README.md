# Borg Toolkit

[Hilfe zur Weboberfläche](docs/HILFE.md) · [SMB einrichten](docs/HILFE.md#smb) · [Berechtigungen bei rsync.net](docs/HILFE.md#rsyncnet) · [Einstellungen](docs/HILFE.md#einstellungen)

## Ubuntu Server 26.04 LTS Minimal mit einem Befehl installieren

**Ab RC15 vor der Installation** im Ubuntu-Installer die LVM-Gruppe mit LUKS verschlüsseln und die Entsperrphrase außerhalb der VM verwahren. Die VM muss nach einem Neustart entsperrt werden. [Datenschutz und Wiederherstellung](#notfallarchiv)

Auf einer **frischen VM** als Benutzer mit `sudo` ausführen. Der Befehl aktualisiert die Paketlisten, führt `apt-get upgrade` aus, installiert curl, CA-Zertifikate und Git und lädt den aktuellen Stand von `main` über HTTPS. Danach startet die Installation mit Weboberfläche. Prüfe vorab, dass du dem heruntergeladenen Code vertraust. Er läuft als root.

```bash
sudo bash -ec 'test ! -e /opt/borg-toolkit && test ! -e /etc/borg-toolkit || { echo "Borg Toolkit bereits vorhanden"; exit 1; }; export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l; apt-get -o APT::Update::Error-Mode=any update; apt-get -y upgrade; apt-get -y install curl ca-certificates git; d=$(mktemp -d /tmp/borg.XXXXXXXX); trap "rm -rf -- $d" EXIT; cd "$d"; curl -qfsSL --retry 3 https://codeload.github.com/dataklo/borg-toolkit/tar.gz/refs/heads/main -o src.tar.gz; gzip -d src.tar.gz; git get-tar-commit-id <src.tar >REVISION; tar xf src.tar --strip-components=1 --no-same-owner; bash install-ubuntu.sh'
```

Für diesen Download muss `main` ohne Anmeldung erreichbar sein. Andernfalls verwende den [Ein-Datei-Installer](#alternative-mit-vorab-heruntergeladenem-installer). Als root kannst du das führende `sudo` weglassen. Alternativ [bootstrap-ubuntu.sh](bootstrap-ubuntu.sh) herunterladen und mit `sudo bash bootstrap-ubuntu.sh` starten. Der Installer verwendet `/opt/borg-toolkit`. Bei einem erforderlichen Neustart zeigt `/run/reboot-required` dies an. Ein Neustart erfolgt nicht automatisch.

**Erste Anmeldung im LAN** – Öffne die bei der Installation angezeigte Adresse, zum Beispiel **https://192.168.1.50:8787**. Ersetze die Beispiel-IP durch die Adresse deiner VM. Client und Server müssen im Bereich `192.168.0.0/16` liegen. Bei aktiver UFW kannst du gezielt `sudo ufw allow from 192.168.0.0/16 to 192.168.1.50 port 8787 proto tcp` erlauben. Keine Portweiterleitung oder vorgeschalteten Proxys einrichten, da deren Quelladresse sonst als Client gilt.

Vergleiche zuerst den SHA-256-Fingerabdruck mit der Installationsausgabe. Gib den Einrichtungscode ein und setze das Webpasswort. Sichere die separate Borg-Passphrase aus `/etc/borg-toolkit/env` außerhalb der VM. Die Timer bleiben bis zur Freigabe aus. [Weiter zur ersten Sicherung und Wiederherstellung](docs/NEUSTART.md#webzugang-einrichten).

## Ressourcen der Backup-VM

Planungswerte für Ubuntu Server 26.04 LTS Minimal auf x86-64 mit systemd. Der tatsächliche Bedarf hängt von Dateianzahl, Datenblöcken, Kompression und parallelen Zielen ab.

| Ressource | Minimum für kleine Datenbestände und einen Lauf | Empfehlung für mehrere Ziele |
|---|---|---|
| CPU | 1 vCPU | 4 vCPU, zunächst zwei parallele Ziele |
| RAM | 2 GiB | 8 GiB, bei sehr vielen Dateien mehr |
| Systemplatte | 20 GiB, vor der Installation mindestens 8 GiB frei | 40–64 GiB SSD plus Platz für Borg-Caches |
| Netzwerk | SSH-Zugang und ausgehender Zugriff auf Ubuntu-Paketquellen, GitHub und die Speicherziele | Für große Erstkopien möglichst Gigabit oder schneller |

Die Systemplatte enthält **keinen eingeplanten Platz für lokale Repositories oder große Restores**. Kalkuliere dafür eigene Kapazität. Der Web-Restore schreibt nach `/var/lib/borg-toolkit/restores`. Vorab mindestens die unkomprimierte Größe der gewählten Dateien zusätzlich freihalten. Für große Datenbestände Cache, temporäre Dateien und Wiederherstellungen auf ausreichend großen Volumes einplanen. Bei knappen Ressourcen mit einem Job, Standard-Blockgröße und Zstd 3 oder LZ4 beginnen.

## Funktionsumfang

Verschlüsselte Backups mit Borg 1.x für einen Linux-Server. Das Toolkit sichert lokale Verzeichnisse und eingebundene SMB- oder NFS-Quellen auf ein oder mehrere Ziele. Es unterstützt lokale Borg-Repositories, SSH, SMB, NFS und experimentell rclone-Mounts. E-Mail, Telegram und ntfy sind optional.

Unter **Einstellungen → Darstellung** wählst du Hell, Dunkel oder die Systemeinstellung. Die Auswahl wird für diesen Browser gespeichert und gilt auch für die Anmeldung. Unter **Einstellungen → Notfallarchiv** kannst du die [verschlüsselte Komplettkonfiguration übertragen](#notfallarchiv).

Während eines laufenden Backups zeigt das Dashboard ab RC14 eine geschätzte Endzeit. Die Prognose nutzt die letzten erfolgreichen Laufzeiten je Ziel und berücksichtigt die parallelen Jobs. Sie wird nach jedem Status-Update neu berechnet. Für Ziele ohne erfolgreichen Vergleichslauf ist noch keine Prognose möglich; bei deutlich längeren Läufen wird sie als unsicher markiert.

**[Neu aufsetzen und die erste Datei zurückholen](docs/NEUSTART.md)** · Anleitung für eine leere VM mit Beispiel für tägliche, wöchentliche und monatliche Ziele. Die Konfiguration eines alten Servers wird dafür nicht benötigt.

**[Wartungsliste im Borg-Toolkit-Repo](maintenance/TODO.md)** · Die externe Ausfallüberwachung ist für einen späteren Schritt vorgesehen.

## Alternative mit vorab heruntergeladenem Installer

Das Artefakt **borg-toolkit-ubuntu** aus dem [erfolgreichen Lauf für main](https://github.com/dataklo/borg-toolkit/actions/workflows/checks.yml?query=branch%3Amain) entpacken und beide Dateien auf die leere VM kopieren. Diese Variante benötigt dort nur Internet für APT. Auch hier führt der Befehl vor der Installation ein Systemupgrade aus.

```bash
sha256sum --check borg-toolkit-ubuntu.run.sha256 && sudo bash -ec 'export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l; apt-get -o APT::Update::Error-Mode=any update; apt-get -y upgrade; apt-get -y install curl ca-certificates; bash ./borg-toolkit-ubuntu.run'
```

Der Installer prüft das Paket, schützt bestehende Installationsverzeichnisse und gleichnamige systemd-Units, installiert nach `/opt/borg-toolkit` und prüft den HTTPS-Zugriff. Die Sicherungstimer bleiben zunächst aus. Bei einem abgebrochenen Lauf nach dem Kopieren zuerst den Fehler beheben und dann aus `/opt/borg-toolkit` mit `sudo ./install.sh --web` fortfahren. Ohne Änderungen an der VM lässt sich die eingebettete Prüfsumme über `bash ./borg-toolkit-ubuntu.run --verify` prüfen.

**Bereits geklontes Repository** – Befindet sich der vollständige Checkout außerhalb von `/opt/borg-toolkit` auf der frischen VM, genügt im Repo `sudo bash ./install-ubuntu.sh`. Liegt er bereits unter `/opt/borg-toolkit`, starte dort `sudo ./install.sh --web`. Für bestehende Installationen ist der Ein-Datei-Installer gesperrt.

## Passkeys als zweiter Faktor ab RC7

1. Öffne über den [optionalen SSH-Tunnel](#installation-und-anmeldung) **https://localhost:8787/access** oder verwende dauerhaft den DNS-Namen deines Zertifikats. Der Browser muss dem Zertifikat vertrauen. Bei einem selbst signierten Zertifikat prüfe vor dem Import den Fingerabdruck. WebAuthn funktioniert hier nicht über die IP-Adresse.
2. Unter **Zugang → Passkeys** das aktuelle Passwort und einen Namen eingeben, **Passkey hinzufügen** wählen und den Sicherheitsschlüssel bestätigen. Ein aktueller Browser mit WebAuthn-JSON-Unterstützung ist erforderlich. Ubuntu 26.04 installiert `python3-fido2` über das Web-Setup. Bei älteren Systemen wird mindestens Version 1.1 benötigt.
3. Ab dem ersten Schlüssel erfordert jede neue Anmeldung Passwort **und** einen registrierten Passkey. Ein FIDO2-YubiKey funktioniert auch ohne gespeichertes Benutzerkonto auf dem Stick. PIN oder Biometrie hängen vom Gerät ab. Registriere möglichst einen Ersatzschlüssel und teste die Anmeldung in einem privaten Browserfenster. Bis zu acht Schlüssel sind möglich.
4. Zum Entfernen das aktuelle Passwort eingeben und beim jeweiligen Schlüssel **Entfernen** wählen. Das Entfernen des letzten Schlüssels deaktiviert den zweiten Faktor. Vor einem Hostnamenwechsel oder einer Rückkehr zu RC6 und älter die Passkeys entfernen. Bei Verlust aller Schlüssel setzt `sudo /opt/borg-toolkit/bin/web-access.sh reset` den Webzugang einschließlich Passkeys zurück. Sichere den ausgegebenen Einmalcode. Die Backup-Schlüssel bleiben unverändert.

## Neu in RC6 – E-Mail bei Fehlern

Unter **Einstellungen → E-Mail-Benachrichtigungen → SMTP einrichten** kannst du ein vorhandenes Versandkonto oder SMTP-Relay nutzen. Das Toolkit sendet ausschließlich ausgehend. Es ruft kein Postfach ab und öffnet keinen SMTP-Port. Die automatische Zustellung ist anfangs ausgeschaltet.

1. SMTP-Server und Verschlüsselung des Anbieters eintragen. Üblich sind **STARTTLS auf Port 587** oder **direktes TLS auf Port 465**. Die Verbindung erfordert ein vertrauenswürdiges Zertifikat für den angegebenen Servernamen.
2. SMTP-Benutzer und möglichst ein separates App-Passwort eintragen. Bei einem Relay ohne Anmeldung beide Felder leer lassen. Den freigegebenen Absender und bis zu 20 Empfänger als einfache Adressen angeben, getrennt durch Zeilenumbruch, Komma oder Semikolon. Empfänger sehen die weiteren Adressen nicht.
3. **Bei Fehlern automatisch E-Mails senden** einschalten. Bei Bedarf zusätzlich Warnungen einschalten, etwa für überfällige Backups oder knappen Speicher. Mit dem Webpasswort bestätigen und speichern.
4. Über **Testmail senden** den Versand an alle gespeicherten Empfänger ausdrücklich bestätigen. Eine Testmail ist auch bei ausgeschaltetem automatischem Versand möglich. Prüfe den Eingang und den Spam-Ordner. Die Statusanzeige bestätigt die Annahme durch den SMTP-Server.

Fehlerberichte umfassen fehlgeschlagene Backups, Integritätsprüfungen, Restore-Tests und ausgewählte Webaufträge. Die Überwachung meldet neu erkannte Ausfälle von Quellen und Zielen, wenn **Meldungen der Überwachung** aktiv ist. Erfolgsberichte allein lösen keine E-Mail aus. Nachrichten können Server-, Archiv- und Standortnamen enthalten. Ein fehlgeschlagener Mailversand ändert das Ergebnis der Sicherung nicht. Es gibt keine lokale Mailwarteschlange. Für einen Ausfall der gesamten VM brauchst du externe Überwachung.

Die VM speichert die SMTP-Konfiguration einschließlich Passwort unter `/etc/borg-toolkit/smtp.json` mit Modus 600. Das verschlüsselte Notfallarchiv enthält diese Datei. Der JSON-Profilexport lässt sie aus. Das SMTP-Passwort wird beim Bearbeiten mit leerem Passwortfeld beibehalten, solange Server, Port, Verschlüsselung und Benutzer gleich bleiben.

## Version auswählen und zurückwechseln ab RC5

Unter **Systemcheck → Borg Toolkit → Nach Updates suchen** prüfst du den GitHub-Hauptzweig. Ist ein Update verfügbar, öffnet **Auf neueste Version aktualisieren** ab RC16 direkt die Bestätigung mit dem neuesten kompatiblen Stand von `main`. **Andere Version wählen** öffnet die vollständige Liste mit Version, Datum und Git-Kürzel. Änderst du die Auswahl, bestätige den Zielstand erneut. Ohne neues Update kannst du über **Version auswählen** zu einer früheren Revision wechseln. Die Auswahl zeigt kompatible Stände mit Web-Updater unter den letzten 30 Hauptzweig-Commits. RC4 und ältere Versionen haben keinen Web-Updater und sind ausgeschlossen. Gibt es keinen anderen kompatiblen Stand, erscheint nur die Prüfung.

1. Sichere vorab die Konfiguration. Prüfe den Zielstand und bestätige mit Webpasswort und Häkchen. Der Dienst akzeptiert eine GitHub-Auswahl für eine Stunde und prüft erneut, ob sich `main` verändert hat. Eine Installation erfolgt nur auf deinen Auftrag. Du kannst beliebig lange beim gewählten Stand bleiben.
2. Während des Wechsels sind Backups gesperrt. Der Webdienst startet neu. Melde dich anschließend erneut an und prüfe den Auftragsstatus. Bei fehlgeschlagener Aktivierung versucht der Dienst automatisch, die bisherige Fassung wieder zu starten.
3. Bei einem Fehler in der neuen Version unter **Version auswählen → Zurück zur vorherigen Version** wechseln. Dafür genügt die lokal gesicherte Fassung. Frühere Programmverzeichnisse bleiben unter `/opt/.borg-toolkit-versions` und benötigen Platz. Archive, Einstellungen, Datenmigrationen und APT-Pakete werden nicht zurückgesetzt.

Die Webinstallation benötigt eine unveränderte, root gehörende Installation ohne symbolische Links oder fremde Schreibrechte. Git-Zugriff siehe [Toolkit- und Systemupdates](#toolkit--und-systemupdates). Nur vertrauenswürdige Änderungen auf `main` zulassen, da der Server den ausgewählten Code mit root-Rechten installiert. Bei bestehenden RC4-Checkouts zunächst einmal `sudo ./update.sh` ausführen. Für eine RC4-Paketinstallation die geprüfte neue Paketversion separat entpacken, im Wartungsfenster ohne laufende Jobs das alte Programmverzeichnis sichern und ersetzen und unter `/opt/borg-toolkit` mit `sudo ./bin/install-units.sh` die Dienste aktualisieren.

## HTTPS und Einrichtung seit 2.0.0-rc.4

Die Weboberfläche ist ausschließlich per HTTPS erreichbar. Bei der Ersteinrichtung kannst du die Passwortstärke prüfen, das Zertifikat auswählen und neue Quellen und Ziele im Browser freigeben.

![Der erste Schritt prüft das neue Webpasswort](docs/einrichtung.png)

## Betrieb und Überwachung

![Endpunkte, Wiederherstellungstests und Versionsstand mit Beispieldaten](docs/systemcheck.png)

Unter **Systemcheck** findest du die letzte Messung jeder Quelle und jedes überwachten Ziels. **Jetzt messen** prüft sie sofort. Standardmäßig läuft die Messung alle 15 Minuten. Der Server prüft freigegebene und aktive Ziele mit `borg info` und liest die Quellverzeichnisse. Eine Zeitüberschreitung nach 45 Sekunden, fehlende Berechtigungen oder ein falscher Mount erscheinen als Fehler. Bei laufenden Jobs prüft er nur die Erreichbarkeit des SSH-Ports oder den Zugriff auf die Repository-Konfiguration, um keine Borg-Sperre zu stören. Eine solche Messung zeigt „Verbindung erkannt“.

Die Überwachung unterscheidet einzelne Fehler, den Ausfall aller beobachteten Ziele und die Rückkehr von Endpunkten. Sie meldet Änderungen über die eingerichteten Benachrichtigungskanäle. Unter **Einstellungen** lassen sich Intervall und Benachrichtigungen der Überwachung anpassen. 0 Minuten schaltet automatische Messungen aus. Der Schalter im Standortprofil nimmt einzelne Ziele aus der Überwachung. Lokale Messungen können keinen Ausfall des gesamten Servers melden. Siehe auch [Maintenance-To-do](maintenance/TODO.md).

**Restore testen** stellt aus dem letzten vom Toolkit als erfolgreich erfassten Archiv eine zufällig ausgewählte, nicht leere reguläre Datei in eine temporäre Datei unter `/var/lib/borg-toolkit` wieder her. Das Toolkit vergleicht die Dateigröße und SHA-256 mit den von Borg aus dem Archiv ermittelten Werten. Danach wird die temporäre Datei automatisch geschlossen und entfernt. Der Test prüft die gespeicherte Archiv- und Repository-ID. Fehlt das erwartete Archiv, schlägt der Test fehl. Nur ohne erfassten Erfolg nimmt ein manueller Test das jüngste Archiv. Für eine unabhängige fachliche Prüfung zusätzlich mit einer bekannten Originaldatei vergleichen.

Im Standortdialog lässt sich der automatische Test aktivieren. Voreingestellt ist „Aus“. Wähle eine Stichprobe oder zusätzlich einen vollständigen Lesetest per `borg extract --dry-run`. Der Abstand beträgt 1–90 Tage oder 0 für das jeweils jüngste Archiv nach erfolgreicher Sicherung. Der erste automatische Test setzt einen im Toolkit erfassten Erfolg voraus. Es wird höchstens ein automatischer Test gleichzeitig ausgeführt. Fehlgeschlagene Tests werden frühestens nach einer Stunde erneut versucht. Ist keine passende Datei vorhanden, wird der Test als fehlgeschlagen gemeldet. Bei großen Mediendateien das Größenlimit anpassen. Während des Tests bleibt die Sicherungssperre belegt. Ein fälliger Auftrag folgt beim nächsten freien Timerdurchlauf.

![Einstellungen für Checkpoints und sichere Wiederherstellung](docs/testsettings.png)

### Toolkit- und Systemupdates

**Borg Toolkit** prüft unter **Systemcheck → Nach Updates suchen** die Version in `web/VERSION` und den Git-Stand auf `main`. Ein Git-Checkout verwendet seinen HEAD, eine Paketinstallation die beigefügte `REVISION`. Die Versionsprüfung unterscheidet Vorabversionen wie `rc.3` und `rc.10` und erkennt eine spätere stabile Version. Sie verwendet ein temporäres Git-Repository und führt keinen heruntergeladenen Code aus. Unter **Einstellungen** ist eine tägliche Prüfung voreingestellt. 0 schaltet sie aus.

Die Versionsprüfung verwendet standardmäßig HTTPS. Bei einem Fehler mit `sudo /opt/borg-toolkit/update.sh --check` prüfen. Die [Kommandozeile](#8-updates-einspielen) bleibt verfügbar.

**BorgBackup und weitere Systempakete** bezieht der Server aus den APT-Quellen der VM. Das Dashboard zeigt die installierte BorgBackup-Paketversion und die von APT angebotene Version. Selbst installierte Programme außerhalb von APT sind von den Paketupdates ausgenommen.

1. Unter **Systemcheck → Systemupdates → Pakete prüfen** den Paketindex aktualisieren und die beiden Vorschauen laden. Unter **Einstellungen → Systemupdates prüfen** optional alle 1–30 Tage prüfen lassen. Der Standardwert 0 bedeutet manuell. Automatische Prüfungen benötigen den Überwachungstimer. Sie installieren nichts.
2. **Backup-Werkzeuge** umfasst die installierten Pakete aus `install.sh` wie BorgBackup, rclone, cifs-utils, nfs-common, SSH und Python sowie benötigte Abhängigkeiten. **Gesamte VM** verwendet das reguläre `apt-get upgrade` und kann auch andere Dienste betreffen. Beide Varianten überschneiden sich. Es genügt, eine zu wählen.
3. Unter **Pakete ansehen** die Versionssprünge prüfen. Vor einer Installation die Konfiguration sichern, ein Wartungsfenster wählen und die Auswahl bestätigen. Laufende Backups und Wartungsjobs sperren die Paketverwaltung. Die Vorschau gilt eine Stunde. Bei geänderten Paketen oder abgelaufener Vorschau erneut prüfen.
4. Nach der Installation vergleicht das Toolkit die installierten Versionen mit der Vorschau. Paketentfernungen und der Wechsel auf Borg 2 sind gesperrt. Geänderte lokale Konfigurationsdateien bleiben bei dpkg-Konflikten erhalten. Dienste können neu starten. Meldet die VM über `/run/reboot-required` einen nötigen Neustart, plane ihn selbst ein. Danach Systemcheck und Restore-Test ausführen. Fehler im Systemjournal und unter `/var/log/apt/` prüfen.

![Paketvorschau vor der Installation mit Beispieldaten](docs/updates.png)

Diese Befehle sind einzeln verwendbar. Die letzten beiden verlangen eine Bestätigung am Terminal.

```bash
sudo /opt/borg-toolkit/update.sh --check
sudo /opt/borg-toolkit/update.sh --packages
sudo /opt/borg-toolkit/update.sh --install-packages tools
sudo /opt/borg-toolkit/update.sh --install-packages system
```

`./bin/package.sh /pfad/zum/paket.tar.gz` baut aus dem Checkout ein Paket mit Basisrevision und SHA-256-Datei. Ein fertiges Paket und dessen Prüfsumme immer aus vertrauenswürdiger Quelle beziehen.

## Externe Wiederherstellungstests und Verwaltung ab RC19

Der **Restore-Assistent → Archiv extern testen** liest den gewählten Archivstand vollständig über Borg. Das Toolkit schreibt die regulären Dateiinhalte unter zufälligen Testnamen auf eine eigene Netzwerkfreigabe, synchronisiert und liest jede Datei erneut und vergleicht SHA-256 mit dem von Borg gelieferten Datenstrom. Die Testdateien werden am Ende entfernt, auch bei regulär behandelten Fehlern. Nach einem Stromausfall oder Verbindungsverlust können Dateien mit dem Präfix `.borg-probe-` übrig bleiben. Vor einer manuellen Bereinigung prüfen, dass kein Test läuft. Fremde Dateien werden nicht aufgeräumt.

Der Test stellt keine Originalpfade, Rechte, Links oder Geräte wieder her. Er prüft weder die Konsistenz von Anwendungen noch einen physischen Lesezugriff unter Umgehung aller Caches. Für eine echte Wiederherstellung dient weiterhin **Wiederherstellen** auf der VM. Plane dafür separat Platz ein.

### USB-Platte an der Synology

1. Eine eigene Freigabe auf der USB-Platte anlegen. Nur dem Testkonto Schreibrechte geben. Die wiederhergestellten Nutzdaten liegen dort während der Prüfung lesbar vor. Datenträger und Übertragung entsprechend schützen.
2. Auf der VM die Freigabe dauerhaft unter `/mnt/borg-restore-test` einbinden. Beispiel für SMB mit Verschlüsselung, sofern vom NAS unterstützt. `USB-FREIGABE` durch den tatsächlichen Namen ersetzen.

```bash
cd /opt/borg-toolkit
sudo bin/smb-credentials.sh restore-usb
sudo mkdir -p /mnt/borg-restore-test
sudo mount -t cifs //192.168.1.61/USB-FREIGABE /mnt/borg-restore-test -o credentials=/etc/borg-toolkit/creds/restore-usb.cred,vers=3.1.1,seal,nosuid,nodev,noexec
findmnt -M /mnt/borg-restore-test
sudoedit /etc/borg-toolkit/env
```

3. In der Datei die exakte Quelle als `RESTORE_TEST_SOURCE='//192.168.1.61/USB-FREIGABE'` eintragen. Für NFS die von Linux angezeigte Quelle wie `server:/export/test` verwenden. Der Mount-Befehl gilt bis zum Neustart. Für dauerhaften Betrieb den geprüften Mount zusätzlich über systemd oder /etc/fstab einrichten. Die VM prüft Netzwerktyp, Mountpunkt und Quelle, kann aber keine hinter derselben NAS-Freigabe ausgewechselte Platte erkennen. Ohne passenden Mount wird der Test abgebrochen. Es müssen mindestens die Originalgröße und 15 % der Gesamtkapazität als Reserve frei sein.
4. Über **Restore-Assistent → Archive laden** einen aktuellen oder älteren Stand auswählen und zuerst manuell testen. **Repository vollständig prüfen** startet separat `borg check --verify-data` ohne Reparatur. Im Assistenten stehen die letzten 100 Ergebnisse je Prüfung und Ziel.
5. Unter **Standorte → Bearbeiten → Schutz & Tests** die Abstände setzen. Empfohlen sind 30 Tage für den externen Test und 90 Tage für die Datenprüfung. 0 deaktiviert die jeweilige Automatik. Der Überwachungstimer muss laufen. Manuelle Erfolge zählen mit. Bei Fehlern erfolgt frühestens nach einer Stunde ein neuer Versuch. Automatisch wird ein in der Prüfhistorie noch ungeprüftes Archiv bevorzugt, danach das am längsten nicht geprüfte. Checkpoints bleiben ausgeschlossen.

**Zeitplanung beachten.** Pro Durchgang startet höchstens eine automatische Prüfung. Während des Tests ist die Sicherungssperre belegt. Bei 800 GB können selbst bei 150 Mbit/s viele Stunden vergehen. Aktiviere die Automatik erst nach einer Laufzeitmessung.

### Änderungen im laufenden Betrieb

Neue Webquellen werden vor der Veröffentlichung gemountet und anhand einer regulären Datei auf Lesbarkeit geprüft. Eine leere Freigabe wird zurückgewiesen. Das ist eine Stichprobe. Zugriffsfehler in weiteren Verzeichnissen können erst bei der Sicherung auffallen. Neue Quellen und neue Ziele mit eigener Kennung können während einer Archivierung eingerichtet werden. Sie greifen ab der nächsten Planung. Bestehende Zielbindungen bleiben geschützt.

**Einstellungen → Danger → Mit Passwort öffnen** zeigt die registrierten Standorte. Zum Entfernen erneut authentifizieren und bestätigen. Die Archive bleiben erhalten.

## Standorte verwalten

![Standorte mit drei unterschiedlichen Profilen und Quellzuordnungen](docs/standorte.png)

- Unter **Standorte** lassen sich Ziele anlegen, duplizieren, pausieren und bearbeiten. Zum Entfernen **Einstellungen → Danger** öffnen. Das Entfernen löscht nur die Zielkonfiguration. Archive bleiben auf dem Speicher erhalten. Pro Ziel wählst du Quellen, Zeitplan, Kompression, Blockgröße für die Deduplizierung, Aufbewahrung, SSH-Upload-Limit, Kapazität und Wiederholungsversuche.
- Nach `install.sh --web` kannst du in **Quelle einrichten** lokale Verzeichnisse, SMB und NFS hinzufügen. Wähle auf der Zielkarte **Standort freigeben** für lokale, SMB-, NFS- und SSH-Ziele. Bestätige jede neue Verbindung mit dem Webpasswort. Bei rsync.net die [automatische Einrichtung](docs/HILFE.md#rsyncnet) nutzen. Bei anderen SSH-Zielen den öffentlichen Schlüssel schon im Standortformular abrufen und beim Anbieter hinterlegen. Bei Hetzner kannst du so zuerst den Schlüssel in Robot eintragen und danach die Storage Box im Toolkit anlegen. Der private SSH-Schlüssel bleibt auf dem Server. Der lokale Auftragsdienst erstellt das verschlüsselte Repository und exportiert dessen Schlüssel.
- Ohne Webfreigabe und für das experimentelle rclone-Ziel bleibt die einmalige Freigabe mit `sudo /opt/borg-toolkit/bin/activate.sh NAME` möglich. Bei SSH den Hostschlüssel vor der ersten Verbindung prüfen.
- **Profile exportieren** und **Profile importieren** nutzen ein versioniertes JSON mit Webeinstellungen sowie Standortprofilen. Der Import zeigt eine Vorschau. Gleichnamige Profile werden aktualisiert, andere bleiben erhalten. Die Zieladresse und der Nur-Anhängen-Modus freigegebener Ziele sind gesperrt. Quellpfade, Zugangsdaten, private Schlüssel und Hooks bleiben im separaten [Notfallarchiv](#notfallarchiv).
- Der Standortdialog bietet Vorlagen für schnelle tägliche Sicherungen, ein Wochenprofil und ein kompaktes Monatsarchiv. Unter **Einstellungen** wird die Standardkompression für Ziele ohne eigenen Wert festgelegt.
- Borg dedupliziert immer pro Repository. Die mittlere Größe der Datenblöcke lässt sich auf ca. 2 MiB (Standard), 512 KiB oder 128 KiB einstellen. Feinere Blöcke können bei kleinen Änderungen helfen und erhöhen den Bedarf an RAM und Metadaten. Ein Wechsel kann zunächst zusätzlichen Platz kosten.

![Profil eines monatlichen Archivziels](docs/profil.png)

### SSH-Endpunkte ab RC16

Unter **Standorte → Standort anlegen → Zieltyp → SSH / Borg-Host** erscheint **SSH-Endpunkt**. Mit **Custom** bleibt das einzelne Feld für die vollständige SSH-Adresse erhalten. Bei **BorgBase** fügst du ab RC17 die vollständige SSH-URL aus der Zwischenablage direkt in **Zieladresse** ein, zum Beispiel `ssh://abc123@abc123.repo.borgbase.com/./repo`. Bei Hetzner und rsync.net bearbeitest du Benutzer, Host, Port und Repository-Pfad separat. Prüfe vor dem Speichern die daraus gebildete Zieladresse.

| Vorlage | Benutzer | Host | Port | Repository-Pfad |
|---|---|---|---:|---|
| Hetzner Storage Box | `u769126` als Vorgabe | `u769126.your-storagebox.de` | 23 | `./borg/borg-toolkit/repo` |
| rsync.net | z. B. `12345` | zugewiesener Host, z. B. `ch-s011.rsync.net` | 22 | z. B. `backup-server01` |

1. Trage eine eindeutige Standortkennung ein. Bei rsync.net übernimmt das Toolkit ab RC22 die Schlüsselübertragung. Bei anderen Anbietern kannst du mit **Öffentlichen SSH-Schlüssel abrufen** den Schlüssel schon vor dem Speichern beim Anbieter hinterlegen. Über **Zurück zum Standort** gelangst du zu deinen Eingaben.
2. Gleiche die Angaben mit den Zugangsdaten des Anbieters ab. Bei Hetzner SSH auf Port 23 aktivieren. Nur bei Hetzner folgt der vorgeschlagene Host dem Benutzer, bis du den Host selbst änderst.
3. Pfade mit `./` beziehen sich auf das SSH-Home. Für Hetzner ergibt sich zum Beispiel `ssh://u769126@u769126.your-storagebox.de:23/./borg/borg-toolkit/repo`. Ein Pfad mit führendem `/` ist absolut.
4. Bei BorgBase kannst du **Append-Only Access** wählen. Das Toolkit deaktiviert damit die Bereinigung für dieses Ziel. Weise dem Schlüssel zusätzlich bei BorgBase das entsprechende Zugriffsrecht zu. Diese Schlüssel können alte Daten nicht bereinigen. Für die spätere Bereinigung brauchst du einen gesonderten Zugang mit Löschrechten.
5. Speichere den Standort und prüfe vor der Freigabe den SSH-Hostschlüssel. Die Webfreigabe erstellt ein neues Repository. Für ein bereits initialisiertes Repository verwende `sudo /opt/borg-toolkit/bin/activate.sh NAME --existing`. Bei freigegebenen Zielen bleiben Adresse und Append-only-Einstellung gesperrt.

### rsync.net mit Borg ab RC20

**Webeinrichtung ab RC22** installiert `python3-paramiko` bei der Webinstallation und beim Toolkit-Update mit. Bei fehlenden Paketlisten vorher `sudo apt-get update` ausführen. Bei aktivierter Webfreigabe nach dem Speichern das Kontopasswort und den unabhängig bestätigten SHA256-Hostfingerabdruck eingeben. **Vorhandene Schlüssel prüfen** liest die Fingerabdrücke. **Repository erstellen** fügt den öffentlichen Schlüssel bei Bedarf per SFTP hinzu und prüft eine neue Verbindung ausschließlich mit Schlüssel. Das Kontopasswort wird weder im Profil noch im Notfallarchiv gespeichert. Bestehende automatische Backups benötigen kein Kontopasswort.

[Empfohlene Schlüsselrechte bei rsync.net](docs/HILFE.md#rsyncnet) für Dateisystem, SSH-Verzeichnis und Passwortanmeldung.

Wähle **SSH-Endpunkt → rsync.net**. Du kannst die Felder einzeln ausfüllen oder die Kurzadresse `12345@ch-s011.rsync.net:backup-server01` ins Feld **Benutzer** einfügen. Ersetze die Beispieldaten durch deine Kontokennung, den zugewiesenen Host und einen relativen Pfad im Home-Verzeichnis. Das Beispiel ergibt `ssh://12345@ch-s011.rsync.net:22/./backup-server01`. Verwende für jedes weitere Repository im selben Konto einen eigenen Pfad und eine eigene Standortkennung.

Bei SSH-Zielen unter `*.rsync.net` setzt das Toolkit automatisch `BORG_REMOTE_PATH=borg14`. Das entspricht `--remote-path=borg14` und gilt auch für vorhandene Adressen, Backups, Prüfungen, Bereinigung und Wiederherstellungen. Neue Repositories legt das Toolkit mit `repokey-blake2` an, exportiert den Schlüssel und prüft dann den Zugriff mit `borg info`. Sichere Schlüssel und Passphrase außerhalb der VM. Bestehende Repositories über `--existing` einbinden und die passende Passphrase verwenden.

### Wie viel ist tatsächlich gesichert?

Unter **Standorte → Quellen und Kopien** steht pro benannter Quelle, wie viele zugeordnete Ziele einen erfolgreichen Lauf mit der aktuellen Quellkonfiguration verzeichnen. Bei einem Fehler, einer Änderung der Quelldatei in `sources.d` oder einem überfälligen Termin zählt das Ziel vorerst nicht mit. Jede Borg-ID wird höchstens einmal gezählt. Der Wert belegt weder die Vollständigkeit jeder Datei noch verschiedene physische Medien. Externe Standorte beruhen auf deiner Angabe. Prüfe deshalb regelmäßig echte Wiederherstellungen.

- **Quellen** nimmt bis zu 64 zusätzliche Ausschlüsse pro Ziel an. Jedes Muster gilt in beliebiger Tiefe. `Cache` überspringt gleichnamige Ordner samt Inhalt, `*.tmp` temporäre Dateien und `Downloads/*.iso` passende Dateien direkt im Ordner Downloads. Serverfilter in `EXCLUDE_GLOBS` bleiben zusätzlich aktiv.
- **Schutz & Tests** verlangt standardmäßig mindestens eine Datei und reagiert ab 50 % weniger Dateien als beim letzten erfolgreichen Lauf desselben Ziels. Optional kannst du auch einen Rückgang der Borg-Originalgröße überwachen. 0 deaktiviert die jeweilige Grenze. Die Grenzen gelten für die Summe aller ausgewählten Quellen eines Ziels. Für getrennte Grenzwerte einzelne Ziele anlegen.
- Bei einer Grenzverletzung bleibt das neue Archiv zur Prüfung bestehen. Der Lauf zählt als Fehler, ersetzt den letzten Erfolg nicht und löscht keine Archive. Wiederholungen prüfen gegen denselben Erfolg. Prüfe Mounts, Dateizahl und Ausschlüsse. War der Rückgang beabsichtigt, passe die Grenze an, starte eine manuelle Websicherung und prüfe eine Datei vor dem nächsten automatischen Lauf. Setze die Grenze danach wieder passend.
- Bei vorhandenem lokalem Schlüsselexport prüft der Runner schon vor der ersten Sicherung die darin vermerkte Repository-ID. Anschließend gilt zusätzlich die ID des letzten Erfolgs. Ein unerwartetes Ziel wird blockiert. Neue Repositories mit einer neuen Kennung einrichten. Dieselbe SMB-Freigabe als Quelle und Ziel ist gesperrt. Aliase, verschiedene Servernamen für denselben Speicher und verschachtelte Mounts vor der Einrichtung selbst ausschließen.

## Weboberfläche

Das optionale deutschsprachige Dashboard zeigt laufende Sicherungen, die letzte vollständige Sicherung und bis zu 60 Läufe. Klicke ein Ziel oder einen Lauf an, um Arbeitsschritt, Dauer, Dateizahl, Originalgröße und neu gespeicherte Bytes zu sehen. Die Übersicht aktualisiert sich alle 15 Sekunden. Die Archivgröße bezieht sich auf das erste ausgewertete Ziel. Der Verlauf beginnt mit der neuen Version. Bei einem Update wird ein vorhandener Erfolgszeitstempel übernommen.

![Beispielansicht des Dashboards mit Testdaten](docs/dashboard.png)

### Installation und Anmeldung

Für eine neue VM mit systemd ab 247 die [Schritt-für-Schritt-Anleitung](docs/NEUSTART.md) verwenden. Der Installer mit `--web` überspringt die optionalen Terminalfragen und erlaubt neue Verbindungen im Browser. Er zeigt einen **einmaligen Einrichtungscode** und den SHA-256-Fingerabdruck des Zertifikats an. Bewahre beides für die erste Anmeldung auf.

```bash
cd /opt/borg-toolkit
sudo ./install.sh --web
sudo systemctl status borg-web.service borg-toolkit-runner.socket --no-pager
```

Ab RC8 geht der Zugriff direkt über die LAN-IP. Neue selbst signierte Zertifikate enthalten die beim Erstellen erkannten 192.168-Adressen. Nach einem IP-Wechsel oder einem Update von RC7 bei Bedarf mit `sudo /opt/borg-toolkit/bin/web-access.sh self-signed` neu erstellen und den neuen Fingerabdruck prüfen. Der Befehl ersetzt auch ein eigenes Zertifikat. Für Passkeys einen vertrauenswürdigen DNS-Namen im LAN oder optional diesen SSH-Tunnel verwenden.

```bash
ssh -N -L 127.0.0.1:8787:127.0.0.1:8787 admin@backup-server
```

1. Öffne die LAN-Adresse oder mit Tunnel **https://localhost:8787**. Der Dienst akzeptiert ausschließlich TLS ab 1.2. Bei der Browserwarnung zuerst den SHA-256-Fingerabdruck mit der Installationsausgabe vergleichen. Bei Abweichung abbrechen.
2. Gib den Einrichtungscode innerhalb von 24 Stunden ein und lege das Webpasswort fest. Die Prüfung läuft beim Tippen lokal und beim Speichern erneut auf dem Server. Verwende 16 bis 128 Zeichen und mindestens acht verschiedene Zeichen. Unter 22 Zeichen sind drei Zeichentypen nötig. Einfache Wiederholungen und häufige Muster werden abgewiesen. Ein Passwortmanager oder eine lange, einzigartige Passphrase ist empfehlenswert.
3. Behalte das Zertifikat oder lade ein eigenes hoch. Unter **Zugang** kannst du das Zertifikat und dein Passwort später jederzeit ändern.

![Auswahl zwischen vorhandenem und eigenem Zertifikat](docs/zertifikat.png)

Das Webpasswort wird als gesalzener scrypt-Hash gespeichert. Fünf Fehlversuche innerhalb einer Minute lösen eine Anmeldepause aus. Sitzungscookies sind als `Secure`, `HttpOnly` und `SameSite=Strict` markiert. Nach 30 Minuten Inaktivität oder spätestens zwölf Stunden ist eine erneute Anmeldung erforderlich. Automatische Statusabfragen verlängern die Sitzung nicht. Die Borg-Passphrase zur Archivverschlüsselung bleibt separat.

### Eigene Zertifikate und Wiederherstellung des Zugangs

Das selbst signierte Zertifikat gilt für ein Jahr. Bei einem eigenen Zertifikat unter **Zugang → Eigenes Zertifikat verwenden** den Hostnamen, die PEM-Kette mit Serverzertifikat zuerst und den passenden unverschlüsselten privaten PEM-Schlüssel angeben. Der Hostname muss im Zertifikat als SAN enthalten sein und im LAN zur VM oder auf deinem Rechner zum Tunnel führen, etwa über `127.0.0.1 backup.example.org` in der lokalen Hosts-Datei. Danach `https://backup.example.org:8787` verwenden. Der Dienst prüft Zeitraum und Namen des Serverzertifikats sowie das Schlüsselpaar. Der Browser prüft die Vertrauenskette. Nach dem Wechsel neu anmelden.

Das Dashboard weist 30 Tage vor Ablauf auf die Erneuerung hin. Ein hochgeladenes oder lokal eingespieltes Zertifikat wird als private Kopie gespeichert. Nach jeder Erneuerung erneut einspielen, z. B. aus einem lokalen ACME-Deploy-Hook. Ein fehlendes, ungültiges oder abgelaufenes Zertifikat verhindert den Dienststart. Folgende Befehle sind unabhängig voneinander auf der VM nutzbar.

```bash
cd /opt/borg-toolkit
# Aktiven Host und Fingerabdruck prüfen
sudo ./bin/web-access.sh status
# Vorhandenes Zertifikat und Schlüssel direkt auf der VM übernehmen
sudo ./bin/web-access.sh certificate backup.example.org /pfad/fullchain.pem /pfad/privkey.pem
# Bei Bedarf neues selbst signiertes Zertifikat erzeugen
sudo ./bin/web-access.sh self-signed
# Bei vergessenem Passwort oder abgelaufenem Code den Webzugang zurücksetzen
sudo ./bin/web-access.sh reset
```

`reset` beendet alle Sitzungen und gibt einen neuen Einmalcode aus. Die Backup-Konfiguration bleibt erhalten. Bei einem Upgrade von RC3 wird das bisherige Passwort aus `/etc/borg-toolkit/web.password` einmalig als Einrichtungscode übernommen. Nach der Einrichtung ist die alte Klartextdatei überflüssig. Passwort-Hash und TLS-Material liegen unter `/var/lib/borg-toolkit-web/private`. Das verschlüsselte Notfallarchiv enthält beides, das Profil-JSON enthält keines von beiden.

### Rechte des Webzugangs

`--web` erlaubt dem Administrator, neue Sicherungsziele und Quellen auf der VM einzurichten. Damit können Daten an einen neuen Speicher geschickt werden. Der lokale Dienst prüft für jeden solchen Auftrag die root-verwaltete Datei `/etc/borg-toolkit/web-setup.enabled`. Jede Zeile benennt ein erlaubtes Basisverzeichnis für lokale Unterordner, standardmäßig `/srv`, `/mnt` und `/media`. Systemverzeichnisse, symbolische Verweise und die verwalteten Mounts unter `/mnt/src` und `/mnt/repo` sind dafür ungeeignet. Verwende vertrauenswürdige, von root geschützte Basisverzeichnisse.

Wer neue Verbindungen nur auf der VM freigeben möchte, kann auf einer frischen Installation `sudo ./install.sh` und danach `sudo ./install-web.sh` ohne `--web` verwenden. Vorhandene Installationen erhalten beim normalen Update keine zusätzlichen Freigaberechte. Um delegierte Rechte zurückzunehmen, benenne `web-setup.enabled` auf der VM um und führe `sudo ./install-web.sh` für die Aktualisierung der Ansicht aus.

- Mit **Backup starten** wählst du alle aktiven Ziele oder ein einzelnes Ziel. Ein explizit gewähltes Ziel darf auch pausiert sein. Manuelle Webläufe ignorieren den Zeitplan und bereinigen keine Archive.
- **Systemcheck** führt auf Wunsch die Zielprüfung, den Restore-Test oder die Integritätsprüfung aus. Umfangreiche Prüfungen blockieren währenddessen weitere Jobs.
- **Speicher** zeigt Wachstum, Auslastung und Restlaufzeit. **Restore** führt durch die Archiv- und Dateiauswahl.
- Der Dienst `borg-web` speichert geprüfte Einstellungen in `/var/lib/borg-toolkit-web/settings.json`. Das Toolkit validiert diese Datei erneut und führt keine Werte daraus als Shellcode aus. Ein gestoppter Dienst lässt die gespeicherten Werte wirksam.
- Für Webaufträge stellt `borg-toolkit-runner.socket` einen lokalen Unix-Socket bereit. Nur die festgelegten Aktionen sind möglich. Aufträge laufen unabhängig vom geöffneten Browser. Pro Server wird ein Webauftrag gleichzeitig angenommen. Der letzte Jobstatus und gegebenenfalls die letzte Dateiliste liegen zugriffsbeschränkt unter `/var/lib/borg-toolkit/web-job.json`. Fehlerdetails mit `sudo journalctl -u 'borg-toolkit-runner@*.service' -n 100` prüfen.
- Schütze den Browserzugriff wie einen Admin-Zugang. Er ermöglicht die Installation von Systemupdates, das Lesen von Archivnamen und Dateilisten, das Starten von Sicherungen und das Ändern der Bereinigung beim nächsten geplanten Lauf.

## Restore-Assistent

![Beispiel für die Dateiauswahl im Restore-Assistenten](docs/restore.png)

Der Assistent zeigt bis zu 100 aktuelle Archive und die ersten 300 Einträge pro Ordner. Die Suche findet Text im gesamten relativen Pfad, unabhängig von Groß- und Kleinschreibung. Sie zeigt maximal 300 Treffer. Weitere relative Pfade kannst du direkt eintragen. Das Öffnen eines Ordners liest die Archivliste erneut. Ein leeres Pfadfeld bedeutet das ganze Archiv. Der Probelauf führt `borg extract --dry-run` aus. Der echte Restore schreibt ausschließlich in einen neuen, geschützten Ordner unter `/var/lib/borg-toolkit/restores/`. Vorab freien Platz prüfen. ACLs, erweiterte Attribute und Dateiflags werden beim Web-Restore ausgelassen. Für eine vollständige Wiederherstellung einschließlich Metadaten, ältere oder ungewöhnlich benannte Archive verwende `restore.sh`. Testdaten nach dem Vergleich auf dem Server selbst entfernen.

## Zeitpläne aktivieren

Bei der Neuinstallation erst nach erfolgreichem Restore-Test unter **Standorte → Timer aktivieren** einschalten. Das startet `backup.timer`, `healthcheck.timer`, `capacity-forecast.timer` und `borg-supervise.timer`. Das Pausieren stoppt diese vier Timer. Ein laufender Auftrag bleibt aktiv. Separate Prüftimer werden dadurch nicht geändert.

`backup.timer` prüft jede Minute in Serverzeit, welche Ziele fällig sind. Profile unterstützen stündliche Sicherungen zur gewählten Minute, tägliche Sicherungen, einzelne oder mehrere Wochentage, monatliche Sicherungen und manuelle Starts. Für das Wochenende unter **Zeitplan → Wochentage** Samstag und Sonntag markieren. Ohne Profil gilt täglich 02:30 Uhr. Fehlende Monatstage fallen auf den letzten Tag des Monats. Bei verpassten Terminen wird der jüngste offene Termin nachgeholt. Der erste Lauf ist ab der nächsten Fälligkeit nach der Freigabe vorgesehen. Ein erfolgreicher manueller Lauf nach dem Termin erfüllt diesen ebenfalls.

Bei fehlgeschlagenen Sicherungen versucht der Timer standardmäßig bis zu drei weitere Läufe mit fünf Minuten Wartezeit. Explizit gespeicherte Profile behalten ihre bisherigen Werte. Zahl und Wartezeit sind je Profil einstellbar. Nur betroffene, aktive Ziele werden erneut versucht, auch nach einem manuellen Fehler. Wiederholungen überspringen die Bereinigung. Der nächste reguläre Termin startet einen neuen Zyklus. Ein deaktivierter Timer führt keine Wiederholungen aus.

Kollidiert ein Termin mit einem laufenden Backup, bestimmt das jeweilige Standortprofil das Verhalten. Standardmäßig wird ein Nachlauf vorgemerkt. Mehrere während des Laufs verpasste Termine werden zusammengefasst. Alternativ wird der überlappende Termin verworfen. Ein manueller Start während eines laufenden Jobs wird weiterhin abgelehnt. Die Warteschlange betrifft geplante Sicherungen.

Nach einem Prozessabbruch oder Stromausfall erkennt der nächste freie Timerlauf ein unvollständiges Journal. Abgeschlossene Geschwisterziele bleiben erfolgreich. Abgebrochene Ziele werden mit der konfigurierten Wartezeit erneut eingeplant. Borg schreibt standardmäßig alle fünf Minuten einen Checkpoint. Ein neuer Versuch durchläuft die Quellen erneut und dedupliziert bereits gespeicherte Blöcke. Es gibt keine Garantie für bytegenaues Fortsetzen. Das Toolkit startet weder `borg check --repair` noch `borg break-lock` automatisch. Bei Verdacht auf einen beschädigten Datenträger zuerst die Ursache klären und das Repository separat sichern.

Optionale Prüftimer separat aktivieren. Plane für die Integritätsprüfung genügend Zeit ein. Sie liest auch die Daten von Monatszielen.

```bash
sudo systemctl enable --now weekly-check.timer restore-smoke.timer
systemctl list-timers --all
sudo journalctl -u backup.service -n 100 --no-pager
```

## SMB als Quelle und Ziel

Ab RC21 erscheinen bei aktiver Webfreigabe **SMB-Benutzer**, **Domäne** und **SMB-Passwort** direkt beim Anlegen eines Ziels. **Speichern und weiter** öffnet die Freigabe mit dem Webpasswort. Erst nach dieser Bestätigung werden die Zugangsdaten gesendet. Leere Felder speichern einen Entwurf. Der [SMB-Leitfaden](docs/HILFE.md#smb) erklärt auch die Rechte für Quellen und Ziele und die Einrichtung ohne Webfreigabe.

Unter **Standorte → Quelle einrichten** bzw. **Standort anlegen** den Typ SMB und eine Freigabe wie `//nas/Team Daten` auswählen. Eine Kennung pro Verbindung verwenden. Mit Webfreigabe gibst du Benutzer, optionale Domäne und Passwort direkt im geschützten Formular ein. Ohne Webfreigabe für jede Kennung `sudo /opt/borg-toolkit/bin/smb-credentials.sh KENNUNG` ausführen. Vorhandene Zugangsdaten bei Bedarf über `sudoedit /etc/borg-toolkit/creds/KENNUNG.cred` aktualisieren. Die Datei muss root gehören und Modus 600 oder 400 haben. Quellen werden standardmäßig nur lesbar eingebunden. Für ein Webziel verwendet das Toolkit ein eigenes Unterverzeichnis auf der Freigabe. Bereits eingebundene Freigaben werden auf Typ und Namen geprüft.

Ein Webprofil kann die Bereinigung mit **Löschschutz** aussetzen. Für neue Ziele lässt sich zusätzlich Borg Append-only bei der Einrichtung aktivieren. Auch das administrative SMB-Purge verweigert bei diesen Schutzregeln das Löschen. Ein Borg-Repository braucht Lesezugriff und funktionierende Dateisperren. Ein rein schreibbarer Upload-Ordner ist ungeeignet. Gegen Administratorzugriff oder kompromittierte Anmeldedaten helfen zusätzliche serverseitige unveränderliche Snapshots, ein eingeschränkter Borg-Host und getrennte Offline-Kopien.

## Voraussetzungen (Runner)

- Debian/Ubuntu (empfohlen)
- BorgBackup 1.2 bis 1.x, Bash ab 5.1, Python ab 3.9 und systemd (z. B. Debian 12/13 oder Ubuntu 24.04 und 26.04 LTS)
- rclone (nur für S3-Repos)
- cifs-utils (für SMB-Mounts)
- nfs-common (für NFS-Mounts)
- fuse3 (für rclone mount + optional borg mount)
- curl (Telegram)
- openssh-client (SSH-Repos)

`sudo ./install.sh --web` installiert auch `python3-cryptography` für HTTPS. Ohne `--web` fragt der Installer optional Telegram, ntfy und eine Standard-NFS-Quelle auf `/mnt/daten` ab.

---

## Alternative Einrichtung über die Kommandozeile

### 1) System vorbereiten + als root arbeiten (empfohlen)
Für die Einrichtung ist ein Root-Login am einfachsten:
```bash
sudo -i
```

Dann System aktualisieren und Git installieren:
```bash
apt update && apt install git -y
```

Repository klonen und Installer starten:
```bash
mkdir -p /opt
cd /opt
git clone https://github.com/dataklo/borg-toolkit.git
cd /opt/borg-toolkit
bash ./install.sh
```

### 2) Telegram Bot + Chat-ID ermitteln (Schritt für Schritt)
1. Öffne Telegram und suche nach **@BotFather**.
2. Sende `/newbot` und folge den Anweisungen (Name + Username).
3. BotFather gibt dir den **Bot Token** (Format ähnlich `123456:ABC...`).
4. Schreibe deinem neuen Bot mindestens eine Nachricht (z. B. „test“), damit ein Update erzeugt wird.
5. Ermittle die Chat-ID über:
   ```bash
   curl -s "https://api.telegram.org/<botTOKEN>/getUpdates"
   ```
6. Suche im JSON nach `"chat":{"id":...}` und trage diese ID in `TG_CHAT_IDS` ein.
   - Bei Gruppen ist die ID oft negativ (z. B. `-100...`).

### 3) Installer-Prompts ausfüllen (Telegram + optional NFS `/mnt/daten`)
Während `install.sh` kannst du direkt eingeben:
- Telegram Bot Token + Chat-IDs (für Fehlerbenachrichtigungen)
- einen optionalen NFS-Export für `/mnt/daten`

Der Installer schreibt diese Werte in `/etc/borg-toolkit/env` und erstellt `/etc/borg-toolkit/sources.d/daten_nfs.conf`, wenn ein NFS-Export angegeben wurde.

Der Installer erzeugt bei einer neuen `/etc/borg-toolkit/env` eine zufällige `BORG_PASSPHRASE`. Verwahre sie zusätzlich offline. Die Datei enthält Bash-Zuweisungen. Verwende einfache Anführungszeichen für Werte mit Sonderzeichen und erlaube nur root Lese- und Schreibzugriff. Ändere bei vorhandenen Repositories die bisherige Passphrase nicht.

### 4) Mindestens eine Quelle hinzufügen (Daten, die gesichert werden)

`SOURCE_PATHS` ist absichtlich standardmäßig leer, damit Backups sofort fehlschlagen, bis eine echte Quelle konfiguriert ist. Wenn du im Installer `DATA_NFS_REMOTE` angegeben hast, wird die NFS-Quellenkonfiguration für `/mnt/daten` automatisch erstellt.

Lokale Quelle, auch für Pfade mit Leerzeichen

```bash
sudo /opt/borg-toolkit/bin/sourcectl.sh add-local dokumente "/srv/Meine Dokumente"
```

Sobald Dateien unter `sources.d` vorhanden sind, werden nur diese verwendet. `SOURCE_PATHS` ist ein Fallback für lokale Pfade ohne Leerzeichen. Gib Netzwerkfreigaben explizit als SMB- oder NFS-Quelle an, damit ein fehlender Mount erkannt wird.

Optional (SMB-Quelle):
```bash
sudo /opt/borg-toolkit/bin/sourcectl.sh add nas1 //10.0.0.10/data /mnt/src/nas1
```

Optional (NFS-Quelle, z. B. Rohdaten-Share):
```bash
sudo /opt/borg-toolkit/bin/sourcectl.sh add-nfs rawdata 10.0.0.30:/export/raw /mnt/src/rawdata
```

Wenn du eine bestehende Quelle nachträglich änderst (z. B. `REMOTE` auf einen Unterordner), kannst du die Änderung direkt aktivieren:
```bash
sudo /opt/borg-toolkit/bin/sourcectl.sh update daten_nfs REMOTE=10.0.0.30:/export/raw/daten MOUNTPOINT=/mnt/daten
sudo /opt/borg-toolkit/bin/sourcectl.sh apply daten_nfs
```
`apply` hängt den bisherigen Mountpoint aus (falls gemountet) und mountet die aktualisierte Source-Konfiguration neu.

Hinweis zu Unterordnern bei NFS:
- Wenn du nur einen bestimmten Unterordner sichern möchtest, mounte nach Möglichkeit direkt diesen Export-Pfad auf den lokalen Zielpfad.
- Beispiel: `10.0.0.30:/export/raw/daten` auf `/mnt/daten` mounten, statt den gesamten Share auf `/mnt/daten` zu mounten.
- Das Toolkit sichert dann rekursiv den konfigurierten `MOUNTPOINT` (hier also nur den gewünschten Unterordner).

### 5) Mindestens ein Repo-Ziel hinzufügen
Lokale Festplatte, getrennt von der Quelle. Bei Wechselmedien vor jedem Lauf sicherstellen, dass das richtige Medium eingebunden ist.

```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-local disk /srv/backup/borg
```

SSH (z. B. Hetzner Storage Box):
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh --write-only hetzner "ssh://u12345@u12345.your-storagebox.de:23/./home/borg/repo"
```

BorgBase (SSH):
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh borgbase "ssh://<repoid>@<repoid>.repo.borgbase.com/./repo"
```

rsync.net (SSH):
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh rsyncnet "ssh://12345@ch-s011.rsync.net:22/./backup-server01"
```

SMB-Repo:
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-smb repo_smb //10.0.0.20/backups /mnt/repo/repo_smb borg-repo
```

S3 über rclone ist experimentell. Borg benötigt verlässliches Dateisystem- und Sperrverhalten. Verwende ein solches Ziel nicht als einzige Kopie. Warte vor dem Aushängen auf vollständige Synchronisation.
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-s3 repo_s3 "s3remote:bucket/borg-repo" /mnt/repo/repo_s3
sudo systemctl enable --now rclone-mount@repo_s3.service
```

### Interaktives Repo-Setup (SSH / Hetzner / NFS)

Write-Only ist für **alle** Repo-Typen möglich (`add-ssh`, `add-smb`, `add-nfs`, `add-s3` jeweils mit `--write-only`).
Die interaktiven Assistenten fragen zusätzlich optional eine **maximale Repo-Größe in GB** ab und speichern sie als `REPO_CAPACITY_GB` (sowie intern als `REPO_CAPACITY_BYTES`) pro Repo.


Für eine geführte Einrichtung (inkl. SSH-Key-Erzeugung + Ausgabe des Public Keys):
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh-interactive
sudo /opt/borg-toolkit/bin/repoctl.sh add-borgbase-interactive
sudo /opt/borg-toolkit/bin/repoctl.sh add-rsyncnet-interactive
sudo /opt/borg-toolkit/bin/repoctl.sh add-hetzner-interactive
sudo /opt/borg-toolkit/bin/repoctl.sh add-nfs-interactive

# Konfiguration prüfen
sudo /opt/borg-toolkit/bin/repoctl.sh validate

# Provider-Profil anzeigen
sudo /opt/borg-toolkit/bin/repoctl.sh profile borgbase
```

`add-ssh-interactive` fragt ab:
- Repo-Name
- erstellt einen dedizierten SSH-Key unter `/etc/borg-toolkit/ssh-keys/`
- gibt den Public Key zum Kopieren auf den Remote-Host aus (`authorized_keys`)
- Remote-Host, Port, Benutzer
- Remote-Basisverzeichnis (damit mehrere Borg-Repos/Instanzen möglich sind)

`add-borgbase-interactive` fragt ab:
- Repo-Name
- erstellt einen dedizierten SSH-Key und zeigt den Public Key an
- REPO_URL-Eingabe direkt im BorgBase-Format (z. B. `ssh://odx2p851@odx2p851.repo.borgbase.com/./repo`)
- optional `--write-only`

`add-rsyncnet-interactive` fragt ab:
- Repo-Name + rsync.net Benutzer/Host/Port
- erstellt einen dedizierten SSH-Key und zeigt den Public Key an
- setzt Repo-Pfad unter Home (z. B. `borg/rsyncnet`)
- optional `--write-only`

`add-hetzner-interactive` fragt ab:
- Name des Remote-Standorts (Repo-Name)
- erstellt einen dedizierten SSH-Key pro Standort unter `/etc/borg-toolkit/ssh-keys/` (Default: **RSA 4096**, optional Ed25519)
- gibt den Public Key aus, der bei Hetzner im **Storage Box SSH-Key/authorized_keys** hinterlegt werden muss
- optional `--write-only`, damit das Repo sofort als append-only markiert wird (`WRITE_ONLY="1"`)
- Hetzner-Host, SSH-Port, SSH-Benutzer
- Hetzner-Unterverzeichnis unter `/home` (z. B. `borg/repo-a` oder `/home/borg/repo-a`)
- startet auf Wunsch direkt `repoinit.sh` (inkl. Anzeige des **REPO KEY**-Pfads und Backup-Hinweis)

Wichtig (kein Passwort-Login für Borg-Jobs):
- Für Borg-Operationen auf SSH-Repos setzt das Toolkit `BORG_RSH` mit `BatchMode=yes`, `PasswordAuthentication=no` und `KbdInteractiveAuthentication=no`.
- Zusätzlich nutzt `repoinit.sh` beim SSH-Setup denselben Key-Only-Ansatz, damit bei korrekt hinterlegtem Key keine Passwort-Abfrage erscheint.
- Normale SSH-Logins auf deine Borg-VM (z. B. administrativ mit Passwort) werden dadurch **nicht** global deaktiviert.

`add-nfs-interactive` fragt ab:
- Repo-Name
- NFS-Remote-Export (`host:/export/path`)
- lokaler Mountpoint
- Unterverzeichnis für diese Borg-Instanz
- Mount-Optionen

### 6) Repo(s) initialisieren (einmalig)
Verwende hier **deine tatsächlich angelegten Repo-Namen** (aus `repoctl.sh add-*`).
Die alten Beispielnamen `hetzner` / `repo_smb` / `repo_s3` sind **nicht verpflichtend**.

```bash
# ein bestimmtes Repo initialisieren
sudo /opt/borg-toolkit/bin/repoinit.sh <repo_name>

# alternativ: ohne Namen starten und aus noch nicht initialisierten Repos auswählen
sudo /opt/borg-toolkit/bin/repoinit.sh
```

Hinweis für NFS/SMB:
- `repoinit.sh` prüft den Mount und nutzt `borg init --make-parent-dirs`.
- Das Unterverzeichnis wird also beim Initialisieren automatisch angelegt (sofern das Mount erfolgreich und beschreibbar ist).

### Typisches Setup: zwei Endpunkte (SSH + NFS) mit dedizierten Unterordnern
Wenn du genau zwei Ziele möchtest (einen SSH-Endpunkt und einen NFS-Endpunkt), konfiguriere beide Repos und initialisiere sie einmal:

```bash
# 1) SSH-Endpunkt (z. B. Hetzner Storage Box / Remote-Borg-Host)
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh repo_ssh "ssh://backup@ssh-endpoint.example:22/srv/borg/repo_ssh"

# 2) NFS-Endpunkt (NAS-Export lokal gemountet, Borg-Repo im Unterordner "borg-repo-nfs")
sudo /opt/borg-toolkit/bin/repoctl.sh add-nfs repo_nfs 10.0.0.30:/export/backups /mnt/repo/repo_nfs borg-repo-nfs

# beide Repositories einmalig initialisieren
sudo /opt/borg-toolkit/bin/repoinit.sh repo_ssh
sudo /opt/borg-toolkit/bin/repoinit.sh repo_nfs
```

Hinweise:
- Für NFS erwartet `repoctl.sh add-nfs` `<host:/export/path> <mountpoint> <subdir>`, damit jeder Endpunkt seinen eigenen Unterordner haben kann.
- Für SSH definiert der Pfad in `REPO_URL` den Repo-Pfad auf der Remote-Seite (z. B. `/srv/borg/repo_ssh`).
- Für SSH-Repos mit `SSH_KEY_PATH` setzt das Toolkit intern `BORG_RSH` (IdentityFile + IdentitiesOnly), damit wirklich der hinterlegte Schlüssel genutzt wird.
- Stelle sicher, dass der entfernte SSH-Endpunkt für Borg vorbereitet ist (siehe `bin/setup-repo-host.sh` / `bin/bootstrap-remote-repo.sh`).

### Optional: SOURCE_PATHS aus env nutzen
Wenn du deine NAS-Daten einmal mounten möchtest (z. B. via NFS) und ein einzelnes Verzeichnis sichern willst, setze in `/etc/borg-toolkit/env`:
- `SOURCE_PATHS="/mnt/src/nfs1"`

### 7) Backup jetzt ausführen

```bash
sudo /opt/borg-toolkit/bin/doctor.sh
sudo /opt/borg-toolkit/backup.sh --no-prune
sudo /opt/borg-toolkit/restore-smoke.sh
```

Wenn du den Befehl interaktiv startest, fragt das Toolkit:
- ob **alle Repos** gesichert werden sollen
- oder ob du aus einer Liste einzelner Repos auswählen willst (z. B. `1,3`)

Ein Aufruf ohne Parameter und ohne Terminal sichert alle aktiven Ziele. `--scheduled` wählt nur fällige Ziele und `--repo NAME` genau ein Ziel. Nur ein erfolgreicher Lauf über alle Ziele inklusive Hooks aktualisiert `last_success`. Ein Fehler bei einem Ziel verhindert die übrigen Jobs nicht. Ein bereits laufender Job blockiert einen zweiten Start (Exit 75). Prüfe eine Wiederherstellung mit `restore.sh` und [aktiviere dann die Timer](#zeitpläne-aktivieren).

### 8) Updates einspielen
```bash
cd /opt/borg-toolkit
sudo ./update.sh
```

Optional auf einen bestimmten Branch aktualisieren:
```bash
cd /opt/borg-toolkit
sudo ./update.sh main
```

Ab RC9 aktualisiert `sudo ./update.sh` auch Archivinstallationen mit REVISION auf main. Der HTTPS-Test prüft, dass der Einrichtungsstatus erhalten bleibt. Ein Git-Checkout benötigt einen Upstream. Die Prüfungen und APT-Funktionen laufen auch bei einer Archivinstallation. Das Skript führt `git pull --ff-only` aus, aktualisiert die Units und erneuert ein aktiviertes Dashboard. Individuelle Anpassungen in systemd-Drop-ins ablegen. Bei Installationen aus einem Archiv stattdessen den neuen Code separat entpacken und nach dem Austausch `./bin/install-units.sh` aufrufen.

## Sicherheit / Verschlüsselung

Ja: Die Repositories werden mit Borg-Client-seitiger Verschlüsselung (`repokey-blake2`) initialisiert.
Das bedeutet:
- Daten sind bereits auf deiner Seite verschlüsselt, bevor sie den Anbieter erreichen.
- Anbieter wie Hetzner/BorgBase/rsync.net sehen ohne Key + Passphrase keinen Klartext.
- Für Backups bei weniger vertrauenswürdigen Anbietern ist das grundsätzlich geeignet, solange Key und Passphrase sicher getrennt aufbewahrt werden.

Wichtig:
- Repo-Key liegt lokal unter `${STATE_DIR:-/var/lib/borg-toolkit}/keys/<repo>.key`.
- Config-Exports enthalten optional den vollständigen Recovery-Stand inkl. `BORG_PASSPHRASE`, SSH-Keys und Repo-Keys (siehe `configctl.sh export`).

---

## Disaster Recovery Assistent

Für einen geführten Notfall-Flow (Config import + Key-Check + Restore-Start):
```bash
sudo /opt/borg-toolkit/disaster-recovery.sh
# optional direkt mit Config-Archiv
sudo /opt/borg-toolkit/disaster-recovery.sh /pfad/config-export.btk
```

## Restore + Config-Wiederherstellung

Daten-Restore wie bisher:
```bash
sudo /opt/borg-toolkit/restore.sh
```

Mit direkter Config-Wiederherstellung (vor dem Restore):
```bash
sudo /opt/borg-toolkit/restore.sh --config-archive /pfad/config-export.btk
```

Config auf USB-Stick exportieren:
```bash
sudo /opt/borg-toolkit/bin/configctl.sh export-usb /media/usb
```

---

## Deine Retention-Policy

Im Webprofil unter **Aufbewahrung** lassen sich die letzten N Archive mit täglichen, wöchentlichen, monatlichen und jährlichen Regeln kombinieren. Die Zahlen werden nach Borg-Regeln ausgewertet. Jede Regel kann zusätzliche Archive schützen. Sind alle fünf Werte 0, bleiben alle Archive erhalten. **Löschvorschau laden** prüft die noch ungespeicherten Werte über `borg prune --dry-run` und zeigt maximal 100 der betroffenen Archivnamen. Sie berücksichtigt den jetzigen Stand, ein neues Archiv kann das Ergebnis ändern.

![Beispiel für die Löschvorschau mit Testdaten](docs/aufbewahrung.png)

Positive Regeln können beim nächsten regulären Lauf ältere Archive dauerhaft löschen. Vor der Bereinigung wird erneut geprüft, ob das Profil und die Repository-ID unverändert sind. Bei Änderungen bricht die Bereinigung ab. Nur-Anhängen-Ziele, Löschschutz, automatische Wiederholungen und manuelle Web-Backups überspringen Bereinigungen. Bei der Kommandozeile dazu explizit `--no-prune` verwenden.

Für Ziele ohne Webprofil verwendet die Beispielkonfiguration die folgenden Borg-Regeln. Borg berücksichtigt Kalenderintervalle und vorhandene Archive. Die Zahlen sind keine garantierten Zeitgrenzen. Pruning beschränkt sich auf Archivnamen nach dem Muster `full-<kurzer Hostname>-JJJJ-MM-TTThh:mm:ss`. Verwende eindeutige Hostnamen. Prüfe nach einem Wechsel des Hostnamens die alten Archive separat.

Die Beispielwerte entsprechen diesen Optionen von `borg prune`.
- `--keep-within=28d`
- `--keep-daily=140`
- `--keep-weekly=52`
- `--keep-monthly=24`

---

## Kompression und Parallelität

Unter **Einstellungen → Ressourcen** steuerst du CPU, RAM, I/O, Wartezeiten, Meldungen und den gemeinsamen SSH-Upload. [Anleitung mit Tag- und Nachtprofil](docs/HILFE.md#ressourcen). Neue Grenzen sind zunächst ausgeschaltet.

Für Zstd 1–22 kannst du global und je Standort **Automatische Kompressionsprüfung** aktivieren. Borg prüft jeden neuen Block zunächst mit LZ4. Beispiel für einen einzelnen Lauf mit Vorrang vor allen Zielprofilen ist `sudo ./backup.sh --compression auto,zstd,19 --no-prune`.

Neue Installationen verwenden `COMPRESSION="zstd,3"`. Eine bestehende `env` bleibt erhalten. Bei hoher CPU-Last lohnt sich ein Vergleich von `zstd,3` und `lz4`. Stufen wie `zstd,19` können deutlich mehr Rechenzeit kosten. Änderungen betreffen nur neue Datenblöcke. Unveränderte Blöcke werden dedupliziert. Vergleiche deshalb Läufe mit ähnlichen Mengen neuer Daten.

Unter **Einstellungen** wählst du den Startmodus und siehst vor dem Speichern, welche Ziele sofort starten und welche warten. Bei manueller Teilauswahl gilt der Modus nur für die gewählten Ziele.

![Parallele Ziele und Startvorschau mit Beispieldaten](docs/parallel.png)

| Startmodus | Wert für `REPO_PARALLEL_JOBS` in `env` | Verhalten |
|---|---|---|
| Nacheinander | `1` | Ein Ziel nach dem anderen, Standard ohne eigene Einstellung |
| Begrenzt | z. B. `2` | Bis zu zwei gleichzeitig. Startabstand und Lastgrenze gelten zusätzlich. |
| Alle gleichzeitig | `all` | Ein Borg-Prozess pro gewähltem Repository, auch bei künftig hinzugefügten Zielen |

**Einmalig testen** mit `sudo ./backup.sh --jobs all --no-prune` oder `sudo ./backup.sh --jobs 2 --no-prune`. Die Reihenfolge der Einstellungen ist Kommandozeile, gespeicherte Webauswahl, dann Serverwert aus `env`. Ein einmaliger Parameter ändert keine gespeicherte Einstellung. Die Weboption „Alle gleichzeitig“ hat keine feste Obergrenze von acht Zielen.

Der **Startabstand** (`REPO_STAGGER_MIN`) verzögert weitere parallele Starts. Die **Lastgrenze** (`REPO_LOAD_PERCENT`) vergleicht die Ein-Minuten-Last unter Linux mit der Anzahl verfügbarer CPUs. Auf acht CPUs bedeutet 90 % eine Grenze von 7,2. Das Prüfintervall beträgt standardmäßig fünf Sekunden. Wartende Ein-/Ausgabe zählt zur Last. Das ist keine harte CPU-Drosselung. Laufende Prozesse rechnen weiter. Ist kein anderer Job mehr aktiv, darf ein Ziel sofort starten, damit externe Last die Sicherung nicht dauerhaft blockiert. Beide Werte sind anfangs 0 und damit ausgeschaltet.

Jeder parallele Prozess sichert die für sein Ziel ausgewählten Quellen. Ein einzelnes Archiv wird dabei nicht auf mehrere Prozesse aufgeteilt. Die Vorbereitung läuft einmal vor dem Start der Jobs, die Nachbereitung nach dem letzten Job. Je nach Mount und Verbindungsaufbau beginnen die Datenübertragungen zeitversetzt. Die Laufdetails zeigen, wie viele Zieljobs zugleich aktiv waren, einschließlich Einbinden und Bereinigen.

Prüfe mit `sudo ./bin/doctor.sh` vorab, ob mehrere Einträge dieselbe Borg-ID verwenden. Direkt identische URLs und aufgelöste lokale Pfade werden innerhalb eines Laufs nur einmal zugelassen. Bei Aliasnamen oder Kopien mit gleicher Borg-ID ist die vorherige Prüfung besonders wichtig. Die Sperre des Runners wirkt nur auf dieser VM.

Jeder Prozess liest die Quellen, nutzt Speicher und teilt sich Netzwerk und Datenträger mit den anderen. Bei gemeinsamem NAS, knapper Bandbreite oder vielen Zielen zunächst mit zwei Jobs vergleichen. Alle Jobs müssen erfolgreich sein, damit die vollständige Sicherung als erfolgreich zählt.

## Telegram-Benachrichtigungen (mehrere Empfänger)

Du kannst das während der `install.sh`-Prompts setzen oder manuell in `/etc/borg-toolkit/env`:
- `TG_BOT_TOKEN="123456:ABC..."`
- `TG_CHAT_IDS="12345,67890,-1001122334455"`

## ntfy-Benachrichtigungen

Zusätzlich/alternativ zu Telegram:
- `NTFY_TOPIC="mein-topic"`
- `NTFY_SERVER="https://ntfy.sh"` (oder eigener Server)
- optional `NTFY_TOKEN` und `NTFY_PRIORITY`
- `NTFY_MIN_LEVEL="info"` für Filterung nach Level

Level-Filter für ntfy (`NTFY_MIN_LEVEL`):
- `error` → nur ❌
- `warn` → ❌ + ⚠️
- `info` → ❌ + ⚠️ + ℹ️ (Standard)
- `success` → alle inkl. ✅

Hinweis: Das Toolkit leitet die Telegram/ntfy-Nachrichten über die bestehenden Emoji-Präfixe auf diese Level ab.

Der Installer sendet eine Testnachricht, wenn ein Kanal konfiguriert ist und dessen Filter die Nachricht zulässt.

Das Toolkit sendet:
- ❌ bei Fehlern (immer)
- ⚠️ wenn ein Lauf wegen einer bereits laufenden Instanz übersprungen wird
- ⚠️ wenn Backups zu alt sind (Healthcheck)
- ✅ optionale Erfolgsmeldungen (deaktivierbar über `TG_SILENT_OK=1`)

---

## Healthcheck: „Backup zu alt“

Der stündliche Healthcheck prüft bei Standortprofilen die aktiven Ziele einzeln. Er meldet fehlende Freigaben, ausgeschöpfte Wiederholungen und überfällige Termine. Bei täglichen Zielen gilt `HEALTH_MAX_AGE_HOURS` (Standard 26 Stunden). Bei wöchentlichen und monatlichen Zielen zählen die Stunden über 24 als Toleranz ab dem Termin. Ohne Profile gilt das Alter der letzten vollständigen Sicherung.

Optional kann pro Repo auch das neueste Archiv geprüft und in die Warnung aufgenommen werden.

---

## Pre-/Post-Hooks

Füge ausführbare Skripte hinzu:
- `/etc/borg-toolkit/hooks/pre.d/*.sh`
- `/etc/borg-toolkit/hooks/post.d/*.sh`

Häufige Anwendungsfälle:
- Datenbank-Dumps
- Container kurz stoppen/starten (nur wenn du wirklich Konsistenz brauchst)
- App-Exporte erzeugen

Hooks laufen auf dem Runner (gleicher Container/VM, auf dem borg läuft).

---

## Wöchentlicher `borg check`

Ein wöchentlicher Timer führt `borg check` aus (konfigurierbar; kann ressourcenintensiv sein). Bei Fehlern wird benachrichtigt.

---

## Repo-Validierung + Provider-Profile

Konfigurationen prüfen:
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh validate
# oder nur ein Repo
sudo /opt/borg-toolkit/bin/repoctl.sh validate <repo-name>
```

Provider-Profil anzeigen:
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh profile borgbase
sudo /opt/borg-toolkit/bin/repoctl.sh profile rsyncnet
```

---

## Monatlicher Restore-Smoke-Test

`restore-smoke.timer` führt monatlich einen Restore-Smoketest durch.
- ohne `SMOKE_TEST_PATH`: prüft Lesbarkeit des neuesten Archivs je Repo
- mit `SMOKE_TEST_PATH`: Dry-Run-Extract für den angegebenen Pfad

---

## Kapazitätsprognose

![Speicherübersicht mit Testdaten](docs/speicher.png)

Das Dashboard speichert bis zu 180 Messtage. Es erfasst eindeutige komprimierte Borg-Daten nach der Archivierung sowie bei **Speicher messen**. Die manuelle Kapazität in GB (dezimal) hat Vorrang vor den Serverwerten. Bei Eingabe von 0 versucht das Toolkit die Serverquote oder für lokale, SMB- und NFS-Ziele die Dateisystemgröße. Bei SSH ohne Quote bleibt die Kapazität unbekannt. Die Restlaufzeit ist eine Schätzung auf Basis des Wachstums. Eine hinterlegte Quote begrenzt keine Schreibzugriffe.

`capacity-forecast.timer` berechnet wöchentlich den Wachstumstrend pro Repo und meldet ihn.
Optional:
- `FORECAST_CAPACITY_BYTES` für Abschätzung „Tage bis Limit" (globaler Fallback)
- `REPO_CAPACITY_GB` (oder `REPO_CAPACITY_BYTES`) pro Repo (überschreibt den globalen Wert)
- `FORECAST_WARN_DAYS` als Warnschwelle
- `FORECAST_WARN_PERCENT` für Auslastungswarnung (Standard 90)

Verhalten bei 90%-Warnung:
- Sobald ein Repo erstmals die konfigurierte Prozent-Schwelle erreicht/überschreitet, wird eine Warnung gemeldet.
- Die Warnung wird pro Repo nur einmal gesendet (kein Spam bei jedem Lauf).

---

## Interaktive Repo-Entfernung

Zum Entfernen von Repos mit Auswahlmenü:

```bash
sudo /opt/borg-toolkit/bin/repoctl.sh remove
```

Der Assistent löscht ausschließlich die Konfiguration. Daten und Schlüssel bleiben bestehen. Der gesonderte Befehl `purge` ist auf geprüfte SMB-Unterverzeichnisse beschränkt.

## Notfallarchiv

Ab RC15 ist das Notfallarchiv eine verschlüsselte Datei mit der Endung `.btk`. Der Profil-Export unter **Standorte** bleibt eine separate JSON-Datei für den Austausch einzelner Profile. Behandle auch die darin enthaltenen Adressen und Kennungen vertraulich.

### Auf dem bisherigen Host sichern

1. Warte, bis Sicherungen und Wartungsaufträge abgeschlossen sind. Ändere während des Exports keine Einstellungen.
2. Öffne **Einstellungen → Notfallarchiv → Exportieren**. Starte über PuTTY `sudo /opt/borg-toolkit/bin/configctl.sh export-web`. Wähle eine **eigene Wiederherstellungsphrase**, am besten zufällig im Passwortmanager erzeugt. Die Phrase wird verdeckt eingelesen. Bewahre sie außerhalb der VM getrennt von der Datei auf. Ohne sie kann das Toolkit das Paket nicht öffnen.
3. Bestätige im Browser mit dem Webpasswort und lade das Paket innerhalb von zehn Minuten einmal herunter. Bewahre die beim Export angezeigte SHA-256-Prüfsumme getrennt auf. Bei abgebrochenem Download erneut exportieren. Der Webdienst prüft die Frist beim Abruf. Nicht abgeholte verschlüsselte Dateien werden beim nächsten Export ersetzt.
4. Lege zwei unabhängige Kopien ab und prüfe eine davon mit `check`. Das prüft Entschlüsselung, Integrität und Dateistruktur. Teste zusätzlich eine echte Wiederherstellung aus dem Repository.

Alternativ komplett über SSH arbeiten. Die Ausgabedatei darf noch nicht existieren.

```bash
cd /opt/borg-toolkit
sudo bin/configctl.sh export /root/borg-config.btk
sudo bin/configctl.sh check /root/borg-config.btk
# Alternativ direkt auf ein eingehängtes Medium
sudo bin/configctl.sh export-usb /media/usb
```

**Enthalten** sind das Toolkit-`env` mit Borg-Passphrase und Benachrichtigungseinstellungen, SMTP, Quellen, Ziele, Webfreigaben, Webprofile mit Zeitplänen, Hooks, verwaltete SSH- und SMB-Zugangsdaten, exportierte Repo-Schlüssel, die Vergleichswerte des letzten erfolgreichen Backups sowie die Liste aktivierter Toolkit-Timer. Ein eingerichtetes Webkonto mit Passwort-Hash und Passkey-Registrierungen sowie TLS-Zertifikat und Schlüssel sind im Paket enthalten. Temporäre Sitzungen und Einrichtungscodes werden ausgelassen.

**S3** benötigt eine vollständige rclone-Konfiguration. Falls `/etc/borg-toolkit/rclone.conf` fehlt, beim Export explizit `--rclone /root/.config/rclone/rclone.conf` anhängen. Die gesamte gewählte Datei einschließlich weiterer Remotes kommt ins Paket. Verwende möglichst eine eigene Datei für das Toolkit. Nach dem Import benutzt der Mountdienst die Kopie in `/etc/borg-toolkit/rclone.conf`. Externe Schlüsseldateien, Dienste und umgebungsabhängige Anmeldungen von rclone separat bereitstellen. Für SSH- und SMB-Dateien die Toolkit-Ordner `ssh-keys` und `creds` verwenden. Der Export weist externe Dateiverweise der vom Toolkit erzeugten Profile zurück.

### Auf einem frischen Host einspielen

Installiere das Toolkit auf einer verschlüsselten VM. Richte den neuen Webzugang ein. Lass die erzeugte `env` unverändert, lege noch keine Profile, Quellen oder Ziele an und lass die Timer ausgeschaltet. Wähle **Einstellungen → Notfallarchiv → Importieren**, lade die eigene Datei hoch und bestätige mit dem Webpasswort. Vergleiche die Prüfsumme mit deinem Original. Führe erst dann den angezeigten Befehl `sudo /opt/borg-toolkit/bin/configctl.sh import-web <SHA256>` in PuTTY aus. Der Webdienst bekommt die Wiederherstellungsphrase nie zu sehen. Die Freigabe über SSH ist wichtig, weil die Konfiguration ausführbare Bash-Dateien und Hooks für root enthält. Verwende ausschließlich vertrauenswürdige eigene Exporte.

Alternativ die Datei direkt auf die neue VM kopieren und dort ausführen.

```bash
cd /opt/borg-toolkit
sudo bin/configctl.sh protection
sudo bin/configctl.sh import /root/borg-config.btk
sudo bin/doctor.sh
```

Der Import übernimmt die gesicherte Konfiguration und ersetzt die bei der Neuinstallation erzeugte Borg-Passphrase. Der Webdienst startet neu. Standardmäßig bleiben der neue Login und das neue Zertifikat bestehen. Wer den alten Zugang übernehmen möchte, hängt beim Import **`--restore-access`** an. Das erfordert ein noch gültiges Zertifikat, den passenden Hostnamen und gegebenenfalls den bisherigen Hardware-Schlüssel. Private Passkey-Schlüssel bleiben auf dem Authenticator. Bei neuer IP das selbst signierte Zertifikat bei Bedarf mit `sudo bin/web-access.sh self-signed` neu erzeugen.

Prüfe Zeitzone, Hostnamen, Netzwerkfreigaben, SSH-Hostschlüssel, lokale Pfade und Erreichbarkeit. Prüfe die aufgeführten Timer und aktiviere sie erst nach einem erfolgreichen Backup und einer Wiederherstellung. **Vorhandene Repositories niemals neu initialisieren.** Nach dem Import verwendet Borg für Keyfile-Repositories die exportierten Schlüssel in `/var/lib/borg-toolkit/keys`, sofern `BORG_KEYS_DIR` nicht anderweitig gesetzt wurde. Die Archive selbst, der Inhalt lokaler Laufwerke, fremde systemd-Anpassungen, SSH-Konfiguration von root und die ausführlichen Betriebsprotokolle sind separat zu sichern. Die automatische Bereinigung erfasst nur Archive mit dem passenden Hostnamen.

### Schutz auf der VM

`sudo /opt/borg-toolkit/bin/configctl.sh protection` kontrolliert die Geräte unter `/etc/borg-toolkit`, `/var/lib/borg-toolkit`, `/var/lib/borg-toolkit-web` und aktivem Swap einschließlich LVM über LUKS. Neuinstallation und Import brechen ohne nachweisbaren LUKS-Schutz ab. Bei separat eingebundenen Datenträgern müssen alle drei Verzeichnisse schon vor Dienststart sicher eingehängt sein. Empfohlen wird das komplett verschlüsselte Ubuntu-System einschließlich Caches, temporärer Dateien und Swap. Beim Start mit LUKS-Passphrase erfolgt die Entsperrung über die VM-Konsole. Danach laufen die Timer unbeaufsichtigt.

LUKS verschlüsselt die Daten auf dem Datenträger. Auf der entsperrten VM können root und die jeweils berechtigten Dienste ihre Dateien im Klartext lesen. Schütze auch Hypervisor, Speicherabbilder und Snapshots. Ein Update verschlüsselt vorhandene Datenträger **nicht** nachträglich. Auf einer unverschlüsselten Altinstallation das neue Paket exportieren, auf einer verschlüsselten VM testen und alte Klartextkopien einschließlich Snapshots gesichert außer Betrieb nehmen. Alte `.tar.gz`-Exporte enthalten Klartext und sind keine `.btk`-Pakete. Erstelle auf der alten VM nach dem Update einen neuen Export. Steht nur ein Altarchiv zur Verfügung, verwende die passende alte Version in einer isolierten, verschlüsselten Test-VM und exportiere nach dem Update erneut.

Das Paket ist auf 16 MiB und 4.096 Dateien begrenzt. Es verwendet scrypt (N = 131072, r = 8, p = 1) mit zufälligem Salt und AES-256-GCM mit zufälliger Nonce und authentifiziertem Versionskopf. Die Entschlüsselung und Prüfung erfolgen im Speicher vor dem Einspielen. Die Installation bereitet Dateien auf den verschlüsselten Zielvolumes vor. Bei einem Fehler während des Dateiaustauschs versucht sie, die ursprünglichen Dateien zurückzusetzen. Bei Stromausfall während des Imports die frische VM vor einem erneuten Versuch prüfen.

## Remote-Repo-Bootstrap (frischer Ubuntu-Host)

Vom Runner aus:
```bash
sudo /opt/borg-toolkit/bin/bootstrap-remote-repo.sh \
  --host 1.2.3.4 --port 22 --ssh-user root \
  --backup-user borgstore --repo-path /srv/borg/repo
```

Danach das Repo als SSH-Ziel hinzufügen und `repoinit.sh` ausführen.

Ja: Damit kannst du dir einen eigenen Borg-Repo-Server auf einem frischen Ubuntu-Host aufbauen (Benutzer, Verzeichnis und SSH-Zugriff werden vorbereitet).

---

## Sicherheitshinweise

- Dieses Repo ist absichtlich öffentlich.
- Niemals `/etc/borg-toolkit/env` oder andere Credential-Dateien committen.
- Verwende starke Passphrasen und schütze SSH-Keys.
- `WRITE_ONLY=1` je Repo oder `APPEND_ONLY=1` global überspringt Prune und Compact. Neue Repos werden damit per `borg init --append-only` angelegt. Bestehende Repos bleiben unverändert. Erzwinge den Schutz zusätzlich auf dem Zielserver, z. B. über einen eingeschränkten SSH-Schlüssel mit `borg serve --append-only`. Der Modus allein verhindert keine logischen Archivlöschungen. Halte weitere Offline-Kopien vor.
- Beim ersten SSH-Zugriff wird ein neuer Hostschlüssel automatisch akzeptiert. Hinterlege den geprüften Fingerabdruck möglichst vorab in der SSH-Konfiguration des Runners.
- Die Kapazitätsprognose nutzt die komprimierte Größe eindeutiger Chunks. Tatsächlicher Platzbedarf und Quoten können durch Metadaten und noch nicht freigegebene Segmente abweichen.

## Entwicklung und Tests

Zum Erzeugen des eigenständigen Installers im geprüften Git-Checkout mit sauberem Arbeitsverzeichnis

```bash
./bin/package.sh /tmp/borg-toolkit.tar.gz
./bin/build-installer.sh /tmp/borg-toolkit.tar.gz /tmp/borg-toolkit-ubuntu.run
bash /tmp/borg-toolkit-ubuntu.run --verify
```

Der CI-Job `installer` installiert auf einer frischen Ubuntu-24.04-VM, prüft die Ablehnung einer zweiten Installation und testet Anmeldung, Backup und Restore mit den echten Diensten. Das Artefakt enthält ausschließlich das Paket und die Prüfsumme. Die folgenden Tests benötigen Borg 1.x, Python mit `cryptography`, Node.js und ShellCheck.

```bash
python3 -m unittest discover -s tests
for file in web/*.js; do node --check "$file"; done
shellcheck -S warning *.sh bin/*.sh lib/*.sh tests/*.sh
unshare -Ur bash tests/integration.sh
unshare -Ur bash tests/parallel.sh
unshare -Ur bash tests/sites.sh
unshare -Ur bash tests/reliability.sh
unshare -Ur bash tests/safeguards.sh
```

Die Zugangstests mit `python3-cryptography` starten echte HTTPS-Verbindungen, prüfen die Passwortregeln und wechseln zwischen einem selbst signierten und einem von einer temporären Test-CA ausgestellten Zertifikat. `tests/sites.sh --setup` prüft mit Borg die Ersteinrichtung über die Web-API bis zum Restore.

Die Pakettests verwenden einen lokalen APT-Testkatalog und simulieren Installationen. Sie ändern keine installierten Programme. Der Versionsvergleich läuft gegen ein temporäres Git-Repository.

Optional mit installiertem Python-Playwright und Chromium den Browserdurchlauf über `CHROMIUM=/usr/bin/chromium python3 tests/browser.py` starten. Er verwendet ein temporäres Dashboard und simuliert das Vorschauergebnis. Der Standorttest prüft separat die echte Web-API mit Borg.

Der Test `safeguards.sh` prüft Filter, geschrumpfte und leere Sicherungen, fremde Repository-IDs, Archivwahl beim Restore-Test sowie die anschließende Bereinigung mit einem fremden Archiv. Der Zuverlässigkeitstest simuliert CIFS-Mount-Antworten und verwendet echte Borg-Repositories. Er ersetzt keinen Abnahmetest gegen das eigene NAS. Der Integrationstest verwendet temporäre verschlüsselte Repositories und Wegwerfdaten. Wenn Benutzer-Namensräume deaktiviert sind, kann er auf einer separaten Testmaschine als root laufen. Die Tests enthalten absichtliche Fehlerfälle, darunter ein fehlendes Ziel und einen fehlenden Restore-Pfad. Entscheidend sind der abschließende Exit-Code und die Meldung `Borg integration OK`.

---

## Lizenz

MIT (siehe LICENSE).
