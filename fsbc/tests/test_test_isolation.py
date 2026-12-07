"""Guard tests: fail loudly if the root conftest.py stops isolating tests."""

import os

import fsboot


def test_tests_do_not_use_a_local_portable_ini():
    assert fsboot.portable_dir() is None


def test_base_dir_comes_from_fs_uae_base_dir():
    # base_dir() is cached, so ask the uncached lookup directly.
    assert (
        fsboot._getBaseDirectoryBeforeNormalization()
        == os.environ["FS_UAE_BASE_DIR"]
    )
