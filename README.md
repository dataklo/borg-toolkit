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

### 1) Klonen + Installation auf dem Backup-Runner
```bash
sudo mkdir -p /opt
cd /opt
sudo git clone https://github.com/dataklo/borg-toolkit.git
cd /opt/borg-toolkit
bash ./install.sh
```

### 2) Installer-Prompts ausfüllen (Telegram + optional NFS `/mnt/daten`)
Während `install.sh` kannst du direkt eingeben:
- Telegram Bot Token + Chat-IDs (für Fehlerbenachrichtigungen)
- einen optionalen NFS-Export für `/mnt/daten`

Der Installer schreibt diese Werte in `/etc/borg-toolkit/env` und erstellt `/etc/borg-toolkit/sources.d/daten_nfs.conf`, wenn ein NFS-Export angegeben wurde.

Zusätzlich aktiviert der Installer `source-mounts.service`, damit NFS/SMB-Quellen beim Boot (nach Netzwerkverfügbarkeit) wieder eingehängt werden.

### 3) Mindestens eine Quelle hinzufügen (Daten, die gesichert werden)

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

### 4) Mindestens ein Repo-Ziel hinzufügen
SSH (z. B. Hetzner Storage Box):
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh hetzner "ssh://u12345@u12345.your-storagebox.de:23/./borg/repo"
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

Für eine geführte Einrichtung (inkl. SSH-Key-Erzeugung + Ausgabe des Public Keys):
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh-interactive
sudo /opt/borg-toolkit/bin/repoctl.sh add-hetzner-interactive
sudo /opt/borg-toolkit/bin/repoctl.sh add-nfs-interactive
```

`add-ssh-interactive` fragt ab:
- Repo-Name
- erstellt einen dedizierten SSH-Key unter `/etc/borg-toolkit/ssh-keys/`
- gibt den Public Key zum Kopieren auf den Remote-Host aus (`authorized_keys`)
- Remote-Host, Port, Benutzer
- Remote-Basisverzeichnis (damit mehrere Borg-Repos/Instanzen möglich sind)


`add-hetzner-interactive` fragt ab:
- Name des Remote-Standorts (Repo-Name)
- erstellt einen dedizierten SSH-Key pro Standort unter `/etc/borg-toolkit/ssh-keys/` (Default: **RSA 4096**, optional Ed25519)
- gibt den Public Key aus, der bei Hetzner hinterlegt werden muss (`authorized_keys`)
- Hetzner-Host, SSH-Port, SSH-Benutzer
- Remote-Basisverzeichnis (damit mehrere Borg-Server getrennte Basisverzeichnisse auf einem Endpoint nutzen können)
- startet auf Wunsch direkt `repoinit.sh` (inkl. Anzeige des **REPO KEY**-Pfads und Backup-Hinweis)

`add-nfs-interactive` fragt ab:
- Repo-Name
- NFS-Remote-Export (`host:/export/path`)
- lokaler Mountpoint
- Unterverzeichnis für diese Borg-Instanz
- Mount-Optionen

### 5) Repo(s) initialisieren (einmalig)
```bash
sudo /opt/borg-toolkit/bin/repoinit.sh hetzner
sudo /opt/borg-toolkit/bin/repoinit.sh repo_smb
sudo /opt/borg-toolkit/bin/repoinit.sh repo_s3
```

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

### 6) Backup jetzt ausführen
```bash
sudo /opt/borg-toolkit/backup.sh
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
- Das Toolkit selbst verteilt den Job nicht aktiv über mehrere Prozesse/Kerne.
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

## Interaktive Repo-Entfernung

Zum Entfernen von Repos mit Auswahlmenü:

```bash
sudo /opt/borg-toolkit/bin/repoctl.sh remove
```

Der Assistent kann nach Bestätigung optional Repository-Daten/Ordner löschen:
- SSH: optionales entferntes `rm -rf` des konfigurierten Repo-Pfads
- NFS/SMB: optionale Löschung des Repo-Unterordners und Bereinigung des lokalen Mountpoints
- S3: optionale Löschung des lokalen rclone-Mountpoints

## Wiederherstellung

Interaktive Wiederherstellung:
```bash
sudo /opt/borg-toolkit/restore.sh
```

Du kannst auswählen:
- Endpunkt (SSH/SMB/NFS/S3)
- Repo auf diesem Endpunkt
- Archiv
- Zielverzeichnis
- optionalen Unterpfad, um nur einen Teil des Archivs wiederherzustellen

---


## Konfigurations-Export/Import (für VM-Neuaufbau)

Aktuelle Toolkit-Konfiguration exportieren (ohne Repo-Keys und ohne Passphrase):
```bash
sudo /opt/borg-toolkit/bin/configctl.sh export /root/borg-config.tar.gz
```

Import auf einer frischen VM:
```bash
sudo /opt/borg-toolkit/bin/configctl.sh import /root/borg-config.tar.gz
```

Nach dem Import `BORG_PASSPHRASE` in `/etc/borg-toolkit/env` erneut setzen.

Repo-Keys sind absichtlich nicht in diesem Export enthalten. Während `repoinit.sh` wird der Key-Pfad mit einer deutlichen Warnung ausgegeben, damit du ihn sicher offline speichern kannst.

## Remote-Repo-Bootstrap (frischer Ubuntu-Host)

Vom Runner aus:
```bash
sudo /opt/borg-toolkit/bin/bootstrap-remote-repo.sh \
  --host 1.2.3.4 --port 22 --ssh-user root \
  --backup-user backup --repo-path /srv/borg/repo
```

Danach das Repo als SSH-Ziel hinzufügen und `repoinit.sh` ausführen.

---

## Sicherheitshinweise

- Dieses Repo ist absichtlich öffentlich.
- Niemals `/etc/borg-toolkit/env` oder andere Credential-Dateien committen.
- Verwende starke Passphrasen und schütze SSH-Keys.
- Erwäge den Append-only-Modus des Repos (siehe `APPEND_ONLY=1` in env) für bessere Ransomware-Resistenz.

---

## Lizenz

MIT (siehe LICENSE).
