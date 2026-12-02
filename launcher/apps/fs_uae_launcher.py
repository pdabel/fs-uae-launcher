import logging
import platform
import sys
import traceback

from launcher.version import VERSION

logger = logging.getLogger(__name__)


def app_main():
    if "--help" in sys.argv:
        # Command-line help for the terminal, not a log message.
        print(help_text)
        return
    logger.debug("FS-UAE Launcher %s", VERSION)
    # Option names only: values such as --settings:database-password=...
    # are secrets, and paths may be long; neither is needed here.
    logger.debug("Arguments: %s", [arg.partition("=")[0] for arg in sys.argv])
    logger.debug("Platform: %s", platform.uname())

    for i, arg in enumerate(sys.argv[:]):
        if arg == "--fullscreen" or arg == "--fullscreen=1":
            sys.argv[i] = "--settings:fullscreen=1"
        elif arg == "--no-fullscreen" or arg == "--fullscreen=0":
            sys.argv[i] = "--settings:fullscreen=0"

    from launcher.launcherapp import LauncherApp

    app = LauncherApp()
    if "--no-auto-detect-game" in sys.argv:
        sys.argv.remove("--no-auto-detect-game")
        LauncherApp.auto_detect_game = False
    try:
        app.start()
    except Exception as e:
        logger.exception("Could not start FS-UAE Launcher")
        import fsui

        if "--no-gui" in sys.argv:
            pass
        else:
            fsui.show_error(
                "An error occurred starting FS-UAE Launcher:\n\n"
                + repr(e)
                + "\n\nFS-UAE Launcher cannot start "
                "because of this.",
                "FS-UAE Launcher",
            )
            fsui.show_error(traceback.format_exc())
    else:
        app.run()
        app.save_settings()

    from fsbc.signal import Signal

    Signal("quit").notify()
    try:
        app.restart_if_requested()
    except OSError as error:
        import fsui

        fsui.show_error(
            "Unable to restart the launcher. Your settings were saved. "
            "Please launch it again.\n\n" + str(error),
            "FS-UAE Launcher",
        )
    logger.debug("app_main done")


help_text = f"""\
FS-UAE Launcher {VERSION}

Options:
  --new-config[=<platform>]

Options for directly launching games:
  --fullscreen
  --no-fullscreen
  --no-gui                             Do not show launch progress dialog
  --no-auto-detect-game                Do not auto-detect game from archive

Or you can execute fs-uae-launcher <command> - where command is one of:
  * arcade                             Launch FS-UAE Arcade
  * list-dirs                          List directories used by the Launcher
  * list-plugins                       List installed plugins
"""
