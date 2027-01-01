# Maintenance · Borg Toolkit

## RC19 (einschließlich RC18)

- [x] Manueller und rotierender externer Inhaltsvergleich per SHA-256 auf einer administrativ gemounteten SMB-/NFS-Freigabe. Prüfprotokoll und Bereinigung eigener Testdateien.
- [ ] Auf der echten Synology-USB-Freigabe testen. Mount-Verwaltung im Web, Prüfung von Dateisystem-Metadaten und Zeitfenster für lange Tests ergänzen.
- [ ] Zeitabhängige globale Bandbreitenlimits ohne UniFi.

## RC16

- [x] Neueste verfügbare Revision beim Update vorauswählen und die manuelle Wahl älterer Revisionen beibehalten.
- [x] SSH-Endpunkte für Custom, Hetzner Storage Box, BorgBase mit Append-Only Access und rsync.net ergänzen. Eingaben beim SSH-Schlüsselabruf erhalten und Einrichtung in der README dokumentieren.

## RC15

- [x] Verschlüsseltes Notfallarchiv, Import auf einem leeren Host, LUKS-Prüfung bei Installation und Import sowie Übertragung per HTTPS mit lokaler Freigabe.
- [ ] Abnahme auf der eigenen VM mit echten Netzwerkzielen. Bestehende unverschlüsselte VMs brauchen weiterhin eine verschlüsselte Neuinstallation. Auf der entsperrten VM sind Dateien für berechtigte Prozesse lesbar.

## RC22

- [x] **rsync.net automatisch einrichten**
  1. Beim Anlegen Benutzername und maskiertes rsync.net-Kontopasswort abfragen. Webpasswort und Borg-Passphrase getrennt halten.
  2. SSH-Hostschlüssel vor der Anmeldung prüfen. Das Kontopasswort nur zur Einrichtung verwenden, weder speichern noch protokollieren.
  3. Pro Standort ein Schlüsselpaar erzeugen oder das vorhandene wiederverwenden. Nur den öffentlichen Schlüssel automatisch auf dem rsync.net-Server hinterlegen, ohne Anzeige oder manuelles Kopieren. Bestehende Einträge erhalten und Duplikate vermeiden. Der private Schlüssel bleibt auf der VM.
  4. In einer neuen Verbindung die Anmeldung ausschließlich per Schlüssel testen. Erst bei Erfolg freigeben. Bei gesperrter Passwortanmeldung oder fehlendem Schreibrecht für `.ssh` konkrete Hinweise geben. Unbeaufsichtigte Folgezugriffe testen und Hilfe aktualisieren.
- [x] Vorhandene Schlüssel vor der Freigabe anhand von Fingerabdrücken prüfen und Duplikate vermeiden.

## Offen nach RC22

- [ ] rsync.net mit einem echten Testkonto abnehmen. SFTP-Rechte, erneute Anmeldung, Backup und Restore prüfen.
- [ ] Schlüsselverwaltung für bestehende Standorte mit gesonderter Bestätigung für die Entfernung einzelner veralteter Schlüssel planen. Keine automatische Löschung aufgrund fehlender lokaler Zuordnung.
- [ ] **Append-only** Zusätzlich zu `borg init --append-only` beim Anlegen serverseitig durchsetzen, dass der Backup-Zugang bestehende Daten nicht endgültig löschen kann. Je Anbieter auch direkte Dateizugriffe berücksichtigen und Verwaltungsrechte getrennt halten. Falls nicht nachweisbar, keine Freigabe als löschgeschütztes Ziel. An einem Wegwerf-Repository Löschversuche und Wiederherstellung älterer Stände testen.
- [ ] **Kompression** Im Zeitplan und in der Hilfe erklären, dass eine Änderung beim nächsten Lauf für neu gespeicherte Blöcke gilt. Bestehende Archive und wiederverwendete Blöcke bleiben unverändert.

## Später umsetzen

