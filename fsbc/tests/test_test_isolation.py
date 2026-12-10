"""Guard tests: fail loudly if the root conftest.py stops isolating tests.

Each test plants a synthetic Portable.ini. Without it these tests would pass
on a clean checkout (such as CI's) even with the isolation removed, because
there would be nothing for the isolation to hide.
"""

import os
import sys
from pathlib import Path
from collections.abc import Iterator

import pytest

import fsboot


@pytest.fixture
def planted_portable_ini(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    (tmp_path / "Portable.ini").write_text("[launcher]\nbase_dir = trap\n")
    monkeypatch.setattr(fsboot, "executable_dir", lambda: str(tmp_path))
    # No --base-dir, which would win over everything else.
    monkeypatch.setattr(sys, "argv", ["pytest"])
    # The real portable_dir() is lru_cached; if the conftest patch were gone,
    # a cached result must not leak in or out of this test.
    cache_clear = getattr(fsboot.portable_dir, "cache_clear", None)
    if cache_clear is not None:
        cache_clear()
    yield
    if cache_clear is not None:
        cache_clear()


def test_tests_do_not_use_a_local_portable_ini(planted_portable_ini):
    assert fsboot.portable_dir() is None


def test_base_dir_comes_from_fs_uae_base_dir(planted_portable_ini):
    # base_dir() is cached, so ask the uncached lookup directly.
    assert (
        fsboot._getBaseDirectoryBeforeNormalization()
        == os.environ["FS_UAE_BASE_DIR"]
    )
