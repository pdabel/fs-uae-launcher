import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import requests

from fsgs import imagecache


class TestImageCacheDownload(unittest.TestCase):
    def test_download_has_connect_and_read_timeouts(self):
        response = MagicMock()
        response.iter_content.return_value = [b"data"]
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(
                imagecache, "get_cache_zip_for_sha1", return_value=None
            ), patch.object(
                imagecache.FSGSDirectories,
                "images_dir_for_sha1",
                return_value=directory,
            ), patch.object(
                imagecache, "openretro_url_prefix", return_value="http://x"
            ), patch.object(
                imagecache.requests, "get", return_value=response
            ) as get:
                path = imagecache.get_file_for_sha1_cached("ab" * 20, "", "")
            self.assertTrue(os.path.exists(path))
        timeout = get.call_args.kwargs["timeout"]
        self.assertEqual(len(timeout), 2)
        self.assertTrue(all(value > 0 for value in timeout))

    def test_timeout_after_a_chunk_removes_the_partial_file(self):
        def chunks(chunk_size):
            yield b"x" * 100
            raise requests.exceptions.ReadTimeout("stalled")

        response = MagicMock()
        response.iter_content.side_effect = chunks
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(
                imagecache, "get_cache_zip_for_sha1", return_value=None
            ), patch.object(
                imagecache.FSGSDirectories,
                "images_dir_for_sha1",
                return_value=directory,
            ), patch.object(
                imagecache, "openretro_url_prefix", return_value="http://x"
            ), patch.object(
                imagecache.requests, "get", return_value=response
            ):
                for _ in range(2):
                    with self.assertRaises(requests.exceptions.ReadTimeout):
                        imagecache.get_file_for_sha1_cached("ab" * 20, "", "")
            self.assertEqual(os.listdir(directory), [])
        response.close.assert_called()
