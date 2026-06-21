"""
crypto.py
Local encryption-at-rest for everything Warden writes to disk.

Nothing here ever leaves the machine. The passphrase the user sets in
WARDEN_PASSPHRASE is used to derive a key (PBKDF2-HMAC-SHA256, 200k
iterations) which feeds a Fernet cipher (AES-128-CBC + HMAC). A random
per-store salt is generated once and kept alongside the encrypted data,
never the passphrase itself.
"""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

PBKDF2_ITERATIONS = 200_000
SALT_BYTES = 16


class DecryptionError(Exception):
    """Raised when a snapshot can't be decrypted (wrong passphrase or corrupted file)."""


def generate_salt() -> bytes:
    return os.urandom(SALT_BYTES)


def derive_key(passphrase: str, salt: bytes) -> bytes:
    """Turn a human passphrase + salt into a Fernet-compatible key."""
    if not passphrase:
        raise ValueError("Passphrase must not be empty.")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    raw_key = kdf.derive(passphrase.encode("utf-8"))
    return base64.urlsafe_b64encode(raw_key)


@dataclass
class Cipher:
    """Thin wrapper so the rest of the codebase never touches Fernet directly."""

    key: bytes

    @classmethod
    def from_passphrase(cls, passphrase: str, salt: bytes) -> "Cipher":
        return cls(key=derive_key(passphrase, salt))

    def encrypt(self, plaintext: str) -> bytes:
        return Fernet(self.key).encrypt(plaintext.encode("utf-8"))

    def decrypt(self, token: bytes) -> str:
        try:
            return Fernet(self.key).decrypt(token).decode("utf-8")
        except InvalidToken as exc:
            raise DecryptionError(
                "Could not decrypt snapshot — wrong passphrase, or the file is corrupted."
            ) from exc
