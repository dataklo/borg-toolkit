# borg-toolkit

A small, production-minded Bash toolkit to run **encrypted Borg backups** from local paths or mounted sources to **multiple repositories** (SSH / SMB / NFS / S3 via rclone), with:

- **Telegram alerts** (multi-recipient)
- **Locking** (prevents parallel runs)
- **Retention pruning** (within/daily/weekly/monthly)
- **Healthchecks** (warn if backup is too old)
- **Reporting** (runtime, delta size, repo sizes, latest archives)
- **Pre-/Post-hooks** (e.g. DB dumps)
- **Optional rclone mounts** as systemd services for S3 repos
- **Remote repo bootstrap** for a blank Ubuntu host (over SSH)

> This repository is safe to publish publicly. **Secrets live only in `/etc/borg-toolkit/env`** on your runner and are never committed.

---

## Suggested repository name + description

**Name ideas**
- `borg-toolkit`
- `borg-backup-toolkit`
- `borg-multi-target-backup`
- `proxmox-borg-backup-runner`

**Short description (GitHub “About”)**
> Encrypted Borg backups from SMB sources to multiple targets (SSH/SMB/S3 via rclone) with Telegram alerts, systemd timers, retention pruning, healthchecks and restore tooling.

---

## Requirements (Runner)

- Debian/Ubuntu (recommended)
- borgbackup
- rclone (only for S3 repos)
- cifs-utils (for SMB mounts)
- nfs-common (for NFS mounts)
- fuse3 (for rclone mount + optional borg mount)
- curl (Telegram)
- openssh-client (SSH repos)

Install via: `sudo ./install.sh` (installs nfs-common too). The installer can now optionally set up Telegram alerts and create a default NFS source mounted to `/mnt/daten`.

---

## Quick start

### 1) Clone + install on the backup runner
```bash
sudo mkdir -p /opt
cd /opt
sudo git clone <YOUR_REPO_URL> borg-toolkit
cd /opt/borg-toolkit
sudo ./install.sh
```

### 2) Run installer prompts (Telegram + optional NFS `/mnt/daten`)
During `install.sh`, you can directly enter:
- Telegram Bot Token + Chat IDs (for error alerts)
- an optional NFS export for `/mnt/daten`

The installer writes these values into `/etc/borg-toolkit/env` and creates `/etc/borg-toolkit/sources.d/daten_nfs.conf` when a NFS export is given.

### 3) Add at least one source (data to back up)

`SOURCE_PATHS` is intentionally empty by default, so backups fail fast until you configure a real source. If you gave `DATA_NFS_REMOTE` in the installer, the NFS source config for `/mnt/daten` is created automatically.

Optional (SMB source):
```bash
sudo /opt/borg-toolkit/bin/sourcectl.sh add nas1 //10.0.0.10/data /mnt/src/nas1
```

Optional (NFS source, e.g. raw data share):
```bash
sudo /opt/borg-toolkit/bin/sourcectl.sh add-nfs rawdata 10.0.0.30:/export/raw /mnt/src/rawdata
```

### 4) Add at least one repo target
SSH (e.g. Hetzner Storage Box):
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh hetzner "ssh://u12345@u12345.your-storagebox.de:23/./borg/repo"
```

SMB repo:
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-smb repo_smb //10.0.0.20/backups /mnt/repo/repo_smb borg-repo
```

S3 repo (via rclone remote):
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-s3 repo_s3 "s3remote:bucket/borg-repo" /mnt/repo/repo_s3
sudo systemctl enable --now rclone-mount@repo_s3.service
```

### Interactive repo setup (SSH / Hetzner / NFS)

For guided setup (including SSH key generation + public key output):
```bash
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh-interactive
sudo /opt/borg-toolkit/bin/repoctl.sh add-hetzner-interactive
sudo /opt/borg-toolkit/bin/repoctl.sh add-nfs-interactive
```

`add-ssh-interactive` asks for:
- repo name
- creates a dedicated SSH key under `/etc/borg-toolkit/ssh-keys/`
- prints the public key to copy to the remote host (`authorized_keys`)
- remote host, port, user
- remote base directory (so multiple Borg repos/instances are possible)


`add-hetzner-interactive` asks for:
- remote location name (repo name)
- creates one dedicated SSH key per location under `/etc/borg-toolkit/ssh-keys/`
- prints the public key to add in Hetzner (`authorized_keys`)
- Hetzner host, SSH port, SSH user
- remote base directory (so multiple Borg servers can use separate base dirs on one endpoint)

`add-nfs-interactive` asks for:
- repo name
- NFS remote export (`host:/export/path`)
- local mountpoint
- subdirectory for this Borg instance
- mount options

### 5) Initialize the repo(s) (one time)
```bash
sudo /opt/borg-toolkit/bin/repoinit.sh hetzner
sudo /opt/borg-toolkit/bin/repoinit.sh repo_smb
sudo /opt/borg-toolkit/bin/repoinit.sh repo_s3
```

### Typical setup: two endpoints (SSH + NFS) with dedicated subfolders
If you want exactly two targets (one SSH endpoint and one NFS endpoint), configure both repos and initialize them once:

```bash
# 1) SSH endpoint (e.g. Hetzner Storage Box / remote Borg host)
sudo /opt/borg-toolkit/bin/repoctl.sh add-ssh repo_ssh "ssh://backup@ssh-endpoint.example:22/./srv/borg/repo_ssh"

