import json
import os
import sqlite3
import struct
import zlib
import xml.etree.ElementTree as ElementTree
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import UUID

import pytest

from fsgs.GameDatabase import GameDatabase
from fsgs.ogd import GameDatabaseSynchronizer as synchronizer_module
from fsgs.ogd.GameDatabaseSynchronizer import GameDatabaseSynchronizer

GAME_UUID = "11111111-2222-3333-4444-555555555555"
NO_FILES_UUID = "66666666-7777-8888-9999-aaaaaaaaaaaa"
GAME_DESCRIPTION = "Synthetic Game"
DATABASE_NAME = "Amiga"


class FakeDatabase:
    def __init__(self, database_path):
        self._path = database_path
        self._values = {
            GAME_UUID: {
                "x_name": GAME_DESCRIPTION,
                "file_list": json.dumps(
                    [
                        {"name": "Disk 1.adf", "sha1": "a" * 40, "size": 901},
                        # Directory entries end with "/" and are not ROMs.
                        {"name": "Extras/", "sha1": "", "size": 0},
                    ]
                ),
            },
            # A game with no file_list must not appear in the output.
            NO_FILES_UUID: {"x_name": "No Files"},
        }

    def get_all_uuids(self):
        return set(self._values.keys())

    def get_game_values_for_uuid(self, uuid, recursive=False):
        return self._values[uuid]

    def path(self):
        return self._path

    def name(self):
        return DATABASE_NAME


def write_fixture_dat(tmp_path):
    database = FakeDatabase(str(tmp_path / "Amiga.sqlite"))
    synchronizer = GameDatabaseSynchronizer(
        SimpleNamespace(), database, platform_id="amiga"
    )
    synchronizer.write_dat_file()
    xml_path = os.path.splitext(database.path())[0] + ".xml"
    return ElementTree.parse(xml_path).getroot()


def test_dat_header_uses_database_name(tmp_path):
    root = write_fixture_dat(tmp_path)

    assert root.tag == "datafile"
    header = root.find("header")
    assert header.find("name").text == DATABASE_NAME
    assert header.find("description").text == DATABASE_NAME


def test_dat_contains_only_game_with_file_list(tmp_path):
    root = write_fixture_dat(tmp_path)

    games = root.findall("game")
    assert len(games) == 1
    assert games[0].get("name") == GAME_UUID
    assert games[0].find("description").text == GAME_DESCRIPTION


def test_dat_rom_has_name_size_and_sha1_and_skips_directories(tmp_path):
    root = write_fixture_dat(tmp_path)

    roms = root.find("game").findall("rom")
    assert len(roms) == 1
    assert roms[0].get("name") == "Disk 1.adf"
    assert roms[0].get("size") == "901"
    assert roms[0].get("sha1") == "a" * 40


SYNC_DATABASE_VERSION = 7
SYNC_ROM = {"name": "Disk 1.adf", "sha1": "b" * 40, "size": 901}


def encode_game_document(document):
    # GameDatabase stores each game as zlib-compressed UTF-8 JSON.
    return zlib.compress(json.dumps(document).encode("UTF-8"))


SYNC_GAMES = [
    (
        1,
        UUID(GAME_UUID).bytes,
        encode_game_document(
            {"x_name": GAME_DESCRIPTION, "file_list": json.dumps([SYNC_ROM])}
        ),
    ),
    (
        2,
        UUID(NO_FILES_UUID).bytes,
        encode_game_document({"x_name": "No Files"}),
    ),
]
SYNC_RATING = {
    "game": GAME_UUID,
    "work": 1,
    "like": 4,
    "updated": "2026-01-02 03:04:05",
}


class FakeResponse:
    def __init__(self, content=b"", json_data=None):
        self.content = content
        self._json_data = json_data

    def raise_for_status(self):
        pass

    def json(self):
        return self._json_data


def encode_game_records(records):
    # The sync wire format is: id (4 bytes, big-endian), binary UUID
    # (16 bytes), data size (4 bytes, big-endian), then the game data.
    return b"".join(
        struct.pack(">I", game_id)
        + game_uuid
        + struct.pack(">I", len(game_data))
        + game_data
        for game_id, game_uuid, game_data in records
    )


class DatExportError(Exception):
    pass


