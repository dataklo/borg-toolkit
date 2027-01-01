"""Check the backing block devices, including LVM volumes above LUKS."""
import os
from pathlib import Path
import stat
import sys


def encrypted(device):
    path = Path(f"/sys/dev/block/{os.major(device)}:{os.minor(device)}")
    if not path.exists():
        return False
    return protected_stack(path.resolve())


def protected_stack(path):
    uuid = path / "dm/uuid"
    if uuid.is_file() and uuid.read_text().startswith(("CRYPT-LUKS1-", "CRYPT-LUKS2-")):
        return True
    slaves = list((path / "slaves").glob("*"))
    return bool(slaves) and all(protected_stack(child.resolve()) for child in slaves)


def unprotected(paths):
    for path in paths:
        path = Path(path).absolute()
        while not path.exists():
            path = path.parent
        if not encrypted(path.stat().st_dev):
            yield str(path)
    for line in Path("/proc/swaps").read_text().splitlines()[1:]:
        name = line.split()[0]
        swap = Path(name).stat()
        if not encrypted(swap.st_rdev if stat.S_ISBLK(swap.st_mode) else swap.st_dev):
            yield name


def require(paths):
    missing = sorted(set(unprotected(paths)))
    if missing:
        raise ValueError("Kein LUKS-Schutz nachweisbar für " + ", ".join(missing)
                         + ". Verschlüsseltes Ubuntu-LVM verwenden und Swap prüfen. Siehe README.")


if __name__ == "__main__":
    try:
        require(sys.argv[1:] or ["/etc/borg-toolkit", "/var/lib/borg-toolkit",
                                 "/var/lib/borg-toolkit-web"])
        print("LUKS für die Toolkit-Verzeichnisse und aktiven Swap geprüft.")
    except (OSError, ValueError) as error:
        sys.exit(str(error))
