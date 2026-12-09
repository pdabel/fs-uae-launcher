import json
import os
import xml.etree.ElementTree as ElementTree
from types import SimpleNamespace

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
    client = SimpleNamespace(database=database)
    synchronizer = GameDatabaseSynchronizer(
        SimpleNamespace(), client, platform_id="amiga"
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
