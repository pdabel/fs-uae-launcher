"""Check that the images named in the code exist, in the NxN layout."""

import re
import struct
from pathlib import Path

ROOT = Path(__file__).parents[2]
SOURCE = "\n".join(
    path.read_text(encoding="utf-8")
    for package in ("fsgs", "fsui", "launcher", "workspace")
    for path in (ROOT / package).rglob("*.py")
)


def test_resource_paths_exist():
    # Names built at run time (containing "{" or "+") are not checked.
    paths = re.findall(r'"(launcher|workspace):(res/[^"{]+\.png)"', SOURCE)
    # IconButton names are relative to launcher/res.
    buttons = re.findall(
        r"(?:IconButton\([^,()]+,|set_icon_name\(|__init__\(parent,)"
        r'\s*"([^"]+\.png)"',
        SOURCE,
    )
    paths += [("launcher", "res/" + name) for name in buttons]
    assert paths and buttons
    assert [p for p in paths if not (ROOT / p[0] / p[1]).is_file()] == []


def test_icon_names_exist():
    icons = re.findall(r'Icon\(\s*"([^"]+)",\s*"pkg:(\w+)"', SOURCE)
    assert icons
    for name, package in icons:
        assert list((ROOT / package / "res").glob(f"*x*/{name}.png")), name


def test_png_sizes_match_folders():
    for package in ("launcher", "workspace"):
        for path in (ROOT / package / "res").rglob("*.png"):
            width, height = struct.unpack(">II", path.read_bytes()[16:24])
            if path.parent.name == "res":
                assert width != height, path
            else:
                assert path.parent.name == f"{width}x{height}", path
