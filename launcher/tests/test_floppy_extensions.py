import zipfile

from fsgs.amiga.amiga import Amiga
from fsgs.archive import Archive


def test_zip_floppy_extensions_are_case_insensitive_and_sorted(tmp_path):
    zip_path = tmp_path / "games.zip"
    with zipfile.ZipFile(zip_path, "w") as zip_file:
        zip_file.writestr("B.ADF", b"B")
        zip_file.writestr("a.dms", b"A")
        zip_file.writestr("readme.txt", b"no")

    files = Archive(str(zip_path)).list_files()

    assert Amiga.get_floppy_files(files) == [
        f"{zip_path}#/B.ADF",
        f"{zip_path}#/a.dms",
    ]
