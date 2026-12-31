# Maintenance · Borg Toolkit

## Später umsetzen

- [ ] Externe Ausfallüberwachung für den Backup-Server ergänzen. Ein unabhängiger Dienst soll alarmieren, wenn die VM ausfällt, der Timer stehen bleibt oder ein Standort seinen erwarteten Erfolg verpasst.
  - Getrennte Lebenszeichen für Server und erfolgreiche Sicherungen je Standort verwenden.
  - Zeitpläne, Pausen, Wartungsfenster, Zeitzone und Wiederholungen berücksichtigen.
  - Keine Dateinamen oder Inhalte an den Überwachungsdienst senden. Zugangsdaten ausschließlich auf dem Server ablegen.
  - Alarmierung und Entwarnung durch Abschalten einer Test-VM sowie einen ausgefallenen Monatslauf prüfen.

## Abnahme auf der neuen VM

- [ ] Ersten Start mit systemd prüfen, die VM neu starten und danach Timer, lokale Webanmeldung und Auftragsdienst prüfen.
- [ ] SMB mit zwei getrennten echten Freigaben testen. Netzunterbrechung provozieren, zeitversetzte Wiederholung beobachten und eine wiederhergestellte Datei mit dem Original vergleichen.
- [ ] Externes Ziel mit eigenem SSH-Schlüssel testen. Serverseitige Unveränderlichkeit und nutzbare Wiederherstellungsrechte beim Hoster prüfen.
- [ ] Aufbewahrungsregeln auf Wegwerfdaten mit der Löschvorschau vergleichen. Erst danach die Regeln für echte Sicherungen aktivieren.
- [ ] Notfallarchiv und Passphrase auf unabhängigen Medien hinterlegen. Wiederherstellung ohne die ursprüngliche VM durchspielen.
