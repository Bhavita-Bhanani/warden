"""
storage.py
Every page snapshot Warden has ever fetched lives on disk only as
ciphertext. Filenames are hashed so the directory listing itself doesn't
leak which URLs you're watching to anyone who glances at the folder.
"""

from __future__ import annotations

import difflib
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .crypto import Cipher, generate_salt


SALT_FILENAME = ".warden_salt"


@dataclass
class DiffResult:
    changed: bool
    similarity: float          # 0.0 (totally different) .. 1.0 (identical)
    unified_diff: str
    old_text: str | None
    new_text: str


class SnapshotStore:
    def __init__(self, base_dir: str | Path, passphrase: str):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.salt = self._load_or_create_salt()
        self.cipher = Cipher.from_passphrase(passphrase, self.salt)

    def _load_or_create_salt(self) -> bytes:
        salt_path = self.base_dir / SALT_FILENAME
        if salt_path.exists():
            return salt_path.read_bytes()
        salt = generate_salt()
        salt_path.write_bytes(salt)
        return salt

    def _path_for(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.base_dir / f"{digest}.snap"

    def load_previous(self, url: str) -> str | None:
        path = self._path_for(url)
        if not path.exists():
            return None
        payload = json.loads(self.cipher.decrypt(path.read_bytes()))
        return payload["text"]

    def save(self, url: str, text: str) -> None:
        payload = json.dumps({"url": url, "text": text})
        token = self.cipher.encrypt(payload)
        self._path_for(url).write_bytes(token)

    def diff(self, url: str, new_text: str) -> DiffResult:
        old_text = self.load_previous(url)
        if old_text is None:
            return DiffResult(changed=True, similarity=0.0, unified_diff="(no previous snapshot — first run)", old_text=None, new_text=new_text)

        matcher = difflib.SequenceMatcher(a=old_text, b=new_text)
        similarity = matcher.ratio()
        diff_lines = list(
            difflib.unified_diff(
                old_text.splitlines(),
                new_text.splitlines(),
                lineterm="",
                n=1,
            )
        )
        return DiffResult(
            changed=similarity < 0.999,
            similarity=similarity,
            unified_diff="\n".join(diff_lines) if diff_lines else "(no textual difference)",
            old_text=old_text,
            new_text=new_text,
        )
