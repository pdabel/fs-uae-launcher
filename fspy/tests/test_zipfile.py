import os
import zipfile

import pytest

import fspy.zipfile


def test_latin1_name():
    zf = fspy.zipfile.ZipFile(
        os.path.join(os.path.dirname(__file__), "zipfile", "iso-8859-1.zip"),
        "r",
    )
    assert zf.namelist() == ["F\xf8rde"]
    zf.read("F\xf8rde")
    pytest.raises(KeyError, zf.read, "Forde")
    zf.getinfo("F\xf8rde")
    zf.close()


def test_utf8_name():
    zf = fspy.zipfile.ZipFile(
        os.path.join(os.path.dirname(__file__), "zipfile", "utf-8.zip"), "r"
    )
    assert zf.namelist() == ["F\xf8rde"]
    zf.read("F\xf8rde")
    pytest.raises(KeyError, zf.read, "Forde")
    zf.getinfo("F\xf8rde")
    zf.close()


def write_source_zip(path, entries, compress_type, date_time):
    # Build a synthetic source archive with the standard library only.
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in entries:
            info = zipfile.ZipInfo(name, date_time=date_time)
            zf.writestr(info, data, compress_type=compress_type)
    return path


def read_entries(path):
    with zipfile.ZipFile(path, "r") as zf:
        return {name: zf.read(name) for name in zf.namelist()}


def test_same_contents_give_identical_archives(tmp_path):
    entries = [
        ("folder/", b""),
        ("b.txt", b"second file"),
        ("a.txt", b"first file"),
    ]
    # Same contents, but reversed order, different dates and compression.
    source_stored = write_source_zip(
        tmp_path / "stored.zip",
        entries,
        zipfile.ZIP_STORED,
        (2001, 1, 2, 3, 4, 6),
    )
    source_deflated = write_source_zip(
        tmp_path / "deflated.zip",
        list(reversed(entries)),
        zipfile.ZIP_DEFLATED,
        (2020, 5, 6, 7, 8, 10),
    )
    # Guard against the test passing because the inputs were identical.
    assert source_stored.read_bytes() != source_deflated.read_bytes()

    output_stored = tmp_path / "out-stored.zip"
    output_deflated = tmp_path / "out-deflated.zip"
    fspy.zipfile.create_deterministic_archive(
        str(source_stored), str(output_stored)
    )
    fspy.zipfile.create_deterministic_archive(
        str(source_deflated), str(output_deflated)
    )

    assert output_stored.read_bytes() == output_deflated.read_bytes()
    with zipfile.ZipFile(output_stored, "r") as zf:
        assert zf.namelist() == ["a.txt", "b.txt", "folder/"]
    assert read_entries(output_stored) == {
        "a.txt": b"first file",
        "b.txt": b"second file",
        "folder/": b"",
    }


def test_convert_matches_create_and_leaves_no_temporary_file(tmp_path):
    entries = [("b.txt", b"second file"), ("a.txt", b"first file")]
    source = write_source_zip(
        tmp_path / "source.zip",
        entries,
        zipfile.ZIP_DEFLATED,
        (2001, 1, 2, 3, 4, 6),
    )
    expected = tmp_path / "expected.zip"
    fspy.zipfile.create_deterministic_archive(str(source), str(expected))

    fspy.zipfile.convert_deterministic_archive(str(source))

    assert source.read_bytes() == expected.read_bytes()
    leftovers = [
        name
        for name in os.listdir(tmp_path)
        if name.startswith(".~") and name.endswith(".tmp")
    ]
    assert leftovers == []


def test_pyc_timestamp_only_zeroed_when_requested(tmp_path):
    pyc_data = b"MAGC" + b"\x11\x22\x33\x44" + b"\x55\x66\x77\x88" + b"body"
    text_data = b"MAGC" + b"\x11\x22\x33\x44" + b"not a pyc"
    source = write_source_zip(
        tmp_path / "source.zip",
        [("module.pyc", pyc_data), ("notes.txt", text_data)],
        zipfile.ZIP_STORED,
        (2001, 1, 2, 3, 4, 6),
    )
    default_output = tmp_path / "default.zip"
    fixed_output = tmp_path / "fixed.zip"

    fspy.zipfile.create_deterministic_archive(str(source), str(default_output))
    fspy.zipfile.create_deterministic_archive(
        str(source), str(fixed_output), fix_pyc_timestamps=True
    )

    # Default keeps the pyc bytes as they were.
    assert read_entries(default_output)["module.pyc"] == pyc_data
    fixed_entries = read_entries(fixed_output)
    # Bytes 4 to 7 hold the timestamp and are zeroed; .txt entries are left
    # alone even when they have the same header bytes.
    assert fixed_entries["module.pyc"] == (
        b"MAGC" + b"\x00\x00\x00\x00" + b"\x55\x66\x77\x88body"
    )
    assert fixed_entries["notes.txt"] == text_data
