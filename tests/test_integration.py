import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))


class TestIntegration(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cache_dir = Path(self.tmpdir.name) / "cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmpdir.cleanup()

    def _run_preinvocation(self, prompt_text: str) -> dict:
        hooks_data = json.loads((PLUGIN_ROOT / "hooks.json").read_text(encoding="utf-8"))
        cmd = hooks_data["inline-image-paste"]["PreInvocation"][0]["command"]
        payload = json.dumps({
            "conversationId": "int-test-conv",
            "invocationNum": 0,
            "lastUserInput": prompt_text,
        })
        res = subprocess.run(
            cmd,
            shell=True,
            cwd=str(PLUGIN_ROOT),
            input=payload,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        return json.loads(res.stdout)

    def test_end_to_end_png_clipboard_through_preinvocation_hook(self):
        import clipboard_to_file as ctf

        png_bytes = subprocess.run(
            ["convert", "xc:red", "-resize", "4x4!", "png:-"],
            capture_output=True,
            check=True,
        ).stdout

        with mock.patch.object(ctf, "get_clipboard_targets", return_value=["image/png"]), \
             mock.patch.object(ctf, "read_clipboard_bytes", return_value=png_bytes):
            token1 = ctf.extract_clipboard_image(self.cache_dir, session_key="e2e_1")

        prompt = f"Hello {token1} world"
        hook_out = self._run_preinvocation(prompt)
        msg = hook_out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("001.png", msg)
        self.assertIn("Verified image", msg)

    def test_end_to_end_jpeg_gif_pjp_tiff_and_svg_formats(self):
        import clipboard_to_file as ctf

        # Generate real raster/vector payloads using ImageMagick convert
        jpg_bytes = subprocess.run(["convert", "xc:blue", "-resize", "4x4!", "jpg:-"], capture_output=True, check=True).stdout
        gif_bytes = subprocess.run(["convert", "xc:green", "-resize", "4x4!", "gif:-"], capture_output=True, check=True).stdout
        tiff_bytes = subprocess.run(["convert", "xc:yellow", "-resize", "4x4!", "tiff:-"], capture_output=True, check=True).stdout
        svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"><rect width="8" height="8" fill="purple"/></svg>'

        tokens = []
        for mime, payload in [
            ("image/jpeg", jpg_bytes),
            ("image/gif", gif_bytes),
            ("image/pjpeg", jpg_bytes),
            ("image/tiff", tiff_bytes),
            ("image/svg+xml", svg_bytes),
        ]:
            with mock.patch.object(ctf, "get_clipboard_targets", return_value=[mime]), \
                 mock.patch.object(ctf, "read_clipboard_bytes", return_value=payload):
                tokens.append(ctf.extract_clipboard_image(self.cache_dir, session_key="e2e_multi"))

        self.assertTrue(tokens[0].endswith("/e2e_multi/001.jpg]"), tokens[0])
        self.assertTrue(tokens[1].endswith("/e2e_multi/002.gif]"), tokens[1])
        self.assertTrue(tokens[2].endswith("/e2e_multi/003.jpg]"), tokens[2])
        self.assertTrue(tokens[3].endswith("/e2e_multi/004.png]"), tokens[3])
        self.assertTrue(tokens[4].endswith("/e2e_multi/005.png]"), tokens[4])

        prompt = f"First {tokens[0]} then {tokens[1]} then {tokens[2]} then {tokens[3]} and {tokens[4]}"
        hook_out = self._run_preinvocation(prompt)
        msg = hook_out["injectSteps"][0]["systemMessage"]["systemMessage"]
        for num, ext in [("001", "jpg"), ("002", "gif"), ("003", "jpg"), ("004", "png"), ("005", "png")]:
            self.assertIn(f"{num}.{ext}", msg)
        self.assertNotIn("Missing image file", msg)

    def test_verifies_hooks_json_commands_execute_from_plugin_root_and_validate_strict(self):
        hooks_data = json.loads((PLUGIN_ROOT / "hooks.json").read_text(encoding="utf-8"))
        for hook_name in ("SessionStart", "PreInvocation"):
            cmd = hooks_data["inline-image-paste"][hook_name][0]["command"]
            res = subprocess.run(
                cmd,
                shell=True,
                cwd=str(PLUGIN_ROOT),
                input="{}",
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(res.returncode, 0, f"{hook_name} failed: {res.stderr}")
            json.loads(res.stdout)

        val = subprocess.run(
            ["agy", "plugin", "validate", str(PLUGIN_ROOT), "--strict"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(val.returncode, 0, f"STDOUT:\n{val.stdout}\nSTDERR:\n{val.stderr}")


if __name__ == "__main__":
    unittest.main()