def run_synthetic_sync(
    tmp_path,
    monkeypatch,
    stop_after_ratings=False,
    write_dat_file=False,
    dat_export_fails=False,
):
    """Synchronize a disposable database against mocked OpenRetro replies.

    Returns the database path and the (url, auth) pairs that were requested.
    """
    database_path = str(tmp_path / "Amiga.sqlite")
    database = GameDatabase(database_path)
    requests_made = []
    stopped = {"value": False}

    def fake_get(url, auth=None):
        requests_made.append((url, auth))
        if "/games?" in url:
            return FakeResponse(content=encode_game_records(SYNC_GAMES))
        assert "/ratings?" in url
        if stop_after_ratings:
            stopped["value"] = True
        # Returning the same entries twice tells the loop it is done.
        return FakeResponse(json_data={"ratings": [SYNC_RATING]})

    monkeypatch.setattr(synchronizer_module.requests, "get", fake_get)
    if write_dat_file:
        monkeypatch.setenv("FSGS_WRITE_DAT_FILES", "1")
    else:
        monkeypatch.delenv("FSGS_WRITE_DAT_FILES", raising=False)
    if dat_export_fails:

        def failing_write_dat_file(self):
            raise DatExportError("synthetic DAT export failure")

        monkeypatch.setattr(
            GameDatabaseSynchronizer, "write_dat_file", failing_write_dat_file
        )
    context = SimpleNamespace(
        meta={
            "database": {"version": SYNC_DATABASE_VERSION},
            "games": {"amiga": {"sync": SYNC_GAMES[-1][0]}},
        }
    )
    synchronizer = GameDatabaseSynchronizer(
        context,
        database,
        stop_check=lambda: stopped["value"],
        platform_id="custom.example/amiga",
    )
    synchronizer.username = "auth_token"
    synchronizer.password = "synthetic-token"
    try:
        # Run inside the database context as GameScanner does. Its normal
        # exit commits, so a cancelled sync is discarded only if the
        # synchronizer rolls back itself.
        expected_error = (
            pytest.raises(DatExportError)
            if dat_export_fails
            else nullcontext()
        )
        with expected_error, database:
            synchronizer.synchronize()
    finally:
        database.connection.close()
    return database_path, requests_made


def read_committed_state(database_path):
    # A separate connection sees only what the synchronizer committed.
    connection = sqlite3.connect(database_path)
    try:
        game_ids = [
            row[0]
            for row in connection.execute("SELECT id FROM game ORDER BY id")
        ]
        ratings = connection.execute(
            "SELECT game_uuid, work_rating, like_rating, updated FROM rating"
        ).fetchall()
        database_version = connection.execute(
            "SELECT database_version FROM metadata"
        ).fetchone()[0]
    finally:
        connection.close()
    return game_ids, ratings, database_version


def test_synchronize_commits_games_and_ratings(tmp_path, monkeypatch):
    database_path, requests_made = run_synthetic_sync(
        tmp_path, monkeypatch, write_dat_file=True
    )

    game_ids, ratings, database_version = read_committed_state(database_path)
    assert game_ids == [1, 2]
    assert ratings == [
        (
            SYNC_RATING["game"],
            SYNC_RATING["work"],
            SYNC_RATING["like"],
            SYNC_RATING["updated"],
        )
    ]
    assert database_version == SYNC_DATABASE_VERSION
    # The custom source and its credentials are used for every request.
    assert requests_made
    for url, auth in requests_made:
        assert url.startswith("http://custom.example/api/sync/amiga/")
        assert auth == ("auth_token", "synthetic-token")
    # FSGS_WRITE_DAT_FILES exports the synchronized games after the commit.
    xml_path = os.path.splitext(database_path)[0] + ".xml"
    root = ElementTree.parse(xml_path).getroot()
    games = root.findall("game")
    assert [game.get("name") for game in games] == [GAME_UUID]
    assert games[0].find("rom").get("sha1") == SYNC_ROM["sha1"]


def test_cancelled_synchronize_rolls_back(tmp_path, monkeypatch):
    database_path, _ = run_synthetic_sync(
        tmp_path, monkeypatch, stop_after_ratings=True
    )

    game_ids, ratings, database_version = read_committed_state(database_path)
    assert game_ids == []
    assert ratings == []
    assert database_version == 0


def test_failed_dat_export_keeps_synchronized_data(tmp_path, monkeypatch):
    # The export runs after the synchronizer's own commit. Its error makes
    # the database context roll back, which must not undo the sync.
    database_path, _ = run_synthetic_sync(
        tmp_path, monkeypatch, write_dat_file=True, dat_export_fails=True
    )

    game_ids, ratings, database_version = read_committed_state(database_path)
    assert game_ids == [1, 2]
    assert len(ratings) == 1
    assert database_version == SYNC_DATABASE_VERSION
