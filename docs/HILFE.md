# Borg Toolkit · Hilfe zur Weboberfläche

[Erste Sicherung](#start) · [Zugang](#zugang) · [Standorte](#standorte) · [Quellen](#quellen) · [Einstellungen](#einstellungen) · [Restore](#restore) · [Notfallarchiv](#notfallarchiv)

## Start

1. **Standorte → Quelle einrichten**. Wähle den Ordner, dessen Daten du sichern willst. Prüfe, ob die erwarteten Dateien vorhanden sind.
2. **Standorte → Standort anlegen**. Wähle das Speicherziel, ordne die Quellen zu und speichere. Ein Entwurf allein erzeugt noch kein Backup.
3. **Standort freigeben**. Prüfe Adresse und Zugriffsrechte, bevor du mit dem Webpasswort bestätigst. Bei rsync.net übernimmt das Toolkit die Einrichtung. Bei anderen SSH-Zielen zuerst den öffentlichen Schlüssel hinterlegen. Sichere Borg-Passphrase und exportierten Schlüssel außerhalb des Servers.
4. **Backup starten**. Wähle zuerst ein einzelnes Ziel. Der manuelle Lauf behält alle Archive. Prüfe unter [Verlauf](#verlauf) Dateizahl und Originalgröße.
5. [Eine Datei wiederherstellen](#restore) und mit dem Original vergleichen. Danach unter **Standorte** den Backup-Timer aktivieren.

## Zugang

Öffne `https://IP-DER-VM:8787` im lokalen Netz `192.168.0.0/16`. Vergleiche bei einem selbst signierten Zertifikat den SHA-256-Fingerabdruck mit der Serverausgabe. Der einmalige Einrichtungscode stammt aus der Installation. Bei Verlust siehe [Webzugang einrichten](NEUSTART.md#webzugang-einrichten). Ein Zurücksetzen beendet bestehende Sitzungen.

- **Webpasswort** schützt Anmeldung und Freigaben. Wähle eine einzigartige lange Passphrase. Borg-Passphrase und NAS-Passwort haben eigene Aufgaben.
- **HTTPS** unterstützt ein selbst signiertes Zertifikat oder ein eigenes Zertifikat mit passendem privaten Schlüssel. Trage für Passkeys einen DNS-Namen ein, der im LAN zur VM auflöst. Öffne diesen Namen über HTTPS mit einem im Browser vertrauenswürdigen Zertifikat.
- **Passkeys** ergänzen die Anmeldung als zweiter Faktor. Verwende immer denselben Hostnamen. Teste eine zweite Anmeldung, bevor du die bestehende Sitzung schließt. Direkte LAN-IP-Adressen eignen sich dafür nicht.

## Standorte

| Zieltyp | Adresse oder Eingabe |
|---|---|
| [Lokaler Speicher](#lokaler-speicher) | `/srv/backups/archiv` |
| [SMB](#smb) | `//nas/Backups` |
| [NFS](#nfs) | `nas:/volume1/Backups` |
| [SSH · Custom](#ssh) | vollständige SSH-URL |
| [Hetzner Storage Box](#hetzner) | Benutzer, Host, Port 23, Pfad |
| [BorgBase](#borgbase) | kopierte SSH-URL |
| [rsync.net](#rsyncnet) | zugewiesener Host und [Schlüsselrechte](#rsyncnet) |
| [S3](#s3) | Name der rclone-Verbindung und Bucket |

**Kennung** ist der eindeutige Name für Konfiguration, Schlüssel und gegebenenfalls Zielordner. Verwende für jede Quelle und jedes Ziel eine eigene Kennung ohne Leerzeichen. **Standort oder Anbieter** ist ein frei wählbarer Anzeigetext. **Räumlich getrennte Kopie** kennzeichnet eine externe Kopie für die Übersicht. Das Toolkit kann die tatsächliche räumliche Trennung nicht überprüfen. **Ziel aktivieren** erlaubt geplante Läufe nach Freigabe. Ein pausiertes Ziel lässt sich einzeln manuell sichern.

Die Webfreigabe legt ein **neues** verschlüsseltes Repository an. Für ein bestehendes Repository erst das Profil speichern und auf der VM mit `sudo /opt/borg-toolkit/bin/activate.sh KENNUNG --existing` einbinden. Stelle die passende Borg-Passphrase und den Zugang sicher. Freigegebene Adressen sind gesperrt. Bei einem anderen Speicher einen eigenen Standort einrichten.

Weitere Reiter erklären [Quellen](#quellen), [Zeitplan und Kompression](#zeitplan), [Aufbewahrung](#aufbewahrung), [Betrieb](#betrieb) sowie [Schutz und Tests](#schutz).

## Quellen

Unter **Quelle einrichten** stehen [lokale Ordner](#lokaler-speicher), [SMB](#smb) und [NFS](#nfs) zur Wahl. Die Webeinrichtung prüft, ob mindestens eine reguläre Datei lesbar ist. Eine leere Freigabe oder fehlende Leserechte verhindern die Einrichtung. Die Stichprobe garantiert keine vollständige Lesbarkeit aller Unterordner.

**Alle konfigurierten Quellen** schließt künftig angelegte Quellen automatisch ein. Deaktiviere die Auswahl für eine feste Liste je Ziel. Unter **Ausschlüsse** gilt ein Muster pro Zeile, zusätzlich zu den Serverfiltern. `*.tmp` überspringt temporäre Dateien, `Cache` auch gleichnamige Ordner samt Inhalt. Prüfe die Ergebnisse im Archiv. **Quellen und Kopien** zählt erfolgreiche, aktuelle Sicherungen je Repository-ID. Mehrere Ordner beim selben Hoster sind kein Nachweis für unabhängige Medien.

## Lokaler Speicher

Verwende einen absoluten Unterordner auf der VM. Die Webfreigabe erlaubt standardmäßig `/srv`, `/mnt` und `/media` als Basisverzeichnisse. Eine Quelle muss vorhanden sein. Ein Ziel muss neu oder leer sein. Die Elternordner müssen gegen fremde Änderungen geschützt sein. Vermeide symbolische Links, verschachtelte Quellen und Ziele und die verwalteten Mountpunkte. Binde NAS-Freigaben über ihren eigenen Typ ein. Bei Wechselplatten den Mount separat absichern.

## SMB

1. Wähle **Quelle einrichten → SMB** oder **Standort anlegen → Zieltyp → SMB**. Trage die Freigabe als `//192.168.1.61/cloud-dataklo` ein, sofern sie auf dem NAS so heißt. Verwende keine Windows-Laufwerksbuchstaben, Unterordner oder Passwörter in der Adresse.
2. **SMB-Benutzer** ist das NAS-Konto. Gib die **Domäne** nur bei Bedarf an, beispielsweise `FIRMA` bei einem Domänenkonto. Bei einem lokalen Synology-Konto bleibt sie meistens leer. **SMB-Passwort** ist das Kennwort dieses Kontos.
3. Als **Quelle** braucht das Konto Leserechte einschließlich der Unterordner. Das Toolkit bindet die Freigabe nur lesbar ein. Als **Ziel** braucht Borg Lesen, Schreiben, Umbenennen, Löschen und funktionierende Dateisperren. Verwende eine separate Freigabe. Für die Kennung `archiv` entsteht dort ein Unterordner `archiv`.
4. Bei einem neuen Ziel führt **Speichern und weiter** zur Freigabe. Prüfe die Adresse und bestätige mit dem **Webpasswort**. Wenn du alle drei SMB-Felder leer lässt oder die anschließende Freigabe abbrichst, bleibt nur das Profil gespeichert. Über **Standort freigeben** kannst du die Daten später eingeben.

**Speicherung und Änderungen.** Das Toolkit übermittelt Zugangsdaten erst beim bestätigten Auftrag über HTTPS. Sie fehlen im JSON-Profil. Der Server benötigt für unbeaufsichtigte Mounts die Datei `/etc/borg-toolkit/creds/KENNUNG.cred` mit Eigentümer root und Modus 600. LUKS schützt sie auf dem ausgeschalteten System. Auf der entsperrten VM kann root sie lesen. Das [Notfallarchiv](#notfallarchiv) enthält die verwalteten Zugangsdaten.

**Webfreigabe deaktiviert?** Ersetze `KENNUNG` durch den Namen der Quelle oder des Ziels. Lege neue Zugangsdaten auf der VM mit `sudo /opt/borg-toolkit/bin/smb-credentials.sh KENNUNG` an. Ändere vorhandene Daten mit `sudoedit /etc/borg-toolkit/creds/KENNUNG.cred`. Erst beim nächsten echten Mount wird die neue Anmeldung geprüft. Laufende Sicherungen vor dem Aushängen beenden lassen. Bei einer teilweise eingerichteten Verbindung mit vorhandenen Zugangsdaten die Felder beim erneuten Freigeben leer lassen.

## NFS

Verwende den vollständigen Exportpfad, etwa `192.168.1.61:/volume1/cloud-dataklo`. Bei Synology den tatsächlich angezeigten Mount-Pfad der Freigabe in DSM prüfen. Erlaube der IP der Backup-VM den Zugriff. Für die Quelle genügen Leserechte. Beim Ziel muss die zugeordnete Identität einen Unterordner anlegen und darin Dateien ändern und entfernen dürfen. Prüfe bei Zugriffsfehlern die NFS-Berechtigungen, Benutzerzuordnung und Ordnerrechte. Das SMB-Passwort spielt bei NFS keine Rolle.

## SSH

Unter **SSH-Endpunkt → Custom** eine vollständige Adresse wie `ssh://backup@nas.example.org:22/./borg/archiv` einfügen. `/./` bezieht sich auf das SSH-Home. Der SSH-Server muss eine kompatible Borg-1.x-Version bereitstellen.

1. Kennung vergeben und **Öffentlichen SSH-Schlüssel abrufen**. Mit dem Webpasswort bestätigen. Nur die öffentliche Zeile `ssh-ed25519 …` beim Anbieter hinterlegen. Der private Schlüssel bleibt auf der VM.
2. **Zurück zum Standort**, Eingaben kontrollieren und speichern. Vor der ersten Verbindung den SSH-Hostschlüssel über einen vertrauenswürdigen Kanal prüfen. Das Toolkit merkt sich unbekannte Hosts beim ersten Zugriff.
3. **Standort freigeben** und eine Testsicherung durchführen. Bei Fehlern zuerst Host, Port, Pfad und Zuordnung des Schlüssels prüfen.

## Hetzner

Für die **Hetzner Storage Box** SSH-Unterstützung aktivieren. Verwende die tatsächlich zugewiesenen Daten. Beispiel mit Benutzer `u12345`, Host `u12345.your-storagebox.de`, Port `23` und Pfad `./borg/borg-toolkit/repo`. Prüfe den vorgeschlagenen Host insbesondere bei Unterkonten. Hinterlege den [öffentlichen Schlüssel](#ssh) beim richtigen Storage-Box-Konto. Der Port für Borg ist hier 23.

## BorgBase

Kopiere die vollständige SSH-Adresse aus dem Repository bei BorgBase in **Zieladresse**, etwa `ssh://abc123@abc123.repo.borgbase.com/./repo`. Weise dem Repository den [öffentlichen Schlüssel](#ssh) zu. Bei einem bereits initialisierten Repository die Anleitung für [bestehende Standorte](#standorte) beachten.

**Append-Only Access** bei BorgBase beschränkt den Schlüssel beim Anbieter. Aktiviere auch die gleichnamige Option im Toolkit, damit die Bereinigung entfällt. Diese Schlüssel können alte Daten nicht bereinigen. Bewahre einen getrennten Verwaltungszugang mit Löschrechten sicher auf.

## rsync.net

Übernimm den zugewiesenen Host aus den Kontodaten. Beispiel mit Benutzer `12345`, Host `ch-s011.rsync.net`, Port `22` und Pfad `backup-server01`. Alternativ `12345@ch-s011.rsync.net:backup-server01` ins Feld **Benutzer** einfügen. Für jedes weitere Repository einen anderen relativen Pfad wählen. Das Toolkit verwendet auf `*.rsync.net` automatisch `borg14`.

### Automatische Einrichtung ab RC22

1. Falls das benötigte Paket nach dem Update fehlt, auf der VM `sudo apt-get update && sudo apt-get install -y python3-paramiko` ausführen. Für die Einrichtung muss die Webfreigabe aktiv sein. Erlaube vorübergehend Passwortanmeldung und Schreiben in `.ssh` beim Anbieter.
2. Standort speichern. Im Freigabedialog das **rsync.net-Kontopasswort** und den **SHA256-Fingerabdruck des SSH-Hosts** eintragen. Den Fingerabdruck über einen unabhängigen Kanal beim Anbieter bestätigen lassen, etwa über den Kundensupport. Bei Abweichung die Verbindung prüfen. Nur der bestätigte Host erhält das Passwort. Das separate **Webpasswort** autorisiert den Auftrag.
3. **Vorhandene Schlüssel prüfen** liest per SFTP die Datei `.ssh/authorized_keys`. Die Ansicht zeigt die Anzahl weiterer erkannter Einträge und bis zu 20 SHA256-Fingerabdrücke. Sie ändert keine Schlüssel. Vergleiche bei Bedarf auf der jeweiligen VM mit `sudo ssh-keygen -lf /etc/borg-toolkit/ssh-keys/KENNUNG_ed25519.pub`. Die Liste belegt keine letzte Nutzung. Vor dem Entfernen beim Anbieter andere Server und Notfallzugänge prüfen. Das Toolkit löscht keine Schlüssel.
4. **Repository erstellen** erzeugt ein Schlüsselpaar je Kennung oder verwendet das vorhandene. Nur der öffentliche Schlüssel wird bei Bedarf angehängt. Danach prüft das Toolkit eine neue SSH-Verbindung allein mit dem Schlüssel. Bei einem Fehler kann der Eintrag bereits vorhanden sein. Erneutes Einrichten mit derselben Kennung vermeidet doppelte Einträge. Nach erfolgreicher Einrichtung den Zugang einschränken.
5. Der bestätigte Hostschlüssel liegt neben dem privaten Schlüssel auf der VM. Bei einem Hostschlüsselwechsel zuerst die Änderung beim Anbieter prüfen. Das Kontopasswort bleibt aus den gespeicherten Einstellungen und dem Export heraus.

**Empfohlene Rechte nach erfolgreicher Einrichtung**. Prüfe, ob die jeweilige Option für den Schlüssel oder das gesamte Konto gilt.

| Anzeige im Kundenbereich | Auswahl | Wirkung |
|---|---|---|
| Writing to .ssh dir | **Disabled** | Der Backup-Zugang soll keine weiteren Schlüssel eintragen können. |
| Writing to filesystem | **Enabled** | Borg muss das Repository anlegen, sperren und aktualisieren können. Das erlaubt grundsätzlich auch Löschungen. |
| Password authentication | **Disabled**, erst nach erfolgreichem Schlüsseltest | Vorher einen unabhängigen Verwaltungszugang sicherstellen. Bei kontoweiter Änderung auch andere Benutzer und Dienste prüfen. |

Lass den bisherigen Zugang offen, bis du mit dem Toolkit eine Sicherung und einen Restore getestet hast. Prüfe separat, welche schreibgeschützten Snapshots dein Tarif bietet. Schreibrechte allein bieten keinen Append-only-Schutz. [Borg bei rsync.net](https://www.rsync.net/products/borg.html)

## S3

Experimentelles Zusatzziel über rclone. Richte Remote, Zugangsdaten, Cache und Mount auf dem Server ein. Verwende `remote:bucket/repo` und gib das Ziel auf der VM frei. Prüfe den abgeschlossenen Upload und teste eine Wiederherstellung mit frischem Cache. Ein erfolgreiches lokales Archiv allein belegt keinen vollständigen Upload. Prüfe vor Bereinigungen die Löschregeln des Object Stores. Verwende eine weitere unabhängige Kopie.

## Zeitplan

| Feld | Entscheidung |
|---|---|
| Sicherungsprofil | Setzt Rhythmus, Kompression und Blockgröße vor. Prüfe danach die Einzelwerte. |
| Rhythmus, Tag, Uhrzeit | Die Serverzeit gilt. Stündlich, täglich, an bestimmten Wochentagen, wöchentlich, monatlich oder nur manuell. Fehlt der gewählte Monatstag, gilt der letzte Tag des Monats. |
| Vorheriger Lauf aktiv | **Nachholen** fasst verpasste Termine zu einem Nachlauf zusammen. **Verwerfen** überspringt sie. Der aktive Lauf bleibt bestehen. |
| Kompression | Serverwert übernehmen oder je Ziel wählen. LZ4 ist schnell. Zstd 3 eignet sich zum Einstieg. Hohe Stufen kosten mehr CPU und Zeit. Vergleiche Dauer und Platzgewinn über mehrere Läufe. |
| Deduplizierung | Borg erkennt gleiche Blöcke innerhalb eines Repositorys automatisch. Standard entspricht etwa 2 MiB, fein 512 KiB, sehr fein 128 KiB im Mittel. Kleinere Blöcke erhöhen RAM- und Metadatenbedarf. Ein Wechsel kann vorübergehend mehr Platz kosten. |
| Upload-Limit | Pro SSH-Ziel in KiB/s. 0 bedeutet unbegrenzt. 1.024 KiB/s entsprechen etwa 8,4 Mbit/s. Bei parallelen Läufen die Limits addieren und Reserve für Telefonie und VPN lassen. |

## Aufbewahrung

- **Letzte** behält die jüngsten Archive. **Täglich, wöchentlich, monatlich, jährlich** schützen weitere passende Stände dieses Hosts. Beispiel mit 7 täglichen und 4 wöchentlichen Ständen. Die tatsächliche Zahl hängt von den vorhandenen Archiven ab.
- **Alle Werte 0** behält bei einem Webprofil alle Archive. Prüfe vor dem Aktivieren die **Löschvorschau**. Sie zeigt den aktuellen Stand. Nach der nächsten erfolgreichen regulären Sicherung kann die Auswahl anders ausfallen.
- **Löschschutz** setzt die Bereinigung im Toolkit aus. **Append-only** wird bei der Einrichtung festgelegt. Beschränke zusätzlich den Zugang beim Hoster. Wer den Speicher direkt verwalten kann, kann unter Umständen trotzdem Daten entfernen.

## Betrieb

- **Maximale Kapazität** in dezimalen GB. 0 verwendet den Serverwert oder das Dateisystem. Trage bei fehlender Quote den gebuchten Speicher ein. Das ist eine Anzeige- und Warngrenze.
- **Weitere Versuche** und **Abstand in Minuten** bestimmen, wie oft das betroffene Ziel nach einem Fehler erneut gesichert wird. 0 Versuche schaltet Wiederholungen ab. Der Backup-Timer muss aktiv sein.
- **Borg-Checkpoint** bestimmt den Abstand zwischen Zwischenständen. Nach einem Verbindungsabbruch kann ein neuer Versuch bereits gesicherte Blöcke wiederverwenden. Borg durchsucht die Quellen erneut. Bei erschöpften Versuchen Verbindung prüfen und das Ziel manuell starten.

## Schutz

**Mindestens Dateien** ist eine feste Untergrenze für das gesamte Ziel. **Weniger Dateien** und **Weniger Daten** beziehen sich auf den letzten erfolgreichen Lauf desselben Ziels. Für die Daten zählt die Originalgröße vor Kompression und Deduplizierung. 0 deaktiviert die jeweilige Grenze. Bei zuletzt 1.000 Dateien und 50 % Rückgang gilt ein Lauf mit 500 oder weniger Dateien als Fehler. Das Archiv bleibt erhalten, die Bereinigung entfällt. Prüfe Freigaben, Filter und beabsichtigte Löschungen, bevor du die Grenze änderst.

- **Erreichbarkeit** schaltet die regelmäßige Zielprüfung ein. Das Intervall steht unter [Einstellungen](#einstellungen).
- **Automatischer Restore-Test** prüft eine wiederhergestellte Datei per SHA-256. Die zweite Variante liest zusätzlich das ganze Archiv probeweise. Die maximale Dateigröße begrenzt die Stichprobe in MiB. Abstand 0 prüft nach jedem Erfolg, **Aus** deaktiviert den Test.
- **Externer Restore** schreibt die regulären Dateiinhalte auf eine separate Freigabe und liest sie zum Vergleich erneut. **Borg-Datenprüfung** prüft das Repository mit `borg check --verify-data`. Starte zum Beispiel mit 30 und 90 Tagen. Hier deaktiviert 0 die jeweilige Prüfung. Plane Zeit für die umfangreichen Tests ein, währenddessen warten Backups. [Testfreigabe einrichten](../README.md#usb-platte-an-der-synology).

## Einstellungen

| Einstellung | Bedeutung |
|---|---|
| Darstellung | System, hell oder dunkel. Die Wahl gilt für diesen Browser. |
| Parallele Ziele | Nacheinander, begrenzte Anzahl oder alle. Mehrere Sicherungen teilen sich Bandbreite, Leselast und Speicher. |
| Startabstand und Lastgrenze | Beispielsweise zwei parallele Ziele mit fünf Minuten Abstand und 90 %. Ab einer Ein-Minuten-Last von 0,9 je CPU wartet der nächste parallele Start. Das begrenzt keine laufenden Prozesse. 0 deaktiviert die jeweilige Grenze. |
| Standardkompression | Gilt für Ziele ohne eigene Auswahl. Siehe [Zeitplan](#zeitplan). |
| Überfälliges Backup | Warnschwelle für tägliche Ziele. Bei Wochen- und Monatszielen zählen Stunden über 24 als Toleranz ab Termin. |
| Erreichbarkeit | Prüfintervall in Minuten für Quellen und überwachte Ziele. 0 deaktiviert die regelmäßige Messung. |
| Versions- und Paketprüfung | Intervalle in Tagen. 0 deaktiviert die jeweilige Automatik. [Updates installieren](#updates). |
| Meldungen der Überwachung | Meldet unter anderem Ausfälle und Entwarnungen über die konfigurierten Kanäle. [SMTP einrichten](#e-mail). |
| Serverwerte übernehmen | Entfernt die lokalen Vorgaben im Formular. Prüfe die Vorschau und speichere. Individuelle Standortregeln bleiben bestehen. |
| Verwaltung | [Standort entfernen](#entfernen) oder [Notfallarchiv übertragen](#notfallarchiv). |

## E-Mail

**Einstellungen → SMTP einrichten** versendet ausschließlich ausgehende Nachrichten. Verwende den SMTP-Host deines Anbieters, STARTTLS auf Port 587 oder direktes TLS auf 465 gemäß Anbieter. Trage bei Bedarf Benutzer und App-Passwort, die erlaubte Absenderadresse und die Empfänger ein. Aktiviere Fehlerbenachrichtigungen und bei Bedarf Warnungen. Speichere mit dem Webpasswort, sende eine Testmail und prüfe den Empfang einschließlich Spamordner. Die Annahme durch den SMTP-Server garantiert keine Zustellung.

## Systemcheck

Prüfe zuerst die Erreichbarkeit. Wenn alle Ziele gleichzeitig fehlen, kontrolliere Netzwerk und DNS. Bei einem einzelnen Ausfall prüfe die Adresse, Berechtigungen und Freigabe. Ein erreichbarer SSH-Port allein belegt kein lesbares Archiv. Der Systemcheck kann Freigaben einbinden. Für einen Datenbeleg nutze [Restore](#restore) und [Schutz](#schutz). Beim Pausieren der Automatik laufen bereits gestartete Jobs weiter. Beim Aktivieren können fällige Sicherungen sofort starten.

### Updates

**Toolkit** prüft die GitHub-Version. Bei einem neuen Stand ist die neueste Variante vorausgewählt. Über die andere Versionswahl kannst du eine angebotene Revision gezielt auswählen. Vor dem Wechsel ein aktuelles Notfallarchiv sichern. Der Webdienst startet neu, melde dich danach wieder an.

**Systemupdates** prüfen die Ubuntu-Pakete. Wähle die Backup-Werkzeuge oder das gesamte System, kontrolliere die Paketvorschau und bestätige erst dann. Plane ein Wartungsfenster und prüfe anschließend die Dienste und einen möglichen Neustartbedarf.

## Verlauf

Öffne einen Lauf für die Ergebnisse pro Ziel. **Originalgröße** ist die Datenmenge vor Kompression, **komprimiert** die gepackte Größe und **neu gespeichert** der zusätzliche Platz nach Deduplizierung. Große Originaldaten können nur wenige neue Blöcke verursachen. Laufzeitprognosen sind Schätzungen. Bei Fehlern zuerst den betroffenen Schritt und dann auf der VM das Journal der Runner-Dienste prüfen.

## Speicher

**Speicher messen** liest die Repository-Metadaten. Vergleiche Wachstum und verbleibende Kapazität über mehrere Messungen. Fehlt die Quote, trage sie unter [Betrieb](#betrieb) ein. Teilen sich mehrere Repositorys ein Konto, ist der freie Platz ebenfalls geteilt. Vergleiche die Anzeige mit der Gesamtnutzung beim Anbieter.

## Restore

1. Standort auswählen, Archive laden und auf Datum sowie Namen achten. Auch ältere Archive lassen sich testen.
2. Dateien auswählen und zunächst einen Probelauf ausführen. Für eine echte Wiederherstellung freien Platz auf der VM prüfen. Der Web-Restore schreibt in ein eigenes Verzeichnis unter `/var/lib/borg-toolkit/restores/`. Vergleiche das Ergebnis, bevor du Dateien zurückkopierst.
3. **Archiv extern testen** nutzt den [separaten Test-Mount](../README.md#usb-platte-an-der-synology). Die Testdateien werden nach der Prüfung entfernt. Der Test prüft Dateiinhalte, keine Originalpfade, Rechte oder Anwendungskonsistenz. Nach einem Abbruch können Testdateien übrig bleiben.

## Notfallarchiv

**Profile exportieren** erzeugt JSON für Standortregeln und Webeinstellungen einschließlich Zieladressen. Zugangsdaten, Schlüssel und Quellkonfigurationen fehlen. Behandle auch die Adressen vertraulich. **Profile importieren** zeigt die Änderungen vor der Übernahme.

**Notfallarchiv** sichert zusätzlich die verwalteten Zugangsdaten, Schlüssel und Konfigurationen verschlüsselt. Folge dem angezeigten SSH-Befehl. Bewahre die Wiederherstellungsphrase getrennt vom Paket auf. Importiere nur ein eigenes geprüftes Paket auf einer frischen, verschlüsselten VM. Bestätige den Import über SSH und teste Backup und Restore vor Aktivierung der Timer. Die eigentlichen Backup-Daten verbleiben in den Repositorys. [Anleitung und Grenzen](../README.md#notfallarchiv).

## Entfernen

Unter **Einstellungen → Danger** mit dem Webpasswort entsperren, Standort auswählen und das Entfernen erneut bestätigen. Dies entfernt die Konfiguration aus dem Toolkit. Die Archive auf dem Speicher bleiben bestehen. Bewahre Schlüssel und Passphrase auf, solange du auf die Archive zugreifen möchtest. Für eine vorübergehende Unterbrechung genügt es, das Ziel zu pausieren.

## Ressourcen

Unter **Einstellungen** wählst du die globale Kompression. Unter **Standorte → Bearbeiten** kannst du sie übernehmen oder je Ziel ersetzen. Die Vorschau zeigt den Borg-Parameter. `none` spart CPU, `lz4` ist schnell und `zstd,1` bis `zstd,22` tauschen mit steigender Stufe meist mehr CPU und Speicher gegen kleinere Archive. Starte mit Stufe 3. **Automatische Kompressionsprüfung** aktiviert Borgs eigene Vorauswahl, etwa `--compression auto,zstd,19`. Nur wenn ein schneller LZ4-Test Komprimierbarkeit zeigt, versucht Borg Zstd. Der Parameter beschreibt die Strategie, das Ergebnis kann pro Block variieren. Die Einstellung gilt ab dem nächsten Lauf für neue Blöcke. Deduplizierte Blöcke, alte Archive und Chunking bleiben unverändert. Es erfolgt kein automatisches `borg recreate`.

### Start und Prioritäten

- Das Dashboard trennt die gemessene CPU-Auslastung von der Ein-Minuten-Last. Letztere enthält auch wartende Prozesse. Beide Grenzen sowie der Startabstand wirken bei weiteren parallelen Starts. Der erste Job darf auch bei hoher CPU-Last starten.
- Das RAM-Minimum in dezimalen GB und der maximale Belegungsanteil gelten schon beim ersten Start. Die Zusatzreserve erhöht das Minimum für weitere Jobs. Grundlage ist Linux MemAvailable, begrenzt durch sichtbare cgroup-v1/v2-Limits. Die Messung kann je Dienst abweichen. Es wird kein RAM fest reserviert.
- Bei RAM-Mangel kannst du warten oder das Ziel sofort als fehlgeschlagen melden. Die Warteschlange prüft freie Slots, Startabstand, Last, RAM, externes Budget und lokale Zielsperren. Andere Ziele können pausierte oder lokal gesperrte Ziele überholen. Borg prüft zusätzlich selbst die Repository-Sperre. Fremde Sperren werden nie aufgebrochen.
- Das Zeitlimit zählt ab der ersten Startprüfung je Ziel. 0 behält das bisherige Verhalten bei, mit neuen CPU-, RAM- oder Bandbreiten-Startgrenzen gilt dann eine Stunde. Setze bei langen seriellen Sicherungen einen entsprechend höheren Wert. Ein Timeout markiert das wartende Ziel als Fehler. Laufende Backups bleiben aktiv.
- Ein höherer nice-Wert senkt die Priorität. Negative Werte erfordern zusätzliche Rechte. I/O-Priorität gilt global oder je Ziel. Normal und Niedrig verwenden ionice Best Effort 4 und 7. Idle kann bei hoher Dauerlast stark verzögern. Die Wirkung hängt vom Linux-Scheduler ab.
- Für Telegram und E-Mail zuerst die gewünschten Versandwege einrichten. Wähle CPU-Dauerlast, RAM-Warnung, Zeitüberschreitung, Steuerungsfehler und Entwarnung einzeln aus. Die RAM-Warnschwelle kann vor der Startgrenze liegen. Die Sperrzeit gilt je Ereignis. Für regelmäßige Messungen den Überwachungstimer aktiviert lassen.

### Beispiel für 75 Mbit/s Upload

Setze das Grundlimit auf 70 Mbit/s. Füge Montag bis Freitag 08:00–18:00 Uhr mit 50 Mbit/s hinzu. Außerhalb dieser Zeit teilen sich die externen Ziele 70 Mbit/s. Das erste passende Fenster gewinnt. Ein Fenster über Mitternacht zählt zum Starttag in Serverzeit. 0 bedeutet unbegrenzt. Die Pause verhindert nur neue externe Starts. Zeitfenster wechseln auch während laufender Übertragungen. Geänderte Einstellungen gelten ab dem nächsten Lauf.

- SSH-Ziele der Klassen Internet und VPN teilen ein gemeinsames Budget. Wähle Lokal für interne SSH-Ziele. Andere Speichertypen sind ausgenommen. Eine Mindestbandbreite pro Start prüft rechnerisch das Zeitfensterlimit geteilt durch die Anzahl externer Jobs einschließlich des neuen Jobs. Sie garantiert keinen Durchsatz.
- Das zusätzliche Ziellimit verwendet Borgs `--upload-ratelimit` in ganzen KiB/s. 50 Mbit/s entsprechen abgerundet 6103 KiB/s, 1 MiB/s entspricht 1024 KiB/s.
- Ein gemeinsamer Linux-Prozesslock regelt den Datenstrom vor SSH für alle parallelen Sicherungen des Laufs. Eine systemweite Regel über `tc` könnte bestehende Warteschlangen und andere Dienste beeinflussen. Das Toolkit verändert weder qdisc noch Firewall. Für SSH, TCP, VPN und andere Dienste Reserve einplanen. Das Dashboard misst den gesamten Netzwerkverkehr über alle Schnittstellen außer Loopback. Virtuelle Schnittstellen können Verkehr mehrfach zählen.
