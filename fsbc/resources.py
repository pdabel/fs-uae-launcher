import logging
import os
from importlib.resources import files

from .application import Application

logger = logging.getLogger(__name__)


class Resources(object):
    def __init__(self, package, subdir=""):
        self.package = package
        self.subdir = subdir
        self.resource_sha1s = {}

    def resource_name(self, resource):
        if self.subdir:
            return self.subdir + "/" + resource
        return resource

    def stream(self, resource):
        logger.debug("Resources.stream %s", resource)
        resource_name = self.resource_name(resource)
        try:
            return files(self.package).joinpath(resource_name).open("rb")
        except Exception as e:
            # Routine: the data directory below is the fallback.
            logger.debug(
                f"Resource {resource} not in package {self.package}: {e}"
            )
        try:
            return open(self.path(resource), "rb")
        except FileNotFoundError:
            raise LookupError(resource)

    def read(self, resource):
        """The resource's bytes, with its stream closed."""
        with self.stream(resource) as stream:
            return stream.read()

    def path(self, resource):
        application = Application.get_instance()
        resource_name = self.resource_name(resource)
        logger.debug("looking up resource %s", resource_name)
        logger.debug("- package: %s", self.package)

        relative_path = os.path.join(self.package, resource_name)
        try:
            return application.data_file(relative_path)
        except LookupError:
            pass

        try:
            path = files(self.package).joinpath(resource_name)
            if path.is_file():
                return str(path)
        except Exception:
            pass

        raise LookupError(f"Cannot find resource {repr(resource)}")
