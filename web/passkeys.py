"""One-use, in-memory WebAuthn ceremonies for the single dashboard account."""
import ipaddress
import secrets
import time
from urllib.parse import urlsplit

try:
    from importlib.metadata import version
    if tuple(map(int, version("fido2").split(".")[:2])) < (1, 1):
        raise ImportError
    from fido2 import features
    if hasattr(features, "webauthn_json_mapping"):  # python-fido2 1.1
        features.webauthn_json_mapping.enabled = True
    from fido2.server import Fido2Server
    from fido2.webauthn import (AttestedCredentialData, PublicKeyCredentialRpEntity,
                                PublicKeyCredentialUserEntity, UserVerificationRequirement)
    from fido2.utils import websafe_decode, websafe_encode
except (ImportError, ValueError):
    Fido2Server = None


class Ceremonies:
    """All calls are serialized by Access.lock. Never persist pending logins."""

    def __init__(self):
        self.pending = {}

    def begin(self, record, origin, session=None, name=None):
        host = urlsplit(origin).hostname
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError("Für Passkeys https://localhost oder den DNS-Namen des Zertifikats öffnen.")
        if not Fido2Server:
            raise ValueError("python3-fido2 ab 1.1 installieren und borg-web neu starten.")
        if record.get("rp", host) != host:
            raise ValueError("Bitte den bei der Passkey-Einrichtung verwendeten Hostnamen öffnen.")
        server = Fido2Server(PublicKeyCredentialRpEntity(id=host, name="Borg Toolkit"),
                             verify_origin=lambda value: value == origin)
        server.timeout = 90000
        keys = record.get("keys", {})
        credentials = [AttestedCredentialData(websafe_decode(k["data"])) for k in keys.values()]
        uv = UserVerificationRequirement.PREFERRED
        if session is not None:
            if len(keys) >= 8 or not isinstance(name, str) or not 1 <= len(name.strip()) <= 48:
                raise ValueError("Bis zu acht Schlüssel mit Namen von 1 bis 48 Zeichen möglich.")
            if any(k["name"] == name.strip() for k in keys.values()):
                raise ValueError("Name bereits vergeben.")
            user = PublicKeyCredentialUserEntity(id=b"borg", name="borg", display_name="Borg Admin")
            options, state = server.register_begin(user, credentials, user_verification=uv)
        else:
            options, state = server.authenticate_begin(credentials, user_verification=uv)
        now = time.monotonic()
        self.pending = {k:v for k,v in self.pending.items() if v[0] > now}
        while len(self.pending) >= 16:
            self.pending.pop(next(iter(self.pending)))
        ticket = secrets.token_urlsafe(32)
        self.pending[ticket] = (now+120, origin, session, server, state, credentials, name)
        return dict(ticket=ticket, options=dict(options)["publicKey"])

    def finish(self, body, origin, session=None):
        try:
            expires, source, owner, server, state, credentials, name = self.pending.pop(body["ticket"])
            if time.monotonic() >= expires or source != origin or owner != session:
                raise ValueError
            response = body["credential"]
            if response["type"] != "public-key":
                raise ValueError
            if session is None:
                server.authenticate_complete(state, credentials, response)
                return
            key = server.register_complete(state, response).credential_data
            if not key.credential_id or websafe_encode(key.credential_id) != response["rawId"]:
                raise ValueError
            return dict(name=name.strip(), data=websafe_encode(key)), websafe_encode(key.credential_id)
        except Exception as exc:
            # Malformed CBOR, invalid signature and expired tickets all fail closed.
            raise ValueError("Passkey ungültig oder abgelaufen. Bitte erneut versuchen.") from exc
