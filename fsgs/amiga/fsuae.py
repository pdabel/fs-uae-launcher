from fsgs.plugins.pluginexecutablefinder import PluginExecutableFinder
import logging
import os
import subprocess
import tempfile

from fsbc.application import app
from fsbc.logging import is_secret_key, redact_secrets
from fsbc.system import windows

logger = logging.getLogger(__name__)


class FSUAE(object):
    @classmethod
    def start_with_config(cls, config, cwd=None, monitor=""):
        logger.debug("FSUAE.start_with_config:")
        tf = tempfile.NamedTemporaryFile(suffix=".fs-uae", delete=False)
        config_file = tf.name
        with tf:
            for line in config:
                key, sep, _ = line.partition("=")
                if sep and is_secret_key(key.strip()):
                    logger.debug(f"{key.strip()} = ***")
                else:
                    logger.debug(f"{redact_secrets(line)}")
                tf.write(line.encode("UTF-8"))
                tf.write(b"\n")
        args = [config_file]
        return cls.start_with_args(args, cwd=cwd, monitor=monitor), config_file

    @classmethod
    def start_with_args(cls, args, cwd=None, monitor="", **kwargs):
        logger.debug(f"FSUAE.start_with_args: {redact_secrets(str(args))}")
        exe = PluginExecutableFinder().find_executable("fs-uae")
        if exe is None:
            raise Exception("Could not find fs-uae executable")
        logger.debug(f"current dir (cwd): {os.getcwd()}")
        if cwd is not None:
            logger.debug(f"cwd override: {cwd}")
        logger.info(f"using fs-uae executable: {exe}")
        args = [exe] + args

        logger.debug(f"Arguments: {redact_secrets(str(args))}")
        for name in ["SDL_VIDEODRIVER", "__GL_SYNC_TO_VBLANK"]:
            if name in os.environ:
                logger.warning(f"{name} was present in environment, removing!")
                del os.environ[name]
        env = os.environ.copy()
        # Names only: the values may hold secrets.
        logger.debug(f"Environment variables: {', '.join(sorted(env))}")
        try:
            cls.center_window(args, env, monitor=monitor)
        except Exception:
            logger.exception("Could not center window")
        cls.add_environment_from_settings(env)
        if windows:
            p = subprocess.Popen(
                args, cwd=cwd, env=env, close_fds=True, **kwargs
            )
        else:
            p = subprocess.Popen(args, cwd=cwd, env=env, **kwargs)
        return p

    @classmethod
    def add_environment_from_settings(cls, env):
        try:
            values = app.settings.values
        except AttributeError:
            values = {}
        for key, value in values.items():
            if not key.isupper():
                continue
            # Check if it looks like a valid environment variable
            for c in key:
                if c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ_0123456789":
                    break
            else:
                logger.debug(
                    f"Environment: {key} = "
                    f"{'***' if is_secret_key(key) else value}",
                )
                env[key] = value

    @classmethod
    def center_window(cls, args, env, monitor=""):
        """Centre the window on monitor, the launch config's: empty is the
        system default display."""
        from fsgs.drivers.gamedriver import GameDriver

        width, height = GameDriver.window_size()
        screen_x, screen_y, screen_w, screen_h = (
            GameDriver.screen_rect_for_monitor(monitor)
        )
        x = screen_x + max(0, (screen_w - width) // 2)
        y = screen_y + max(0, (screen_h - height) // 2)

        env[str("SDL_VIDEO_WINDOW_POS")] = str(f"{x},{y}")
        native_monitor = GameDriver.fsuae_monitor_for_monitor(monitor)
        if native_monitor is not None:
            args.append("--monitor=" + native_monitor)
        args.append(f"--window-x={x}")
        args.append(f"--window-y={y}")
