import gettext as gettext_module
import locale
import logging
import os
import sys

import fsboot
from fsbc.settings import Settings

logger = logging.getLogger(__name__)

_initialized = False


def _default_language():
    value = "C"
    for variable in ("LC_ALL", "LC_CTYPE", "LANG", "LANGUAGE"):
        if os.environ.get(variable):
            value = os.environ[variable]
            if variable == "LANGUAGE":
                value = value.split(":", 1)[0]
            break
    code = locale.normalize(value)
    code, _, modifier = code.partition("@")
    if "." in code:
        return code.split(".", 1)[0]
    if modifier == "euro":
        return code
    if code in ("C", "UTF-8"):
        return None
    raise ValueError(f"unknown locale: {value}")


def initialize_locale(language=None):
    global translations, _initialized
    _initialized = True

    if language is None:
        language = Settings.instance()["language"]

    logger.debug("Initialize_locale language = %s", language)
    loc = language
    if not loc:
        try:
            loc = _default_language()
            logger.debug("Locale is %s", loc)
        except Exception:
            logger.warning("Exception while checking locale")
            loc = ""
        if not loc:
            loc = ""

    if not loc and sys.platform == "darwin":
        try:
            # noinspection PyUnresolvedReferences
            import CoreFoundation

            c_loc = CoreFoundation.CFLocaleCopyCurrent()
            loc = CoreFoundation.CFLocaleGetIdentifier(c_loc)
        except Exception:
            logger.exception("Could not get the OS X locale")
        logger.debug("OS X locale %s", loc)

    dirs = [
        os.path.join(fsboot.executable_dir(), "share"),
        os.path.join(fsboot.executable_dir(), "..", "share"),
    ]
    if sys.platform == "darwin":
        dirs.insert(
            0, os.path.join(fsboot.executable_dir(), "..", "Resources")
        )

    locale_base = None
    for dir_ in dirs:
        check = os.path.join(dir_, "fs-uae-launcher", "share-dir")
        logger.debug("Checking %s", check)
        if not os.path.exists(check):
            continue
        locale_base = os.path.join(dir_, "locale")
        break
    if not locale_base and getattr(sys, "frozen", False):
        if not locale_base:
            p = os.path.abspath(
                os.path.join(fsboot.executable_dir(), "..", "..", "Locale")
            )
            if os.path.exists(p):
                locale_base = p
        if not locale_base:
            p = os.path.abspath(
                os.path.join(
                    fsboot.executable_dir(), "..", "..", "Data", "Locale"
                )
            )
            if os.path.exists(p):
                locale_base = p
        if sys.platform == "darwin":
            # .app/Contents/Resources/Locale
            p = os.path.abspath(
                os.path.join(
                    fsboot.executable_dir(), "..", "Resources", "Locale"
                )
            )
            if os.path.exists(p):
                locale_base = p

    if locale_base:
        logger.debug("bindtextdomain fs-uae-launcher: %s", locale_base)
        gettext_module.bindtextdomain("fs-uae-launcher", locale_base)

    mo_path = None
    if locale_base:
        logger.debug(
            "find translations for %s in local directory %s",
            loc,
            locale_base,
        )
        try:
            mo_path = gettext_module.find(
                "fs-uae-launcher", locale_base, [loc]
            )
        except Exception as e:
            # a bug in openSUSE 12.2's gettext.py can cause an exception
            # in gettext.find (checking len of None).
            logger.warning("Could not find translations: %s", e)
    else:
        logger.debug("No locale directory found")
    logger.debug("Path to mo file: %s", mo_path)

    translations = gettext_module.translation(
        "fs-uae-launcher", locale_base, [loc], fallback=True
    )
    logger.debug("Translations object: %s", translations)


def gettext(msg):
    if not _initialized:
        initialize_locale()
    return translations.gettext(msg)


def ngettext(n, msg1, msg2):
    if not _initialized:
        initialize_locale()
    return translations.ngettext(n, msg1, msg2)


translations = gettext_module.NullTranslations()
_ = gettext