# 2) NFS endpoint (NAS export mounted locally, Borg repo in subfolder "borg-repo-nfs")
sudo /opt/borg-toolkit/bin/repoctl.sh add-nfs repo_nfs 10.0.0.30:/export/backups /mnt/repo/repo_nfs borg-repo-nfs

# initialize both repositories once
sudo /opt/borg-toolkit/bin/repoinit.sh repo_ssh
sudo /opt/borg-toolkit/bin/repoinit.sh repo_nfs
```

Notes:
- For NFS, `repoctl.sh add-nfs` takes `<host:/export/path> <mountpoint> <subdir>`, so each endpoint can have its own subfolder.
- For SSH, the path in `REPO_URL` defines the repo path on the remote side (e.g. `/./srv/borg/repo_ssh`).
- Ensure the remote SSH endpoint is prepared for Borg (see `bin/setup-repo-host.sh` / `bin/bootstrap-remote-repo.sh`).

### Optional: use SOURCE_PATHS from env
If you prefer to mount your NAS data once (e.g. via NFS) and back up a single directory, set in `/etc/borg-toolkit/env`:
- `SOURCE_PATHS="/mnt/src/nfs1"`

### 6) Run a backup now
```bash
sudo /opt/borg-toolkit/backup.sh
```

---

## Your retention policy

Configured in `/etc/borg-toolkit/env` (default values now match your requested lifecycle):

- Keep **everything for 4 weeks** (`28d`)
- Keep **1 per day until week 20** (`140` days total)
- Keep **1 per week until week 52**
- Keep **1 per month until week 104** (`24` months)
- After that: nothing older is kept

These map to Borg prune as:
- `--keep-within=28d`
- `--keep-daily=140`
- `--keep-weekly=52`
- `--keep-monthly=24`

---

## Telegram alerts (multi-recipient)

You can set this during `install.sh` prompts, or manually in `/etc/borg-toolkit/env`:
- `TG_BOT_TOKEN="123456:ABC..."`
- `TG_CHAT_IDS="12345,67890,-1001122334455"`

Installer sends a test message when both values are present.

The toolkit sends:
- ❌ on error (always)
- ⚠️ if a run is skipped due to a running instance
- ⚠️ if backups are too old (healthcheck)
- ✅ optional success messages (disable via `TG_SILENT_OK=1`)

---

## Healthcheck: “backup too old”

Runs hourly via systemd timer. If the last successful backup is older than `HEALTH_MAX_AGE_HOURS` (default 26), it sends a Telegram warning.

Optional: it can also check each repo for a latest archive and include it in the warning.

---

## Pre-/Post-hooks

Add executable scripts:
- `/etc/borg-toolkit/hooks/pre.d/*.sh`
- `/etc/borg-toolkit/hooks/post.d/*.sh`

Common use cases:
- dump databases
- stop/start containers briefly (only if you really need consistency)
- generate app exports

Hooks run on the runner (same container/VM that runs borg).

---

## Weekly `borg check`

A weekly timer runs `borg check` (configurable; can be heavy). It will alert on failure.

---

## Interactive repo removal

To remove repos with a selection menu:

```bash
sudo /opt/borg-toolkit/bin/repoctl.sh remove
```

The wizard can optionally delete repository data/folders after confirmation:
- SSH: optional remote `rm -rf` of the configured repo path
- NFS/SMB: optional deletion of repo subdir and cleanup of local mountpoint
- S3: optional deletion of local rclone mountpoint

## Restore

Interactive restore:
```bash
sudo /opt/borg-toolkit/restore.sh
```

It lets you pick:
- endpoint (SSH/SMB/NFS/S3)
- repo on that endpoint
- archive
- target directory
- optional subpath to restore only part of the archive

---


## Config export/import (for VM rebuild)

Export current toolkit config (without repo keys and without passphrase):
```bash
sudo /opt/borg-toolkit/bin/configctl.sh export /root/borg-config.tar.gz
```

Import on a fresh VM:
```bash
sudo /opt/borg-toolkit/bin/configctl.sh import /root/borg-config.tar.gz
```

After import, set `BORG_PASSPHRASE` again in `/etc/borg-toolkit/env`.

Repo keys are intentionally not in this export. During `repoinit.sh`, the key path is printed with a strong warning so you can store it safely offline.

## Remote repo bootstrap (blank Ubuntu host)

From the runner:
```bash
sudo /opt/borg-toolkit/bin/bootstrap-remote-repo.sh \
  --host 1.2.3.4 --port 22 --ssh-user root \
  --backup-user backup --repo-path /srv/borg/repo
```

Then add the repo as SSH target and run `repoinit.sh`.

---

## Security notes

- This repo is public by design.
- Never commit `/etc/borg-toolkit/env` or any credential file.
- Use strong passphrases and protect SSH keys.
- Consider append-only repo mode (see `APPEND_ONLY=1` in env) for ransomware resistance.

---

## License

MIT (see LICENSE).
