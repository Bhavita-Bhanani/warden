from warden.crypto import Cipher, generate_salt, DecryptionError
import pytest


def test_encrypt_decrypt_roundtrip():
    salt = generate_salt()
    cipher = Cipher.from_passphrase("correct-horse-battery-staple", salt)
    token = cipher.encrypt("hello warden")
    assert cipher.decrypt(token) == "hello warden"


def test_wrong_passphrase_fails():
    salt = generate_salt()
    cipher = Cipher.from_passphrase("right-passphrase", salt)
    token = cipher.encrypt("secret data")

    wrong_cipher = Cipher.from_passphrase("wrong-passphrase", salt)
    with pytest.raises(DecryptionError):
        wrong_cipher.decrypt(token)


def test_empty_passphrase_rejected():
    salt = generate_salt()
    with pytest.raises(ValueError):
        Cipher.from_passphrase("", salt)
