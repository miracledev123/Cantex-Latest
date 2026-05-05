"""Decrypt account secrets stored by the API server.

Mirrors `artifacts/api-server/src/lib/crypto.ts`: an HKDF-SHA256 derivation of
SESSION_SECRET produces a 32-byte AES key. Ciphertexts are stored as
``base64(iv) ":" base64(tag) ":" base64(ciphertext)``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_SECRET = os.environ.get("SESSION_SECRET")
if not _SECRET:
    raise RuntimeError("SESSION_SECRET must be set")

_INFO = b"cantex-swap:account-key:v1"


def _hkdf_sha256(ikm: bytes, info: bytes, length: int) -> bytes:
    # HKDF with empty salt (matches Node `hkdfSync('sha256', ikm, Buffer.alloc(0), info, 32)`).
    salt = b"\x00" * hashlib.sha256().digest_size
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    okm = b""
    prev = b""
    counter = 1
    while len(okm) < length:
        prev = hmac.new(prk, prev + info + bytes([counter]), hashlib.sha256).digest()
        okm += prev
        counter += 1
    return okm[:length]


_KEY = _hkdf_sha256(_SECRET.encode("utf-8"), _INFO, 32)
_AESGCM = AESGCM(_KEY)


def decrypt_secret(blob: str) -> str:
    parts = blob.split(":")
    if len(parts) != 3:
        raise ValueError("Invalid encrypted secret format")
    iv = base64.b64decode(parts[0])
    tag = base64.b64decode(parts[1])
    ct = base64.b64decode(parts[2])
    # AESGCM expects ciphertext || tag concatenated.
    plaintext = _AESGCM.decrypt(iv, ct + tag, None)
    return plaintext.decode("utf-8")
