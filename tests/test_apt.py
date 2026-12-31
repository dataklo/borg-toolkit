"""Use real APT simulations against an isolated, local-only package catalogue."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import packages


@unittest.skipUnless(Path(packages.APT).exists(), "Requires Debian/Ubuntu APT")
class AptSimulation(unittest.TestCase):
    def test_isolated_catalogue(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for directory in ("empty", "preferences.d", "lists/partial", "repo", "cache/archives/partial"):
                (root / directory).mkdir(parents=True)
            machine = subprocess.check_output(["/usr/bin/dpkg", "--print-architecture"], text=True).strip()
            names = ("borgbackup", "rclone", "other-tool")
            info = "Architecture: " + machine + "\nDescription: test fixture\n"
            (root/"status").write_text("".join(
                f"Package: {name}\nStatus: install ok installed\nVersion: 1.2.0\n{info}\n" for name in names))
            (root/"repo"/"Packages").write_text("".join(
                f"Package: {name}\nVersion: 1.4.0\nFilename: {name}.deb\nSize: 1\n{info}\n" for name in names))
            (root/"sources.list").write_text(f"deb [trusted=yes] file:{root}/repo ./\n")
            (root/"apt.conf").write_text(
                f'Dir::Etc "{root}";\nDir::Etc::parts "empty";\nDir::Etc::main "no-config";\n'
                f'Dir::Etc::sourceparts "empty";\nDir::Etc::sourcelist "sources.list";\n'
                f'Dir::State "{root}";\nDir::State::status "{root}/status";\n'
                f'Dir::Cache "{root}/cache";\nDir::Log "{root}";\n')
            with patch.dict(packages.ENV, APT_CONFIG=str(root/"apt.conf")):
                packages.command(packages.APT, "-o", "APT::Update::Error-Mode=any", "update")
                for scope in packages.SCOPES:
                    plan = packages.simulate(packages.arguments(scope, names, []))
                    self.assertFalse(plan["blocked"])
                    self.assertEqual({row["name"] for row in plan["changes"]},
                                     set(names if scope == "system" else names[:2]))
                    self.assertTrue(all(c["old"] == "1.2.0" and c["new"] == "1.4.0" for c in plan["changes"]))
