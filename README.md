# borg-toolkit

Ein kleines, praxisorientiertes Bash-Toolkit für **verschlüsselte Borg-Backups** von lokalen Pfaden oder gemounteten Quellen zu **mehreren Repositories** (SSH / SMB / NFS / S3 via rclone), mit:

- **Telegram-Benachrichtigungen** (mehrere Empfänger)
- **Locking** (verhindert parallele Läufe)
- **Retention-Pruning** (within/täglich/wöchentlich/monatlich)
- **Healthchecks** (warnen, wenn das Backup zu alt ist)
- **Reporting** (Laufzeit, Delta-Größe, Repo-Größen, neueste Archive)
- **Pre-/Post-Hooks** (z. B. DB-Dumps)
- **Optionale rclone-Mounts** als systemd-Services für S3-Repos
- **Remote-Repo-Bootstrap** für einen frischen Ubuntu-Host (per SSH)

> Dieses Repository kann sicher öffentlich sein. **Geheimnisse liegen ausschließlich in `/etc/borg-toolkit/env`** auf deinem Runner und werden nie committed.
>
> Hinweis: Bisher wurden **BorgBase**, **Hetzner Storage Box** und **NFS** vor allem beim **Anlegen/Initialisieren von Repos** getestet (noch nicht vollumfänglich).
>
> **Noch nicht vollumfänglich getestet:** kompletter Restore-Flow inkl. Config-Export und anschließendem Import auf einem neuen System.

---

## Empfohlener Repository-Name + Beschreibung

**Namensideen**
- `borg-toolkit`
- `borg-backup-toolkit`
- `borg-multi-target-backup`
- `proxmox-borg-backup-runner`

**Kurzbeschreibung (GitHub „About“)**
> Verschlüsselte Borg-Backups von SMB-Quellen zu mehreren Zielen (SSH/SMB/S3 via rclone) mit Telegram-Benachrichtigungen, systemd-Timern, Retention-Pruning, Healthchecks und Restore-Tools.

---

## Voraussetzungen (Runner)

- Debian/Ubuntu (empfohlen)
- borgbackup
- rclone (nur für S3-Repos)
- cifs-utils (für SMB-Mounts)
- nfs-common (für NFS-Mounts)
- fuse3 (für rclone mount + optional borg mount)
- curl (Telegram)
- openssh-client (SSH-Repos)

Installation über: `sudo ./install.sh` (installiert auch nfs-common). Der Installer kann jetzt optional Telegram-Benachrichtigungen einrichten und eine Standard-NFS-Quelle auf `/mnt/daten` erstellen.

---

## Schnellstart

### 1) System vorbereiten + als root arbeiten (empfohlen)
Für die Einrichtung ist ein Root-Login am einfachsten:
```bash
sudo -i
```

Dann System aktualisieren und Git installieren:
```bash
apt update && apt dist-upgrade -y && apt install git -y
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

Zusätzlich aktiviert der Installer `source-mounts.service`, damit NFS/SMB-Quellen beim Boot (nach Netzwerkverfügbarkeit) wieder eingehängt werden.

### 4) Mindestens eine Quelle hinzufügen (Daten, die gesichert werden)

`SOURCE_PATHS` ist absichtlich standardmäßig leer, damit Backups sofort fehlschlagen, bis eine echte Quelle konfiguriert ist. Wenn du im Installer `DATA_NFS_REMOTE` angegeben hast, wird die NFS-Quellenkonfiguration für `/mnt/daten` automatisch erstellt.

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
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh rsyncnet "ssh://<user>@<user>.rsync.net:22/./borg/<repo-name>"
```

SMB-Repo:
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-smb repo_smb //10.0.0.20/backups /mnt/repo/repo_smb borg-repo
```

S3-Repo (via rclone-Remote):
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
- `repoinit.sh` mountet das Repo und führt dann `mkdir -p <mountpoint>/<subdir>` aus.
- Das Unterverzeichnis wird also beim Initialisieren automatisch angelegt (sofern das Mount erfolgreich und beschreibbar ist).

### Typisches Setup: zwei Endpunkte (SSH + NFS) mit dedizierten Unterordnern
Wenn du genau zwei Ziele möchtest (einen SSH-Endpunkt und einen NFS-Endpunkt), konfiguriere beide Repos und initialisiere sie einmal:

```bash
# 1) SSH-Endpunkt (z. B. Hetzner Storage Box / Remote-Borg-Host)
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh repo_ssh "ssh://backup@ssh-endpoint.example:22/./srv/borg/repo_ssh"

