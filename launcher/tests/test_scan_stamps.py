"""File event stamps and the game availability scan.

The launcher skips rechecking game variants when the file database has
not changed since the last availability scan. It decides that by
comparing the file database's last insert and delete stamps with the
copies the launcher index saved after its previous scan. These tests
use disposable SQLite databases, synthetic files and a controlled
clock, so every stamp is distinct.
"""

import hashlib
import json
import sqlite3
import zipfile
import zlib
from types import SimpleNamespace
from uuid import UUID

import pytest

from fsgs.Database import Database
from fsgs.GameDatabase import GameDatabase
from fsgs.filedatabase import FileDatabase
from launcher import gamescanner
from launcher.filescanner import FileScanner
from launcher.gamescanner import GameScanner, ScanHelper

DISK_DATA = b"synthetic disk"
DISK_SHA1 = hashlib.sha1(DISK_DATA).hexdigest()
VARIANT_UUID = "11111111-2222-3333-4444-555555555555"
VARIANT_ID = 1
HAVE_ALL_FILES = 4
HAVE_NOTHING = 0


class Clock:
    """Stands in for time.time() so each scan writes a known stamp."""

    def __init__(self):
        self.now = 101

    def time(self):
        return self.now


class Indexes:
    def __init__(self, tmp_path, monkeypatch):
        self.tmp_path = tmp_path
        self.clock = Clock()
        monkeypatch.setattr("fsgs.filedatabase.time", self.clock)
        monkeypatch.setattr(
            "fsgs.BaseDatabase.use_debug_cursor", lambda: False
        )
        monkeypatch.setattr(
            "fsgs.FSGSDirectories.FSGSDirectories.get_base_dir",
            lambda: str(tmp_path),
        )
        # Keep the locker setting at its unset default, so only file
        # events decide whether variants are rechecked.
        monkeypatch.setattr(
            gamescanner.LauncherSettings, "get", lambda key: ""
        )

        self.files_path = str(tmp_path / "Files.sqlite")
        self.files = FileDatabase(FileDatabase.SENTINEL)
        monkeypatch.setattr(self.files, "get_path", lambda: self.files_path)
        monkeypatch.setattr(FileDatabase, "get_instance", lambda: self.files)

        self.launcher = Database(Database.SENTINEL)
        launcher_path = str(tmp_path / "Launcher.sqlite")
        monkeypatch.setattr(self.launcher, "get_path", lambda: launcher_path)

        self.games = GameDatabase(str(tmp_path / "Amiga.sqlite"))
        document = {
            "_type": str(gamescanner.GAME_ENTRY_TYPE_VARIANT),
            "variant_name": "Synthetic ADF",
            "file_list": json.dumps(
                [{"name": "Disk.adf", "sha1": DISK_SHA1, "size": 14}]
            ),
        }
        self.games.cursor().execute(
            "INSERT INTO game (id, uuid, data) VALUES (?, ?, ?)",
            (
                VARIANT_ID,
                sqlite3.Binary(UUID(VARIANT_UUID).bytes),
                sqlite3.Binary(
                    zlib.compress(json.dumps(document).encode("UTF-8"))
                ),
            ),
        )
        self.games.commit()

        self.sha1_checks = 0
        self.scanner = GameScanner(None, None)
        self.scanner.fsgs = SimpleNamespace(
            game=SimpleNamespace(
                get_game_values_for_id=lambda database, game_id: (
                    database.get_game_values(game_id)
                )
            ),
            file=SimpleNamespace(check_sha1=self.check_sha1),
        )

    def check_sha1(self, sha1):
        self.sha1_checks += 1
        return self.files.check_sha1(sha1)

    def scan_files(self, root, stop_check=None):
        FileScanner(
            [str(root)], purge_other_dirs=True, stop_check=stop_check
        ).scan()

    def scan_availability(self):
        """Run the availability scan the way GameScanner.scan does."""
        self.sha1_checks = 0
        helper = ScanHelper(self.launcher)
        self.scanner.scan_game_database(helper, "Amiga", self.games)
        helper.finish()
        self.launcher.commit()

    def variant_rows(self):
        rows = self.launcher.cursor().execute(
            "SELECT id, have FROM game_variant WHERE uuid = ?",
            (VARIANT_UUID,),
        )
        return [tuple(row) for row in rows]

    def stored_file_stamps(self):
        # A separate connection sees only committed stamps.
        connection = sqlite3.connect(self.files_path)
        try:
            return connection.execute(
                "SELECT last_file_insert, last_file_delete FROM metadata"
            ).fetchone()
        finally:
            connection.close()

    def close(self):
        for database in (self.files, self.launcher, self.games):
            if database.connection:
                database.connection.close()


