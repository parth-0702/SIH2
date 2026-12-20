"""Authenticated encryption for patient identity and delivery records."""
import argparse
import base64
import binascii
import hashlib
import hmac
import json
import os
from functools import lru_cache
from pathlib import Path
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from config import IS_PRODUCTION


LOCAL_KEY = Path(__file__).resolve().parents[2] / ".netra" / "patient-data.key"


class PrivateDataUnavailable(RuntimeError):
    """The configured key or encrypted record is unavailable."""


@lru_cache(maxsize=4)
def _derive_keys(encoded):
    try:
        master = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
    except (ValueError, binascii.Error):
        raise PrivateDataUnavailable("PATIENT_DATA_KEY must encode 32 random bytes") from None
    if len(master) != 32:
        raise PrivateDataUnavailable("PATIENT_DATA_KEY must encode 32 random bytes")
    keys = HKDF(algorithm=hashes.SHA256(), length=64, salt=None,
                info=b"Netra-Screen patient records v1").derive(master)
    return AESGCM(keys[:32]), keys[32:]


def _keys():
    encoded = os.getenv("PATIENT_DATA_KEY", "").strip()
    if not encoded and not IS_PRODUCTION:
        try:
            encoded = LOCAL_KEY.read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            pass
    if not encoded:
        raise PrivateDataUnavailable("Patient data encryption key is missing")
    return _derive_keys(encoded)


def check_key():
    _keys()


def _context(scope, record_id):
    return json.dumps(["netra-private-v1", scope, str(record_id)], separators=(",", ":")).encode()


def seal(scope, record_id, data):
    cipher, _ = _keys()
    nonce = secrets.token_bytes(12)
    plaintext = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    return nonce + cipher.encrypt(nonce, plaintext, _context(scope, record_id))


def _fallback_ciphers(primary_encoded: str):
    """Return additional decryption ciphers from PATIENT_DATA_FALLBACK_KEYS and local key."""
    candidates = [
        item.strip()
        for item in os.getenv("PATIENT_DATA_FALLBACK_KEYS", "").split(",")
        if item.strip()
    ]
    if not IS_PRODUCTION:
        try:
            local = LOCAL_KEY.read_text(encoding="ascii").strip()
            if local:
                candidates.append(local)
        except (OSError, UnicodeError):
            pass
    ciphers = []
    seen = {primary_encoded}
    for encoded in candidates:
        if encoded in seen:
            continue
        seen.add(encoded)
        try:
            cipher, _ = _derive_keys(encoded)
            ciphers.append(cipher)
        except PrivateDataUnavailable:
            continue
    return ciphers


def unseal(scope, record_id, payload):
    primary_encoded = os.getenv("PATIENT_DATA_KEY", "").strip()
    cipher, _ = _keys()
    context = _context(scope, record_id)
    for candidate in (cipher, *_fallback_ciphers(primary_encoded)):
        try:
            return json.loads(candidate.decrypt(payload[:12], payload[12:], context))
        except InvalidTag:
            continue
        except (TypeError, ValueError):
            break
    raise PrivateDataUnavailable("Patient data could not be authenticated") from None


def email_lookup_key(email):
    _, index_key = _keys()
    return hmac.new(index_key, email.strip().lower().encode(), hashlib.sha256).hexdigest()


def patient_account_identity(row):
    if "patient_identity" in row:
        return unseal("account", row["patient_id"], row["patient_identity"])
    return {key: row[key] for key in ("name", "patient_email") if key in row}


def invitation_context(row):
    return f"{row['patient_id']}/{row.get('case_id', 'activation')}"


def invitation_email(row):
    if "email_payload" in row:
        return unseal("invitation", invitation_context(row), row["email_payload"])["email"]
    return row["email"]


def init_local_key():
    if IS_PRODUCTION:
        raise PrivateDataUnavailable("Set PATIENT_DATA_KEY in the production environment")
    if not os.getenv("PATIENT_DATA_KEY", "").strip():
        LOCAL_KEY.parent.mkdir(exist_ok=True)
        try:
            fd = os.open(LOCAL_KEY, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w", encoding="ascii") as handle:
                handle.write(secrets.token_urlsafe(32) + "\n")
    check_key()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize the untracked local patient data key")
    parser.add_argument("--init-local", action="store_true", required=True)
    parser.parse_args()
    init_local_key()
    print("Local patient data encryption key is ready.")