# 2) NFS-Endpunkt (NAS-Export lokal gemountet, Borg-Repo im Unterordner "borg-repo-nfs")
sudo /opt/borg-toolkit/bin/repoctl.sh add-nfs repo_nfs 10.0.0.30:/export/backups /mnt/repo/repo_nfs borg-repo-nfs

# beide Repositories einmalig initialisieren
sudo /opt/borg-toolkit/bin/repoinit.sh repo_ssh
sudo /opt/borg-toolkit/bin/repoinit.sh repo_nfs
```

Hinweise:
- Für NFS erwartet `repoctl.sh add-nfs` `<host:/export/path> <mountpoint> <subdir>`, damit jeder Endpunkt seinen eigenen Unterordner haben kann.
- Für SSH definiert der Pfad in `REPO_URL` den Repo-Pfad auf der Remote-Seite (z. B. `/./srv/borg/repo_ssh`).
- Für SSH-Repos mit `SSH_KEY_PATH` setzt das Toolkit intern `BORG_RSH` (IdentityFile + IdentitiesOnly), damit wirklich der hinterlegte Schlüssel genutzt wird.
- Stelle sicher, dass der entfernte SSH-Endpunkt für Borg vorbereitet ist (siehe `bin/setup-repo-host.sh` / `bin/bootstrap-remote-repo.sh`).

### Optional: SOURCE_PATHS aus env nutzen
Wenn du deine NAS-Daten einmal mounten möchtest (z. B. via NFS) und ein einzelnes Verzeichnis sichern willst, setze in `/etc/borg-toolkit/env`:
- `SOURCE_PATHS="/mnt/src/nfs1"`

### 7) Backup jetzt ausführen
```bash
sudo /opt/borg-toolkit/backup.sh
```

Wenn du den Befehl interaktiv startest, fragt das Toolkit:
- ob **alle Repos** gesichert werden sollen
- oder ob du aus einer Liste einzelner Repos auswählen willst (z. B. `1,3`)

Nicht-interaktive Läufe (z. B. systemd-Timer) sichern weiterhin automatisch alle konfigurierten Repos.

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

`update.sh` führt ein `git pull --rebase` aus, installiert die systemd-Units neu, lädt systemd neu und startet die relevanten Timer neu.

Wenn `git pull --rebase` fehlschlägt, fragt der Updater interaktiv:
`Update erneut versuchen? [y/N]:`

---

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
sudo /opt/borg-toolkit/disaster-recovery.sh /pfad/config-export.tar.gz
```

## Restore + Config-Wiederherstellung

Daten-Restore wie bisher:
```bash
sudo /opt/borg-toolkit/restore.sh
```

Mit direkter Config-Wiederherstellung (vor dem Restore):
```bash
sudo /opt/borg-toolkit/restore.sh --config-archive /pfad/config-export.tar.gz
```

Config auf USB-Stick exportieren:
```bash
sudo /opt/borg-toolkit/bin/configctl.sh export-usb /media/usb
```

---

## Deine Retention-Policy

Konfiguriert in `/etc/borg-toolkit/env` (Standardwerte entsprechen jetzt deinem gewünschten Lifecycle):

- **Alles 4 Wochen aufbewahren** (`28d`)
- **1 pro Tag bis Woche 20 aufbewahren** (`140` Tage insgesamt)
- **1 pro Woche bis Woche 52 aufbewahren**
- **1 pro Monat bis Woche 104 aufbewahren** (`24` Monate)
- Danach: nichts Älteres wird behalten

Das entspricht in Borg prune:
- `--keep-within=28d`
- `--keep-daily=140`
- `--keep-weekly=52`
- `--keep-monthly=24`

---

## Komprimierung für langsame Standorte / teuren Cloud-Speicher

Standard ist aktuell:
- `COMPRESSION="zstd,19"`

Wenn Bandbreite knapp ist und Cloud-Speicher teuer ist, setze in
`/etc/borg-toolkit/env`:

```bash
COMPRESSION="zstd,19"
```

Noch stärker (aber deutlich CPU-intensiver) wäre z. B.:

```bash
COMPRESSION="zstd,22"
```

Praxis-Tipp: Wenn genügend CPU verfügbar ist, bleibe bei `zstd,19` für maximale Kompression im Alltag.
Für noch stärkere Kompression kannst du `zstd,22` testen (deutlich mehr CPU-Zeit).

