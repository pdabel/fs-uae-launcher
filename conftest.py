import atexit
import os
import shutil
import tempfile
from typing import Optional

import fsboot

# Qt reads the desktop's dark mode over DBus, and the tests expect the
# default light palette. CI has no session bus either.
os.environ["DBUS_SESSION_BUS_ADDRESS"] = "disabled:"


def _no_portable_dir() -> Optional[str]:
    # A Portable.ini in the checkout would otherwise win over
    # FS_UAE_BASE_DIR and point the tests at the developer's real FS-UAE data.
    return None


# Keep the real lookup reachable for tests that exercise it.
setattr(_no_portable_dir, "__wrapped__", fsboot.portable_dir.__wrapped__)
fsboot.portable_dir = _no_portable_dir  # type: ignore[assignment]

# Keep every suite off the user's real FS-UAE directory. Without this,
# fsboot.base_dir() resolves to ~/FS-UAE (or Documents/FS-UAE), so tests
# read the user's Settings.ini, and a test that changes a setting writes
# it back there when Settings saves at exit. Tests that need their own
# base directory still set FS_UAE_BASE_DIR or patch fsboot.base_dir().
_base_dir = tempfile.mkdtemp(prefix="fs-uae-tests-")
os.environ["FS_UAE_BASE_DIR"] = _base_dir

# Registered before Settings registers its save, so it runs after it.
atexit.register(shutil.rmtree, _base_dir, ignore_errors=True)
