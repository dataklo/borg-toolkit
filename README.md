# borg-toolkit

A production-ready **Borg Backup Toolkit** to back up data from **NFS / SMB sources** to **multiple repositories** (SSH, SMB, S3 via rclone), with strong encryption, monitoring and disaster recovery in mind.

The toolkit is designed to be **safe for a public Git repository**.  
**All secrets live exclusively in `/etc/borg-toolkit/env`.**

---

## Features

- Encrypted **Borg backups** (`repokey-blake2`)
- Multiple **sources**
  - NFS
  - SMB / CIFS
- Multiple **backup targets**
  - SSH (Hetzner Storage Box, remote Linux hosts)
  - SMB-mounted repositories
  - S3-compatible storage (via `rclone mount`)
- **Telegram notifications** (multiple recipients)
- **Retention policy**
  - keep everything within 14 days
  - keep 1 per day up to 28 days
  - keep 1 per week up to 3 months
  - keep 1 per month forever
- **Healthcheck**: warns if last backup is too old
- **Reporting**: duration, latest archives per repo
- **Append-only mode** (ransomware resistance)
- **Pre-/Post-hooks** (DB dumps, exports, etc.)
- **systemd timers**
- **Interactive restore**
- **Remote repo bootstrap** for blank Ubuntu servers
- **Locking** to prevent parallel runs

---

## Suggested repository names

- `borg-toolkit`
- `borg-backup-toolkit`
- `proxmox-borg-runner`

**Short description (GitHub “About”):**

> Encrypted Borg backups from NFS/SMB sources to multiple targets (SSH/SMB/S3 via rclone) with Telegram alerts, systemd timers, retention pruning, healthchecks, reporting and restore tooling.

---

## Requirements (Backup Runner)

- Debian / Ubuntu (recommended)
- borgbackup
- rclone (only for S3 repos)
- cifs-utils (SMB)
- nfs-common (NFS)
- fuse3
- openssh-client
- curl
- systemd

---

## Installation

```bash
sudo ./install.sh
```

This will:
- install all required packages
- create `/etc/borg-toolkit`
- create `/var/lib/borg-toolkit`
- install systemd services and timers

---

## Secrets & Configuration

### `/etc/borg-toolkit/env`

This file contains **all secrets and runtime configuration**  
(**never commit this file**).

```bash
sudo cp /opt/borg-toolkit/env.example /etc/borg-toolkit/env
sudo chmod 600 /etc/borg-toolkit/env
sudo nano /etc/borg-toolkit/env
```

Key options:

```bash
BORG_PASSPHRASE="VERY-STRONG-PASSPHRASE"

TG_BOT_TOKEN="123456:ABC..."
TG_CHAT_IDS="12345,67890,-1001122334455"

KEEP_WITHIN="14d"
KEEP_DAILY="28"
KEEP_WEEKLY="12"
KEEP_MONTHLY="-1"

HEALTH_MAX_AGE_HOURS="26"
APPEND_ONLY="1"

SOURCE_PATHS="/mnt/src/nfs1"
NFS_DEFAULT_OPTS="defaults,nofail"
```

---

## Sources (Data to back up)

### NFS (recommended)

```bash
sourcectl.sh add-nfs nasdata 10.0.0.10:/export/data /mnt/src/nasdata
```

### SMB

```bash
sourcectl.sh add nas1 //10.0.0.20/data /mnt/src/nas1
```

---

## Repositories (Backup Targets)

### SSH

```bash
repoctl.sh add-ssh hetzner "ssh://backup@host:23/./borg/repo"
```

### SMB

```bash
repoctl.sh add-smb repo_smb //10.0.0.30/backups /mnt/repo/repo_smb borg-repo
```

### S3 (via rclone)

```bash
repoctl.sh add-s3 repo_s3 "s3remote:bucket/borg-repo" /mnt/repo/repo_s3
systemctl enable --now rclone-mount@repo_s3.service
```

---

## Initialize repositories

```bash
repoinit.sh hetzner
repoinit.sh repo_smb
repoinit.sh repo_s3
```

Keys are exported to:

```
/var/lib/borg-toolkit/keys/
```

Store them **offline**.

---

## Running backups

```bash
backup.sh
```

Automated via systemd timers:
- daily backup
- hourly healthcheck
- weekly `borg check`

---

## Restore

```bash
restore.sh
```

Interactive restore with repo and archive selection.

---

## Security Notes

- Public repo safe
- Never commit secrets
- Use append-only repos and snapshots where possible
- Test restores regularly

---

## License

MIT
