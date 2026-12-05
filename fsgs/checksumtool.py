import logging
import os
import hashlib
from fsgs.archive import Archive
from fsgs.amiga.rommanager import ROMManager

logger = logging.getLogger(__name__)
ZERO_SHA1 = "da39a3ee5e6b4b0d3255bfef95601890afd80709"


class ChecksumTool:
    def __init__(self, parent=None):
        self.parent = parent

    def checksum(self, path):
        logger.debug(f"Checksum {path!r}")
        archive = Archive(path)
        if os.path.exists(path):
            size = os.path.getsize(path)
            if size == 0:
                # Either a real 0-byte file or a device node on a BSD
                # system (could be large). To reliably get the size we could
                # use ioctl, but we simply return the checksum for a 0-byte
                # file in either case.
                return ZERO_SHA1
        s = hashlib.sha1()
        f = archive.open(path)
        while True:
            data = f.read(65536)
            if not data:
                break
            s.update(data)
        return s.hexdigest()

    def checksum_rom(self, path):
        logger.debug(f"Checksum ROM {path!r}")
        archive = Archive(path)
        return ROMManager.decrypt_archive_rom(archive, path)["sha1"]
