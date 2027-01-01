"""BORG_RSH transport: shape outbound Borg bytes across the run, without changing qdiscs."""
import fcntl
import json
import os
from pathlib import Path
import select
import struct
import subprocess
import sys
import time

from resources import bandwidth, validate


def forward(source, destination, budget, config):
    # All workers share one next-send timestamp. Never hold the lock while
    # waiting for a stalled SSH pipe. A single write is bounded to PIPE_BUF.
    os.set_blocking(destination, False)
    stamp = struct.Struct("d")
    minute = None
    poll = select.poll()
    poll.register(source,select.POLLIN)
    # POLLERR on the write end also wakes us if ssh exits before Borg
    # sends its next request. Holding stdout open here would hang Borg.
    poll.register(destination,0)
    while True:
        if any(fd == destination for fd,_ in poll.poll()):
            return
        chunk = os.read(source,65536)
        if not chunk:
            return
        data = memoryview(chunk)
        while data:
            select.select([], [destination], [])
            fcntl.flock(budget,fcntl.LOCK_EX)
            delay = 0
            try:
                now = time.monotonic()
                current = int(time.time()//60)
                if current != minute:
                    rate, _ = bandwidth(config)
                    minute = current
                raw = os.pread(budget,stamp.size,0)
                due = stamp.unpack(raw)[0] if raw else now
                if rate and due > now:
                    delay = min(.05,due-now)
                else:
                    size = min(select.PIPE_BUF,max(1,rate//100)) if rate else select.PIPE_BUF
                    try:
                        written = os.write(destination,data[:size])
                    except BlockingIOError:
                        continue
                    data = data[written:]
                    if rate:
                        os.pwrite(budget,stamp.pack(time.monotonic()+written/rate),0)
            finally:
                fcntl.flock(budget,fcntl.LOCK_UN)
            if delay:
                time.sleep(delay)


def main(work, command):
    config = validate(json.loads((work/"resources.json").read_text()))
    fd = os.open(work/"upload.clock",os.O_RDWR | os.O_CREAT,0o600)
    with os.fdopen(fd,"r+b") as clock:
        with subprocess.Popen(command,stdin=subprocess.PIPE,bufsize=0) as child:
            try:
                forward(0,child.stdin.fileno(),clock.fileno(),config)
            except BrokenPipeError:
                pass
            finally:
                child.stdin.close()
            return child.wait()


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]),sys.argv[2:]))