@pytest.fixture
def indexes(tmp_path, monkeypatch):
    indexes = Indexes(tmp_path, monkeypatch)
    try:
        yield indexes
    finally:
        indexes.close()


@pytest.fixture
def available_variant(indexes):
    """Index the variant's only file and record the variant as available."""
    root = indexes.tmp_path / "Root"
    root.mkdir()
    (root / "Disk.adf").write_bytes(DISK_DATA)
    indexes.scan_files(root)
    indexes.scan_availability()
    [(variant_row_id, have)] = indexes.variant_rows()
    assert have == HAVE_ALL_FILES
    assert indexes.sha1_checks == 1
    return root, variant_row_id


def test_last_event_stamps_read_both_columns(indexes):
    indexes.files.init()
    cursor = indexes.files.cursor()
    cursor.execute(
        "UPDATE metadata SET last_file_insert = 101, last_file_delete = 202"
    )
    assert indexes.files.get_last_event_stamps() == {
        "last_file_insert": 101,
        "last_file_delete": 202,
    }

    cursor.execute("UPDATE metadata SET last_file_delete = 303")
    assert indexes.files.get_last_event_stamps() == {
        "last_file_insert": 101,
        "last_file_delete": 303,
    }


def test_unchanged_files_skip_available_variant(indexes, available_variant):
    root, variant_row_id = available_variant
    indexes.clock.now = 202
    indexes.scan_files(root)

    indexes.scan_availability()

    assert indexes.sha1_checks == 0
    assert indexes.variant_rows() == [(variant_row_id, HAVE_ALL_FILES)]


def test_deleted_file_rechecks_available_variant(indexes, available_variant):
    root, variant_row_id = available_variant
    indexes.clock.now = 202
    (root / "Disk.adf").unlink()
    indexes.scan_files(root)
    assert indexes.stored_file_stamps() == (101, 202)

    indexes.scan_availability()

    assert indexes.sha1_checks == 1
    assert indexes.variant_rows() == [(variant_row_id, HAVE_NOTHING)]


def test_purged_root_rechecks_available_variant(indexes, available_variant):
    # Scanning a different root purges the old root's entries after the
    # per-root commits. That purge must still record its deletion stamp.
    _, variant_row_id = available_variant
    other_root = indexes.tmp_path / "Other"
    other_root.mkdir()
    indexes.clock.now = 202
    indexes.scan_files(other_root)
    assert indexes.stored_file_stamps() == (101, 202)

    indexes.scan_availability()

    assert indexes.sha1_checks == 1
    assert indexes.variant_rows() == [(variant_row_id, HAVE_NOTHING)]


def test_cancelled_purge_keeps_entries_and_stamps(indexes, available_variant):
    _, variant_row_id = available_variant
    other_root = indexes.tmp_path / "Other"
    other_root.mkdir()
    indexes.clock.now = 202
    indexes.scan_files(other_root, stop_check=lambda: True)
    assert indexes.stored_file_stamps() == (101, None)

    indexes.scan_availability()

    assert indexes.sha1_checks == 0
    assert indexes.variant_rows() == [(variant_row_id, HAVE_ALL_FILES)]


def test_scan_cancelled_inside_archive_indexes_it_next_time(indexes):
    # Cancelled after the archive's own entry but before its members, the
    # folder must not be committed. Otherwise the next scan finds the
    # archive with a matching size and mtime, skips it, and its members
    # stay missing.
    root = indexes.tmp_path / "Root"
    root.mkdir()
    members = {f"Disk{i}.adf": f"synthetic disk {i}".encode() for i in (1, 2)}
    with zipfile.ZipFile(root / "Game.zip", "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    member_sha1s = [
        hashlib.sha1(data).hexdigest() for data in members.values()
    ]

    scanner = FileScanner([str(root)], purge_other_dirs=True)
    # scan_count is 1 once the archive itself is recorded, and reaches 2
    # as the first member starts, so the scan stops inside the archive.
    scanner._stop_check = lambda: scanner.scan_count >= 2
    scanner.scan()
    assert indexes.files.find_file(path=str(root / "Game.zip"))["path"] is None

    indexes.scan_files(root)

    for sha1 in member_sha1s:
        assert indexes.files.check_sha1(sha1)


