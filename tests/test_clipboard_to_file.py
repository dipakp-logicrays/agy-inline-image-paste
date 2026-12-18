import io
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))


class TestClipboardToFile(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cache_dir = Path(self.tmpdir.name) / "cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_selects_best_image_mime_target_using_lossless_first_priority(self):
        import clipboard_to_file as ctf

        targets = ["TIMESTAMP", "TARGETS", "image/bmp", "image/jpeg", "image/png"]
        self.assertEqual(ctf.select_image_mime(targets), "image/png")

        targets2 = ["image/x-ms-bmp", "image/webp", "image/jpeg"]
        self.assertEqual(ctf.select_image_mime(targets2), "image/webp")

        targets3 = ["text/plain", "image/pjpeg"]
        self.assertEqual(ctf.select_image_mime(targets3), "image/pjpeg")

    def test_extracts_raw_png_jpeg_gif_webp_numbered_from_001_per_session(self):
        import clipboard_to_file as ctf

        cases = [
            ("image/png", b"\x89PNG\r\n\x1a\nDATA", "001.png"),
            ("image/jpeg", b"\xff\xd8\xff\xe0JPEG", "002.jpg"),
            ("image/gif", b"GIF89aDATA", "003.gif"),
            ("image/webp", b"RIFF1234WEBPVP8 ", "004.webp"),
        ]
        for mime, payload, expected_name in cases:
            with mock.patch.object(ctf, "get_clipboard_targets", return_value=[mime, "TARGETS"]), \
                 mock.patch.object(ctf, "read_clipboard_bytes", return_value=payload):
                token = ctf.extract_clipboard_image(self.cache_dir, session_key="win1_abc")
                expected_path = (self.cache_dir / "win1_abc" / expected_name).resolve()
                self.assertEqual(token, f"[@{expected_path}]")
                self.assertEqual(expected_path.read_bytes(), payload)

    def test_resets_numbering_to_001_for_different_session_key(self):
        import clipboard_to_file as ctf

        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["image/png"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=b"PNG1"):
            t1 = ctf.extract_clipboard_image(self.cache_dir, session_key="sess_a")
        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["image/png"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=b"PNG2"):
            t2 = ctf.extract_clipboard_image(self.cache_dir, session_key="sess_b")

        self.assertTrue(t1.endswith("/sess_a/001.png]"), t1)
        self.assertTrue(t2.endswith("/sess_b/001.png]"), t2)

    def test_normalizes_pjpeg_pjp_bmp_tiff0_and_svg_into_readable_outputs(self):
        import clipboard_to_file as ctf

        convert_calls = []

        def fake_run(cmd, **kwargs):
            convert_calls.append(cmd)
            out_path = Path(cmd[-1])
            out_path.write_bytes(b"CONVERTED_BYTES")
            return subprocess.CompletedProcess(cmd, 0, b"", b"")

        # 1. Raw image/pjpeg -> 001.jpg
        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["image/pjpeg"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=b"PJPEG"), \
             mock.patch("subprocess.run", side_effect=fake_run):
            t1 = ctf.extract_clipboard_image(self.cache_dir, session_key="norm")
            self.assertTrue(t1.endswith("/norm/001.jpg]"), t1)

        # 2. Raw image/svg+xml -> 002.png with -background none
        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["image/svg+xml"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=b"<svg/>"), \
             mock.patch("subprocess.run", side_effect=fake_run):
            t2 = ctf.extract_clipboard_image(self.cache_dir, session_key="norm")
            self.assertTrue(t2.endswith("/norm/002.png]"), t2)
            self.assertIn("-background", convert_calls[-1])
            self.assertIn("none", convert_calls[-1])

        # 3. Raw image/tiff -> 003.png with [0] frame selector
        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["image/tiff"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=b"II*\x00"), \
             mock.patch("subprocess.run", side_effect=fake_run):
            t3 = ctf.extract_clipboard_image(self.cache_dir, session_key="norm")
            self.assertTrue(t3.endswith("/norm/003.png]"), t3)
            self.assertTrue(any(str(arg).endswith("[0]") for arg in convert_calls[-1]), convert_calls[-1])

        # 4. Raw image/x-ms-bmp -> 004.png
        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["image/x-ms-bmp"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=b"BM123"), \
             mock.patch("subprocess.run", side_effect=fake_run):
            t4 = ctf.extract_clipboard_image(self.cache_dir, session_key="norm")
            self.assertTrue(t4.endswith("/norm/004.png]"), t4)

    def test_extracts_and_copies_image_paths_from_uri_list_with_url_decoding(self):
        import clipboard_to_file as ctf

        src_dir = Path(self.tmpdir.name) / "My Pictures"
        src_dir.mkdir()
        src_pjp = src_dir / "photo screen.pjp"
        src_pjp.write_bytes(b"PJP_FILE_DATA")
        uri = f"# comment\nfile://{str(src_pjp).replace(' ', '%20')}\n".encode("utf-8")

        def fake_run(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(b"JPEG_NORMALIZED")
            return subprocess.CompletedProcess(cmd, 0, b"", b"")

        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["text/uri-list", "UTF8_STRING"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=uri), \
             mock.patch("subprocess.run", side_effect=fake_run):
            token = ctf.extract_clipboard_image(self.cache_dir, session_key="uri")

        expected = (self.cache_dir / "uri" / "001.jpg").resolve()
        self.assertEqual(token, f"[@{expected}]")
        self.assertTrue(expected.is_file())
        self.assertNotIn(" ", token)

    def test_formats_stdout_strictly_as_bracket_at_path(self):
        import clipboard_to_file as ctf

        stdout = io.StringIO()
        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["image/png"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=b"PNGDATA"), \
             mock.patch("sys.stdout", stdout):
            rc = ctf.main(["--cache-dir", str(self.cache_dir), "--session-key", "cli1"])

        self.assertEqual(rc, 0)
        out = stdout.getvalue().strip()
        self.assertRegex(out, r"^\[@/[^\]]+/cli1/001\.png\]$")

    def test_exits_nonzero_on_empty_payload_xclip_error_or_non_image(self):
        import clipboard_to_file as ctf

        # Non-image clipboard
        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["UTF8_STRING", "TEXT"]), \
             mock.patch("sys.stderr", io.StringIO()):
            rc = ctf.main(["--cache-dir", str(self.cache_dir), "--session-key", "err"])
            self.assertNotEqual(rc, 0)

        # Empty payload
        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["image/png"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=b""), \
             mock.patch("sys.stderr", io.StringIO()):
            rc = ctf.main(["--cache-dir", str(self.cache_dir), "--session-key", "err"])
            self.assertNotEqual(rc, 0)

        # xclip timeout
        with mock.patch.object(ctf, "get_clipboard_targets", side_effect=subprocess.TimeoutExpired("xclip", 5)), \
             mock.patch("sys.stderr", io.StringIO()):
            rc = ctf.main(["--cache-dir", str(self.cache_dir), "--session-key", "err"])
            self.assertNotEqual(rc, 0)

    def test_prunes_cached_images_older_than_24_hours_without_deleting_fresh_files(self):
        import clipboard_to_file as ctf

        old_dir = self.cache_dir / "old_sess"
        old_dir.mkdir()
        old_file = old_dir / "001.png"
        old_file.write_bytes(b"OLD")
        old_time = time.time() - (25 * 3600)
        os.utime(old_file, (old_time, old_time))

        fresh_dir = self.cache_dir / "fresh_sess"
        fresh_dir.mkdir()
        fresh_file = fresh_dir / "001.png"
        fresh_file.write_bytes(b"FRESH")

        ctf.prune_expired_cache(self.cache_dir, max_age_hours=24)

        self.assertFalse(old_file.exists())
        self.assertFalse(old_dir.exists())
        self.assertTrue(fresh_file.exists())


if __name__ == "__main__":
    unittest.main()
