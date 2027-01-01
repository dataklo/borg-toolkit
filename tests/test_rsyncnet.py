"""Borg SSH command selection and an offline client/server round trip."""
import os
import sys
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


COMMON = Path(__file__).resolve().parents[1] / "lib/common.sh"
URL = "ssh://12345@ch-s011.rsync.net:22/./backup-server01"


class RsyncNetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(PATH=f"{self.root}:{os.environ['PATH']}", HOME=tmp.name,
                        CONFIG_DIR=tmp.name, STATE_DIR=tmp.name, LANG="C.UTF-8")
        (self.root / "rsync.conf").write_text(f"TYPE=ssh\nREPO_URL={URL}\n")

    def shell(self, script):
        result = subprocess.run(["bash", "-c", 'source "$1"\n' + script, "test", str(COMMON)],
                                cwd=self.root, env=self.env, text=True, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_enrolled_host_is_pinned(self):
        (self.root / "key").touch()
        (self.root / "key.known_hosts").touch()
        command, = self.shell("""
            load_conf rsync.conf
            SSH_KEY_PATH="$HOME/key"
            configure_repo_access
            echo "$BORG_RSH"
        """)
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertNotIn("accept-new", command)
        self.assertIn(str(self.root / "key.known_hosts"), command)

    def test_scoped_to_ssh_host(self):
        for default in ("", "admin-borg"):
            self.env["BORG_REMOTE_PATH"] = default
            self.assertEqual(self.shell("""
                load_conf rsync.conf
                for REPO_URL in "$REPO_URL" 12345@ch-s011.rsync.net:backup-server01 \\
                    ssh://12345@CH-S011.RSYNC.NET/./repo ssh://user@a.rsync.net.example:22/./repo \\
                    ssh://user@notrsync.net:22/./repo ssh://user@other.net/./a.rsync.net \\
                    ssh://user@u123.your-storagebox.de:23/./repo; do
                    configure_repo_access
                    echo "${BORG_REMOTE_PATH:-}"
                done
                load_conf rsync.conf
                configure_repo_access
                TYPE=local
                configure_repo_access
                echo "${BORG_REMOTE_PATH:-}"
            """), ["borg14"] * 3 + [default] * 4 + [""])

    @unittest.skipUnless(shutil.which("borg"), "requires BorgBackup 1.x")
    def test_encrypted_round_trip(self):
        # Replace only the SSH transport. Real Borg processes exchange RPCs over stdio.
        ssh = self.root / "ssh"
        ssh.write_text("""#!/bin/bash
set -eu
while [[ $# -gt 0 && "$1" != "12345@ch-s011.rsync.net" ]]; do shift; done
[[ "$#" -ge 3 && "$2" == borg14 && "$3" == serve ]] || exit 99
echo "$2 $3" >> "$HOME/commands"
shift 2
cd "$HOME/remote"
exec borg "$@"
""")
        ssh.chmod(0o700)
        (self.root / "remote").mkdir()
        (self.root / "sample").write_text("restore me\n")
        (self.root / "resources.json").write_text('{"rate":50}')
        self.env["RELAY"] = str(COMMON.parents[1]/"web/ssh_pacing.py")
        self.env["PYTHON"] = sys.executable
        self.env["BORG_PASSPHRASE"] = "disposable test repository"
        self.assertEqual(self.shell("""
            load_conf rsync.conf
            configure_repo_access
            export BORG_RSH="$PYTHON '$RELAY' '$HOME' $BORG_RSH"
            borg init --make-parent-dirs --encryption=repokey-blake2 "$REPO_URL"
            borg key export "$REPO_URL" exported.key
            borg info --json "$REPO_URL" >/dev/null
            borg create --compression auto,zstd,19 "$REPO_URL::first" sample
            borg check --verify-data "$REPO_URL"
            borg extract --stdout "$REPO_URL::first" sample
        """), ["restore me"])
        self.assertTrue((self.root / "remote/backup-server01/config").is_file())
        self.assertGreaterEqual((self.root / "commands").read_text().count("borg14 serve"), 6)
