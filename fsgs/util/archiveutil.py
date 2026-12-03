import hashlib
import logging
import os
import zipfile
from urllib.parse import unquote
from uuid import NAMESPACE_URL, uuid5

logger = logging.getLogger(__name__)


class ArchiveUtil:
    TYPE_WHDLOAD = "TYPE_WHDLOAD"
    TYPE_DOS = "TYPE_DOS"

    def __init__(self, path):
        self.path = path
        self.extensions = set()
        self.ignore_extensions = set()
        self.ignore_comments = False

    def create_variant_uuid(self):
        return self.create_variant()["uuid"]

    def create_variant(self, type=None, file_callback=None):
        archive_name = os.path.basename(self.path)
        archive_name, archive_ext = os.path.splitext(archive_name)
        archive_ext = archive_ext.lower()
        if archive_ext == ".zip":
            class_ = zipfile.ZipFile
        elif archive_ext == ".lha":
            from lhafile import Lhafile

            class_ = Lhafile
        else:
            logger.warning(f"Skipping {archive_name}")
            return

        variant = {}
        names = []
        icons = []
        lower_to_regular = {}
        archive = class_(self.path)

        for info in archive.infolist():
            name = info.filename
            _, ext = os.path.splitext(name)
            if ext and ext.lower() in self.ignore_extensions:
                continue
            if name.endswith(".uaem"):
                continue
            if "META-INF/" in name:
                continue

            if info.comment and not self.ignore_comments:
                comment = info.comment
            else:
                comment = None
            try:
                metadata = archive.read(name + ".uaem").decode("UTF-8")
            except KeyError:
                pass
            else:
                metadata = metadata.split("\n")[0].strip()
                comment = metadata[32:]
                comment = unquote(comment)

            lower_to_regular[name.lower()] = name

            if name.lower().endswith(".info"):
                if len(name.split("/")) == 2:
                    # We're at game folder level
                    info_data = archive.read(name)
                    info_data_lower = info_data.lower()
                    if b"slave=" in info_data_lower:
                        icons.append(name)
                # All .info files are skipped, these are generally not identical
                # across installations, and are also not needed.
                continue

            if len(names) > 0:
                if names[-1][0].endswith("/"):
                    if name.startswith(names[-1][0]):
                        # Remove directory entry - we do not need that when
                        # the directory has content.
                        del names[len(names) - 1]
            names.append((name, name, comment))

        names.sort()
        file_sha1s = []
        file_list = []

        for dummy, name, comment in names:
            _, ext = os.path.splitext(name)
            if ext:
                self.extensions.add(ext.lower())

            if type == self.TYPE_WHDLOAD:
                list_name = "DH0/ " + name
            elif type == self.TYPE_DOS:
                list_name = "C/" + name.upper()
            else:
                list_name = name

            if list_name.endswith("/"):
                # Directory entry
                file_list.append({"name": list_name})
                continue

            data = archive.read(name)
            member_hash = hashlib.sha1()
            member_hash.update(data)
            file_sha1s.append(member_hash.hexdigest())
            file_list_item = {
                "name": list_name,
                "sha1": member_hash.hexdigest(),
                "size": len(data),
            }
            if comment:
                logger.debug(f"Comment {comment!r}")
                assert isinstance(comment, str)
                file_list_item["comment"] = comment
            file_list.append(file_list_item)
            if file_callback is not None:
                file_callback(sha1=member_hash.hexdigest(), data=data)

        url = "http://sha1.fengestad.no/" + "/".join(sorted(file_sha1s))
        variant["uuid"] = str(uuid5(NAMESPACE_URL, url))
        variant["file_list"] = file_list
        return variant
