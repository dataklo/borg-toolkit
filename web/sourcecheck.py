"""Read a real file without following symlinks or opening devices."""
import os
import stat
import sys


def probe(path):
    def fail(error):
        raise error
    for _, _, files, directory in os.fwalk(path, onerror=fail):
        for name in files:
            if stat.S_ISREG(os.stat(name, dir_fd=directory, follow_symlinks=False).st_mode):
                fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
                with os.fdopen(fd, "rb") as stream:
                    stream.read(1)
                return True
    return False


if __name__ == "__main__":
    if not probe(sys.argv[1]):
        sys.exit(3)