### Multicore / CPU-Auslastung

Aktueller Stand im Toolkit: In `backup.sh` wird Borg mit `--compression "${COMPRESSION:-zstd,19}"`
aufgerufen. Es gibt derzeit **keine eigene Toolkit-Option**, um eine feste Anzahl Kerne zu erzwingen.

Das heißt in der Praxis:
- Ein einzelner Borg-Create-Lauf wird nicht intern auf feste Kernanzahl gesteuert.
- Mehrere Repositories können optional parallel abgearbeitet werden, wenn `REPO_PARALLEL_JOBS` in `/etc/borg-toolkit/env` > `1` gesetzt ist.
- Wie viele Kerne effektiv genutzt werden, hängt vom verwendeten Borg-/zstd-Stack und vom Datenprofil ab.
- Bei hoher Komprimierung steigt die CPU-Last deutlich; nicht jede Umgebung skaliert dabei auf alle vCPUs.

Wenn du möchtest, kann ich als nächsten Schritt eine optionale CPU-Steuerung ergänzen (z. B. über
`taskset`/`nice`/`ionice` oder systemd-Resource-Limits), damit du die Last pro Standort gezielt begrenzen
oder besser ausreizen kannst.

---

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

Der Installer sendet eine Testnachricht, wenn beide Werte vorhanden sind.

Das Toolkit sendet:
- ❌ bei Fehlern (immer)
- ⚠️ wenn ein Lauf wegen einer bereits laufenden Instanz übersprungen wird
- ⚠️ wenn Backups zu alt sind (Healthcheck)
- ✅ optionale Erfolgsmeldungen (deaktivierbar über `TG_SILENT_OK=1`)

---

## Healthcheck: „Backup zu alt“

Läuft stündlich über einen systemd-Timer. Wenn das letzte erfolgreiche Backup älter als `HEALTH_MAX_AGE_HOURS` ist (Standard 26), wird eine Telegram-Warnung gesendet.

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

Der Assistent kann nach Bestätigung optional Repository-Daten/Ordner löschen:
- SSH: optionales entferntes `rm -rf` des konfigurierten Repo-Pfads
- NFS/SMB: optionale Löschung des Repo-Unterordners und Bereinigung des lokalen Mountpoints
- S3: optionale Löschung des lokalen rclone-Mountpoints

## Konfigurations-Export/Import (für VM-Neuaufbau)

Aktuelle Toolkit-Konfiguration als **vollständiges Recovery-Backup** exportieren (inkl. Passphrase, SSH-Keys und Repo-Keys):
```bash
sudo /opt/borg-toolkit/bin/configctl.sh export /root/borg-config.tar.gz
```

Import auf einer frischen VM:
```bash
sudo /opt/borg-toolkit/bin/configctl.sh import /root/borg-config.tar.gz
```

Nach dem Import sind `BORG_PASSPHRASE`, SSH-Keys (`/etc/borg-toolkit/ssh-keys`) und Repo-Keys (`/var/lib/borg-toolkit/keys`) wieder vorhanden, sofern sie im Export enthalten waren.

Wichtig: Diese Exportdatei enthält hochsensible Geheimnisse. Speichere sie offline und zusätzlich verschlüsselt (z. B. in einem verschlüsselten Tresor oder auf verschlüsseltem Datenträger).

## Remote-Repo-Bootstrap (frischer Ubuntu-Host)

Vom Runner aus:
```bash
sudo /opt/borg-toolkit/bin/bootstrap-remote-repo.sh \
  --host 1.2.3.4 --port 22 --ssh-user root \
  --backup-user backup --repo-path /srv/borg/repo
```

Danach das Repo als SSH-Ziel hinzufügen und `repoinit.sh` ausführen.

Ja: Damit kannst du dir einen eigenen Borg-Repo-Server auf einem frischen Ubuntu-Host aufbauen (Benutzer, Verzeichnis und SSH-Zugriff werden vorbereitet).

---

## Sicherheitshinweise

- Dieses Repo ist absichtlich öffentlich.
- Niemals `/etc/borg-toolkit/env` oder andere Credential-Dateien committen.
- Verwende starke Passphrasen und schütze SSH-Keys.
- Erwäge den Append-only-Modus des Repos (siehe `APPEND_ONLY=1` in env) für bessere Ransomware-Resistenz.

---

## Lizenz

MIT (siehe LICENSE).
