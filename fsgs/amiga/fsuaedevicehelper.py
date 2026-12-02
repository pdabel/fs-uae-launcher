from fsgs.plugins.pluginexecutablefinder import PluginExecutableFinder
import logging
import os
import subprocess

from fsbc import settings
from fsbc.logging import redact_secrets
from fsgs.option import Option
from .fsuae import FSUAE

logger = logging.getLogger(__name__)


class FSUAEDeviceHelper(object):
    @classmethod
    def start_with_args(cls, args, **kwargs):
        logger.debug("FSUAE.start_with_args: %s", redact_secrets(str(args)))
        exe = PluginExecutableFinder().find_executable("fs-uae-device-helper")
        if exe is None:
            raise Exception("Could not find fs-uae-device-helper executable")
        logger.debug("current dir (cwd): %s", os.getcwd())
        logger.debug("using fs-uae executable: %s", exe)
        args = [exe] + args
        logger.debug("Arguments: %s", redact_secrets(str(args)))
        env = os.environ.copy()
        if settings.get(Option.FAKE_JOYSTICKS):
            try:
                fake_joysticks = int(settings.get(Option.FAKE_JOYSTICKS))
            except ValueError:
                logger.warning(
                    "fake_joysticks contains invalid value %s",
                    repr(settings.get(Option.FAKE_JOYSTICKS)),
                )
            else:
                env["FSGS_FAKE_JOYSTICKS"] = str(fake_joysticks)
        FSUAE.add_environment_from_settings(env)
        process = subprocess.Popen(
            args,
            env=env,
            stdin=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **kwargs
        )
        return process
