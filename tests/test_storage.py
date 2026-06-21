import tempfile

from warden.storage import SnapshotStore


def test_first_snapshot_is_always_a_change():
    with tempfile.TemporaryDirectory() as tmp:
        store = SnapshotStore(tmp, passphrase="test-pass")
        diff = store.diff("https://example.com", "hello world")
        assert diff.changed is True
        assert diff.old_text is None


def test_identical_snapshot_is_not_a_change():
    with tempfile.TemporaryDirectory() as tmp:
        store = SnapshotStore(tmp, passphrase="test-pass")
        store.save("https://example.com", "hello world")
        diff = store.diff("https://example.com", "hello world")
        assert diff.changed is False
        assert diff.similarity == 1.0


def test_changed_snapshot_is_detected():
    with tempfile.TemporaryDirectory() as tmp:
        store = SnapshotStore(tmp, passphrase="test-pass")
        store.save("https://example.com", "Your subscription is $10/month.")
        diff = store.diff("https://example.com", "Your subscription is $25/month.")
        assert diff.changed is True
        assert "25" in diff.unified_diff


def test_snapshots_are_encrypted_on_disk():
    with tempfile.TemporaryDirectory() as tmp:
        store = SnapshotStore(tmp, passphrase="test-pass")
        store.save("https://example.com", "this text should not appear in plaintext on disk")
        path = store._path_for("https://example.com")
        raw_bytes = path.read_bytes()
        assert b"this text should not appear" not in raw_bytes