- [ ] **Priorität: vollständiger und verschlüsselter Host-Umzug.** Einen portablen Export/Import erstellen, der einen frischen Host vollständig einrichtet: Toolkit- und Webprofile, Quellen und Ziele, Zeitpläne, Hooks, Borg-Passphrase und Repo-Keys, SSH-/SMB-/S3-Zugangsdaten sowie Mail- und HTTPS-Zugangsdaten. Nicht übertragbare, hostgebundene Identitäten klar kennzeichnen und beim Import sicher neu einrichten lassen. Der Recovery-Export muss mit einer unabhängigen, vom Nutzer verwahrten Wiederherstellungsphrase authentifiziert verschlüsselt sein; Dateimodus 600 allein reicht nicht. Geheimnisse auf der VM verschlüsselt speichern und nur zur Verwendung im Speicher entschlüsseln. Import auf einer sauberen VM einschließlich Sicherung und Restore ohne Zugriff auf den alten Host testen; keine unverschlüsselten Export- oder temporären Geheimnisdateien zurücklassen.
- [x] Quellen beim Anlegen und vor dem ersten Backup zuverlässig prüfen. Für NFS, SMB und lokale Quellen Erreichbarkeit, Mountstatus, Verzeichnisauflistung und tatsächliche Lesbarkeit testen; leere Quellen verständlich kennzeichnen und aussagekräftige Fehler anzeigen, statt eine nicht nutzbare Quelle als eingerichtet zu melden.
- [x] Die Schutzgrenzen gegen unvollständige Backups verständlicher erklären. Direkt bei den Feldern „Mindestens Dateien“, „Weniger Dateien (%)“ und „Weniger Daten (%)“ erläutern, dass Prozentwerte mit dem letzten erfolgreichen Lauf vergleichen, was als Datenmenge zählt, wie „0“ wirkt und dass bei Auslösung der Lauf fehlschlägt und die Archivbereinigung ausbleibt. Ein konkretes Zahlenbeispiel anzeigen.
- [ ] Backup-Statistiken erweitern und verständlich darstellen: je Ziel Originalgröße, Borg-Kompressionsgröße, deduplizierte bzw. neu ins Repository geschriebene Größe, Dateizahl, Laufzeit und daraus abgeleitete Kompressions-/Deduplizierungsquote sowie Durchsatz anzeigen. Werte im Verlauf speichern und Trends über mehrere Läufe grafisch vergleichen; klar erklären, dass neu gespeicherte Bytes nicht der Gesamtgröße des Archivs entsprechen.
- [x] Grobe Restlaufzeit während eines laufenden Backups aus den letzten erfolgreichen Laufzeiten je Ziel schätzen, parallele Jobs berücksichtigen und bei fehlenden Vergleichsläufen oder bereits überschrittener üblicher Laufzeit keine verlässliche ETA behaupten.
- [x] Verwaltungsänderungen während laufender Archivierungen ermöglichen. Quellen und Repositories sollen sich parallel zu einem Backup anlegen und konfigurieren lassen, ohne den laufenden Auftrag zu blockieren oder dessen verwendete Konfiguration zu verändern; Löschungen und Änderungen an bereits verwendeten Einträgen sicher behandeln.
- [x] Gefährliche Verwaltungsaktionen in den Einstellungen bündeln: „Standort entfernen“ aus der Standortansicht herausnehmen und oben einen klar markierten Bereich „Danger“ anbieten. Vor dem Zugriff auf diese Aktionen Passwort erneut abfragen und Löschungen zusätzlich verständlich beschreiben und bestätigen lassen.
- [x] Dunkelmodus für die Weboberfläche ergänzen. Manuelle Auswahl in den Einstellungen anbieten und optional die Systemeinstellung des Browsers übernehmen; Auswahl dauerhaft und barrierearm mit ausreichendem Kontrast darstellen.
- [ ] DNS-Namen bei HTTPS-Zertifikaten einfacher unterstützen: Beim selbst signierten Zertifikat einen zusätzlichen DNS-Namen als SAN eintragen lassen. Zusätzlich optional Let’s-Encrypt-Zertifikate per DNS-01 beziehen und automatisch erneuern können, ohne eingehende Ports 80 oder 443 freizugeben. Hetzner-DNS-API als erste DNS-Anbieterintegration vorsehen; API-Zugangsdaten sicher speichern und auf die nötigen DNS-Rechte begrenzen. Für interne Nutzung muss der DNS-Name im LAN zur VM auflösen. Passkey-Hostnamen an den konfigurierten Zertifikatsnamen binden.
- [x] Geplante Integritätsprüfungen pro Repository ergänzen: `borg check` mit frei konfigurierbarem Intervall; die ressourcenintensive Datenprüfung mit `--verify-data` separat und optional planbar. Ergebnisse und Laufzeit in der Weboberfläche anzeigen und Parallelität mit Backups berücksichtigen.
- [ ] S3/Rclone-Repository erst dann als erfolgreich melden, wenn ausstehende VFS-Cache-Schreibvorgänge nachweislich zum Remote abgeschlossen sind. Flush-/Uploadfehler erkennen und vor `prune` oder `compact` als Fehler behandeln.
- [ ] Rclone-VFS-Cache pro S3-Ziel konfigurierbar begrenzen, insbesondere `--vfs-cache-max-size` und `--vfs-cache-min-free-space`; Werte validieren und Cache-Auslastung sowie Upload-Rückstand überwachen.
- [ ] Vor jedem S3-Backup den Mount belastbar prüfen: tatsächlichen Rclone-Mount und erwarteten Remote identifizieren, nicht nur den lokalen Mountpunkt; bei fehlendem oder falschem Remote Backup und Bereinigung stoppen.
- [ ] Anwendungskonsistente Sicherungen ermöglichen. Sichere, dokumentierte Vor- und Nachlauf-Hooks oder Integrationen für Datenbanken und andere laufende Dienste anbieten, damit vor dem Backup konsistente Dumps oder Snapshots erstellt und temporäre Zustände danach zuverlässig beendet werden.
- [ ] Automatisierte Wiederherstellungsproben mit Prüfsummen ergänzen: ausgewählte Dateien regelmäßig über einen frischen S3/Rclone-Mount mit leerem VFS-Cache in einen isolierten temporären Ordner zurückspielen, Inhalte gegen Prüfsummen vergleichen, Ergebnis und Abweichungen anzeigen und Testdaten nach erfolgreicher Prüfung sicher entfernen.
- [ ] S3 Object Lock/WORM-Verhalten dokumentieren und absichern. Vor Aktivierung prüfen, wie Aufbewahrungsfristen und Unveränderlichkeit mit `borg prune` und `borg compact` zusammenwirken; inkompatible Löschläufe verhindern und verständlich melden, statt Wiederholungsfehler zu erzeugen.
- [ ] Externe Ausfallüberwachung für den Backup-Server ergänzen. Ein unabhängiger Dienst soll alarmieren, wenn die VM ausfällt, der Timer stehen bleibt oder ein Standort seinen erwarteten Erfolg verpasst.
  - Getrennte Lebenszeichen für Server und erfolgreiche Sicherungen je Standort verwenden.
  - Zeitpläne, Pausen, Wartungsfenster, Zeitzone und Wiederholungen berücksichtigen.
  - Keine Dateinamen oder Inhalte an den Überwachungsdienst senden. Zugangsdaten ausschließlich auf dem Server ablegen.
  - Alarmierung und Entwarnung durch Abschalten einer Test-VM sowie einen ausgefallenen Monatslauf prüfen.

## Abnahme auf der neuen VM

- [ ] Ersten Start mit systemd prüfen, die VM neu starten und danach Timer, lokale Webanmeldung und Auftragsdienst prüfen.
- [ ] SMB mit zwei getrennten echten Freigaben testen. Netzunterbrechung provozieren, zeitversetzte Wiederholung beobachten und eine wiederhergestellte Datei mit dem Original vergleichen.
- [x] Hetzner Storage Box als externes SSH-Ziel getestet (vom Nutzer bestätigt).
- [ ] Aufbewahrungsregeln auf Wegwerfdaten mit der Löschvorschau vergleichen. Erst danach die Regeln für echte Sicherungen aktivieren.
- [ ] Notfallarchiv und Passphrase auf unabhängigen Medien hinterlegen. Wiederherstellung ohne die ursprüngliche VM durchspielen.
