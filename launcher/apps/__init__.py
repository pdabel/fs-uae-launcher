#!/usr/bin/env python3
import logging
import sys

import launcher.version

logger = logging.getLogger(__name__)


def find_app(app):
    if app in ["launcher", "fs-uae-launcher"]:
        from launcher.apps.fs_uae_launcher import app_main
    elif app == "list-plugins":
        from launcher.apps.listplugins import app_main
    elif app == "list-dirs":
        from launcher.apps.listdirs import app_main
    else:
        return None
    return app_main


def main():
    app_name = ""
    # Check new app option.
    for arg in sys.argv:
        if arg.startswith("--app="):
            app_name = arg[6:]
            sys.argv.remove(arg)

    # Check for (fake) version override
    for arg in sys.argv:
        if arg.startswith("--") and "=" in arg:
            key, value = arg[2:].split("=", 1)
            key = key.replace("-", "_")
            if key == "fake_version":
                launcher.version.VERSION = value

    app_main = None
    if app_main is None:
        if app_name:
            app_main = find_app(app_name)
        elif len(sys.argv) > 1:
            app_main = find_app(sys.argv[1])
            if app_main is not None:
                # A positional command names the app too, so logging is
                # set up for it (--logging needs that) as with --app=.
                app_name = sys.argv[1]
                # Remove app name from sys.argv
                del sys.argv[1]

    if app_main is None and not app_name:
        app_name = "fs-uae-launcher"
        app_main = find_app(app_name)

    import socket

    socket.setdefaulttimeout(30.0)
    from fsbc.init import initialize_application
    from fsgs.FSGSDirectories import FSGSDirectories
    from launcher.i18n import gettext

    initialize_application(
        app_name,
        version=launcher.version.VERSION,
        logs_dir=FSGSDirectories.get_logs_dir(),
        gettext=gettext,
    )

    if app_main is None:
        logger.error("No valid app specified")
        sys.exit(1)
    app_main()
