"""Local setup and recovery. Run as the unprivileged dashboard account."""
import argparse
import os
import sys
import security
import tls


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["init", "reset", "self-signed", "certificate", "status"])
    parser.add_argument("--host")
    args = parser.parse_args()
    directory = security.PRIVATE
    os.umask(0o077)
    directory.mkdir(mode=0o700, exist_ok=True)
    if args.action == "self-signed" or (args.action == "init" and not (directory/"tls.json").exists()):
        _, info = tls.replace(directory, tls.self_signed())
    elif args.action == "certificate":
        # Root opens the supplied files. No key data on the command line.
        cert, key = sys.stdin.buffer.read(170000).split(b"\0", 1)
        _, info = tls.replace(directory, dict(mode="custom", cert=cert.decode(), key=key.decode(),
                                              host=args.host.lower()))
    else:
        _, info = tls.load(directory)
    print(f"Weboberfläche https://{info['host']}:8787")
    for address in tls.lan_addresses():
        print(f"LAN https://{address}:8787")
    print("Zertifikat SHA-256", info["fingerprint"])
    if args.action in ("init", "reset"):
        legacy = sys.stdin.read(256).strip() if args.action == "init" else None
        if legacy and not (directory/"account.json").exists():
            print("Beim ersten Upgrade das bisherige Webpasswort einmalig als Einrichtungscode verwenden (24 Stunden gültig).")
        token = security.provision(directory, reset=args.action == "reset", legacy=legacy)
        if token:
            print("Einrichtungscode (einmalig, 24 Stunden gültig)", token)
        elif security.Access(directory).pending and not legacy:
            print("Einrichtung ausstehend. Neuen Code bei Bedarf mit sudo ./bin/web-access.sh reset erzeugen.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(f"Webzugang · {exc}")
