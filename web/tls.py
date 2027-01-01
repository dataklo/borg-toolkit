"""HTTPS for the LAN dashboard. All PEM material stays in the private directory."""
from datetime import datetime, timedelta, timezone
import ipaddress
import json
import re
import ssl
import os
import subprocess

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

import state

LOCAL = {"localhost", "127.0.0.1"}
UTC = timezone.utc


LAN = ipaddress.IPv4Network("192.168.0.0/16")


def lan_addresses():
    try:
        output = subprocess.check_output(["/usr/sbin/ip", "-j", "-4", "address", "show"],
                                         timeout=3, stderr=subprocess.DEVNULL)
        addresses = {ipaddress.IPv4Address(item["local"]) for interface in json.loads(output)
                     for item in interface["addr_info"] if item.get("family") == "inet"}
        return sorted(ip for ip in addresses if ip in LAN)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return []


def self_signed():
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Borg Toolkit")])
    now = datetime.now(UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName([
                x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                x509.IPAddress(ipaddress.ip_address("::1")),
                *(x509.IPAddress(ip) for ip in lan_addresses())]), critical=False)
            .sign(key, hashes.SHA256()))
    return dict(mode="self", host="127.0.0.1",
                cert=cert.public_bytes(serialization.Encoding.PEM).decode(),
                key=key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()).decode())


def matches(cert, host):
    if (not isinstance(host, str) or not 1 <= len(host) <= 253 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in host.split("."))):
        return False
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return False
    try:
        return ipaddress.ip_address(host) in san.get_values_for_type(x509.IPAddress)
    except ValueError:
        names = {name.lower() for name in san.get_values_for_type(x509.DNSName)}
        return host in names or (host.count(".") >= 2 and "*."+host.split(".", 1)[1] in names)


def build(directory, record):
    try:
        pem, key = record["cert"].strip(), record["key"].strip()
        if (len(pem) > 131072 or len(key) > 32768 or "PRIVATE KEY" in pem
                or not pem.startswith("-----BEGIN CERTIFICATE-----")
                or not re.match("-----BEGIN (RSA |EC )?PRIVATE KEY-----", key)
                or "ENCRYPTED" in key):
            raise ValueError
        leaf = x509.load_pem_x509_certificate(pem.encode("ascii"))
        try:
            usage = leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
            if ExtendedKeyUsageOID.SERVER_AUTH not in usage:
                raise ValueError
        except x509.ExtensionNotFound:
            pass
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.options |= ssl.OP_NO_COMPRESSION
        with os.fdopen(os.memfd_create("borg-tls"), "w") as bundle:
            bundle.write(pem+"\n"+key+"\n")
            bundle.flush()
            context.load_cert_chain(f"/proc/self/fd/{bundle.fileno()}", password=b"")
    except (ValueError, KeyError, TypeError, AttributeError, ssl.SSLError):
        raise ValueError("PEM-Dateien prüfen. Zertifikatskette und unverschlüsselter privater Schlüssel müssen zusammenpassen.") from None
    if hasattr(leaf, "not_valid_after_utc"):
        start, end = leaf.not_valid_before_utc, leaf.not_valid_after_utc
    else:
        start = leaf.not_valid_before.replace(tzinfo=UTC)
        end = leaf.not_valid_after.replace(tzinfo=UTC)
    host = record["host"]
    if not matches(leaf, host):
        raise ValueError("Der angegebene Host muss im Zertifikat als DNS-Name oder IP-Adresse stehen.")
    if not start <= datetime.now(UTC) < end:
        raise ValueError("Das Zertifikat ist abgelaufen oder noch nicht gültig.")
    fingerprint = leaf.fingerprint(hashes.SHA256()).hex(":").upper()
    return context, dict(mode=record["mode"], host=host, fingerprint=fingerprint,
                         expires=int(end.timestamp()))


def replace(directory, record):
    result = build(directory, record)
    state.atomic(directory / "tls.json", record)
    return result


def load(directory):
    record = json.loads((directory / "tls.json").read_bytes())
    return build(directory, record)
