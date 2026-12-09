"""
The goals of this class are:
1. To be able to use ISO-8859-1 encoding instead of CP43, and
2. Also support zip files with UTF-8 encoding, and

Python 3 assumes strings must be converted to CP437 for non-ASCII characters.
This is why there'll be decoding/encoding from/to CP437 even for ISO-8859-1
and UTF-8 name lookup (with Python 3). Complications arise because Python
seems to detect UTF-8 in some zip files (based on a flag) and then
automatically convert to/from unicode.
"""

import logging
import os
import sys
import zipfile

logger = logging.getLogger(__name__)


class ZipFile(zipfile.ZipFile):
    def __init__(self, path: str, mode: str = "r") -> None:
        zipfile.ZipFile.__init__(self, path, mode)  # type: ignore[call-overload]

    def getinfo(self, name: str) -> zipfile.ZipInfo:
        try:
            n = name.encode("ISO-8859-1").decode("CP437")
            return zipfile.ZipFile.getinfo(self, n)
        except Exception:
            pass
        try:
            n = name.encode("UTF-8").decode("CP437")
            return zipfile.ZipFile.getinfo(self, n)
        except Exception:
            pass
        return zipfile.ZipFile.getinfo(self, name)

    def namelist(self) -> list[str]:
        names = zipfile.ZipFile.namelist(self)
        for i, name in enumerate(names):
            logger.debug("... %r", name)
            try:
                name = name.encode("CP437").decode("UTF-8")
            except Exception:
                try:
                    name = name.encode("CP437").decode("ISO-8859-1")
                except Exception:
                    pass
            names[i] = name
        return names


def create_deterministic_archive(src, dst, fix_pyc_timestamps=False):
    # Both archives are closed by the with blocks, even if a write fails.
    with ZipFile(src, "r") as sz, ZipFile(dst, "w") as dz:
        # Sort and remove duplicates so the output does not depend on the
        # source's entry order.
        names = sorted(set(sz.namelist()), key=str.lower)
        for name in names:
            data = sz.read(name)
            # Zero the pyc mtime field (bytes 4 to 7) when requested.
            if name.endswith(".pyc") and fix_pyc_timestamps:
                data = data[0:4] + b"\x00\x00\x00\x00" + data[8:]
            zinfo = zipfile.ZipInfo()
            zinfo.filename = name
            zinfo.date_time = (1996, 12, 24, 23, 32, 00)
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zinfo.create_system = 0
            zinfo.create_version = 0
            zinfo.extract_version = 20
            zinfo.flag_bits = 2
            zinfo.external_attr = (0o644 & 0xFFFF) << 16
            if name.endswith("/"):
                # MS-DOS directory attribute, so directory entries are
                # recognised as directories.
                zinfo.external_attr |= 0x10
            dz.writestr(zinfo, data)


def convert_deterministic_archive(src, fix_pyc_timestamps=False):
    # Write beside the source and rename over it, so a failed conversion
    # leaves the original archive untouched.
    tmp = os.path.join(
        os.path.dirname(src), ".~" + os.path.basename(src) + ".tmp"
    )
    try:
        create_deterministic_archive(
            src,
            tmp,
            fix_pyc_timestamps=fix_pyc_timestamps,
        )
        os.remove(src)
        os.rename(tmp, src)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] == "deterministic":
            fix_pyc_timestamps = False
            if "--fix-pyc-timestamps" in sys.argv:
                sys.argv.remove("--fix-pyc-timestamps")
                fix_pyc_timestamps = True
            if len(sys.argv) == 3:
                convert_deterministic_archive(
                    sys.argv[2],
                    fix_pyc_timestamps=fix_pyc_timestamps,
                )
            else:
                create_deterministic_archive(
                    sys.argv[2],
                    sys.argv[3],
                    fix_pyc_timestamps=fix_pyc_timestamps,
                )


if __name__ == "__main__":
    main()