def test_file_removed_during_scan_rechecks_next_time(
    indexes, available_variant
):
    # The availability scan saves the stamps it read when it started, so
    # a file removed while it runs is still noticed by the next scan.
    root, variant_row_id = available_variant
    helper = ScanHelper(indexes.launcher)
    indexes.clock.now = 202
    (root / "Disk.adf").unlink()
    indexes.scan_files(root)
    indexes.scanner.scan_game_database(helper, "Amiga", indexes.games)
    helper.finish()
    indexes.launcher.commit()
    assert indexes.variant_rows() == [(variant_row_id, HAVE_ALL_FILES)]

    indexes.scan_availability()

    assert indexes.sha1_checks == 1
    assert indexes.variant_rows() == [(variant_row_id, HAVE_NOTHING)]


@pytest.mark.parametrize(
    "download_key, have_downloadable",
    [("download_file", 2), ("download_page", 1)],
)
def test_added_file_rechecks_downloadable_variant(
    indexes, download_key, have_downloadable
):
    # A downloadable variant has none of its files, so an insert-only scan
    # (for example Scan Downloads after downloading it) must recheck it.
    cursor = indexes.games.cursor()
    document = indexes.games.get_game_values(VARIANT_ID)
    document[download_key] = "https://example.invalid/Disk.adf"
    cursor.execute(
        "UPDATE game SET data = ? WHERE id = ?",
        (
            sqlite3.Binary(
                zlib.compress(json.dumps(document).encode("UTF-8"))
            ),
            VARIANT_ID,
        ),
    )
    indexes.games.commit()
    root = indexes.tmp_path / "Root"
    root.mkdir()
    indexes.scan_files(root)
    indexes.scan_availability()
    [(variant_row_id, have)] = indexes.variant_rows()
    assert have == have_downloadable

    indexes.clock.now = 202
    (root / "Disk.adf").write_bytes(DISK_DATA)
    indexes.scan_files(root)
    assert indexes.stored_file_stamps() == (202, None)

    indexes.scan_availability()

    assert indexes.sha1_checks == 1
    assert indexes.variant_rows() == [(variant_row_id, HAVE_ALL_FILES)]


@pytest.mark.parametrize("locker", ["0", "1"])
def test_unchanged_locker_setting_skips_available_variant(
    indexes, available_variant, monkeypatch, locker
):
    # SQLite stores the setting's "0" and "1" in an INTEGER column as 0 and
    # 1. Read back, they must still compare equal to the setting, or every
    # scan treats the locker setting as changed and rechecks every variant.
    _, variant_row_id = available_variant
    monkeypatch.setattr(
        gamescanner.LauncherSettings, "get", lambda key: locker
    )
    indexes.scan_availability()

    helper = ScanHelper(indexes.launcher)
    assert not helper.added_files
    assert not helper.deleted_files
    indexes.scan_availability()
    assert indexes.sha1_checks == 0
    assert indexes.variant_rows() == [(variant_row_id, HAVE_ALL_FILES)]


def test_locker_setting_changed_during_scan_rechecks_next_time(
    indexes, available_variant, monkeypatch
):
    # The scan saves the locker setting it read when it started. If the
    # user turns the locker off while it runs, the next scan must still see
    # the change and recheck, as it does for files removed during a scan.
    settings = {"database_locker": "1"}
    monkeypatch.setattr(gamescanner.LauncherSettings, "get", settings.get)
    indexes.scan_availability()

    helper = ScanHelper(indexes.launcher)
    settings["database_locker"] = "0"
    indexes.scanner.scan_game_database(helper, "Amiga", indexes.games)
    helper.finish()
    indexes.launcher.commit()

    indexes.scan_availability()
    assert indexes.sha1_checks == 1


@pytest.mark.parametrize(
    "before, after, added, deleted",
    [
        # Clearing the setting turns the locker off, as "0" does, so
        # locker-only variants must be rechecked as removed.
        ("1", "", False, True),
        ("1", "0", False, True),
        ("", "1", True, False),
        ("0", "1", True, False),
        # Off either way: nothing changed.
        ("", "0", False, False),
        ("0", "", False, False),
    ],
)
def test_locker_change_follows_enabled_state(
    indexes, available_variant, monkeypatch, before, after, added, deleted
):
    settings = {"database_locker": before}
    monkeypatch.setattr(gamescanner.LauncherSettings, "get", settings.get)
    indexes.scan_availability()

    settings["database_locker"] = after
    helper = ScanHelper(indexes.launcher)

    assert (helper.added_files, helper.deleted_files) == (added, deleted)
