import logging
import os
import hashlib
from fsgs.archive import Archive

logger = logging.getLogger(__name__)


class ROMManager(object):
    @classmethod
    def add_rom_to_database(cls, path, database, log_function=None):
        log = log_function or logger.debug
        try:
            archive = Archive(path)
            rom = ROMManager.decrypt_archive_rom(archive, path)
        except Exception:
            logger.exception("Error reading ROM %s", path)
            return
        try:
            st = os.stat(path)
        except Exception:
            if log_function is None:
                logger.warning("Error stat-ing file %s", repr(path))
            else:
                log_function(f"Error stat-ing file {repr(path)}")
            return
        size = st.st_size
        mtime = int(st.st_mtime)
        log(f'Adding ROM "{path}" to database (SHA-1: {rom["sha1"]})')
        database.delete_file(path=path)
        database.add_file(path=path, sha1=rom["sha1"], mtime=mtime, size=size)

    @classmethod
    def decrypt_archive_rom(cls, archive, path, file=None):
        logger.debug("decrypt_archive_rom %s", path)
        result = {}
        f = archive.open(path)
        data = f.read(len("AMIROMTYPE1"))
        out_data = b""
        sha1 = hashlib.sha1()
        if data != b"AMIROMTYPE1":
            # not encrypted, write raw data
            sha1.update(data)
            out_data += data
            data = f.read()
            sha1.update(data)
            out_data += data
            result["data"] = out_data
            result["sha1"] = sha1.hexdigest()
            cls.patch_rom(result)
            if file is not None:
                file.write(result["data"])
            return result

        key_path = archive.join(archive.dirname(path), "rom.key")
        key_archive = Archive(key_path)
        try:
            f2 = key_archive.open(key_path)
        except Exception:
            raise Exception("did not find rom.key to decrypt ROM with")
        logger.debug("using key file %s", key_path)
        key_data = f2.read()
        f2.close()

        while True:
            data = f.read(len(key_data))
            if not data:
                break
            dec = []
            for i in range(len(data)):
                dec.append(data[i] ^ key_data[i])
            dec_data = bytes(dec)
            out_data += dec_data
            if sha1 is not None:
                sha1.update(dec_data)
        result["data"] = out_data
        result["sha1"] = sha1.hexdigest()
        cls.patch_rom(result)
        if file is not None:
            file.write(result["data"])
        return result

    @classmethod
    def patch_rom(cls, rom):
        src_data = rom["data"]
        dst_data = b""

        if rom["sha1"] == "c39bd9094d4e5f4e28c1411f3086950406062e87":
            dst_data += src_data[:413]
            dst_data += b"\x08"
            dst_data += src_data[414:176029]
            dst_data += b"\xb9"
            dst_data += src_data[176030:262121]
            dst_data += b"\x26"
            dst_data += src_data[262122:]
            rom["sha1"] = "891e9a547772fe0c6c19b610baf8bc4ea7fcb785"

        elif rom["sha1"] == "90933936cce43ca9bc6bf375662c076b27e3c458":
            # from Kickstart v1.3 rev 34.5 (1987)(Commodore)
            # (A500-A1000-A2000-CDTV)[o].rom
            dst_data += src_data[:262144]
            rom["sha1"] = "891e9a547772fe0c6c19b610baf8bc4ea7fcb785"

        elif rom["sha1"] == "c3c481160866e60d085e436a24db3617ff60b5f9":
            # from Kickstart v3.1 r40.68 (1993)(Commodore)(A4000)[h Cloanto]
            # to Kickstart v3.1 r40.68 (1993)(Commodore)(A4000)
            dst_data += src_data[:220]
            dst_data += b"\x74"
            dst_data += src_data[221:222]
            dst_data += b"\x7a"
            dst_data += src_data[223:326]
            dst_data += b"\x70"
            dst_data += src_data[327:434]
            dst_data += b"\x7c"
            dst_data += src_data[435:524264]
            dst_data += b"\x45"
            dst_data += src_data[524265:524266]
            dst_data += b"\x14"
            dst_data += src_data[524267:]
            rom["sha1"] = "5fe04842d04a489720f0f4bb0e46948199406f49"

        if dst_data:
            rom["data"] = dst_data
        sha1 = hashlib.sha1()
        sha1.update(rom["data"])
        assert sha1.hexdigest() == rom["sha1"]
