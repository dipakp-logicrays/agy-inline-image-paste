import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HOOKS_DIR = PLUGIN_ROOT / "hooks"
sys.path.insert(0, str(HOOKS_DIR))


class TestHooks(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_records_session_start_conversation_id_and_outputs_empty_json(self):
        import session_start

        cache_dir = self.tmp_path / "cache"
        stdin = io.StringIO(json.dumps({
            "conversationId": "conv-1234",
            "workspacePaths": ["/tmp/ws"],
            "hookEventName": "SessionStart",
        }))
        stdout = io.StringIO()
        with mock.patch.object(session_start, "CACHE_DIR", cache_dir), \
             mock.patch("sys.stdin", stdin), \
             mock.patch("sys.stdout", stdout):
            rc = session_start.main()

        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(stdout.getvalue()), {})
        state = json.loads((cache_dir / ".active_session.json").read_text(encoding="utf-8"))
        self.assertEqual(state["conversationId"], "conv-1234")
        self.assertIn("startedAt", state)

    def test_extracts_multiple_inline_image_tokens_in_order_including_spaces(self):
        import pre_invocation_images as pii

        text = "Hello [@/tmp/my images/001.png] world [@/tmp/002.jpg] again [@/tmp/my images/001.png]"
        tokens = pii.extract_image_tokens(text)
        self.assertEqual(
            tokens,
            ["/tmp/my images/001.png", "/tmp/002.jpg", "/tmp/my images/001.png"],
        )

    def test_supports_all_image_extensions_case_insensitively(self):
        import pre_invocation_images as pii

        exts = ["png", "jpg", "jpeg", "pjp", "pjpeg", "gif", "webp", "bmp", "tif", "tiff", "svg", "PNG", "JPEG"]
        text = " ".join(f"[@/tmp/img.{ext}]" for ext in exts)
        tokens = pii.extract_image_tokens(text)
        self.assertEqual(len(tokens), len(exts))

    def test_returns_empty_inject_steps_when_invocation_num_gt_zero_or_malformed(self):
        import pre_invocation_images as pii

        img = self.tmp_path / "001.png"
        img.write_bytes(b"PNG")

        for raw_in in [
            json.dumps({"invocationNum": 1, "lastUserInput": f"[@{img}]"}),
            "{bad json",
            "",
        ]:
            stdout = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO(raw_in)), mock.patch("sys.stdout", stdout):
                rc = pii.main()
            self.assertEqual(rc, 0)
            out = json.loads(stdout.getvalue())
            self.assertEqual(out, {"injectSteps": [], "terminationBehavior": ""})

    def test_returns_empty_inject_steps_when_no_inline_image_tokens(self):
        import pre_invocation_images as pii

        stdout = io.StringIO()
        raw_in = json.dumps({"invocationNum": 0, "lastUserInput": "Just normal text"})
        with mock.patch("sys.stdin", io.StringIO(raw_in)), mock.patch("sys.stdout", stdout):
            rc = pii.main()
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(stdout.getvalue()), {"injectSteps": [], "terminationBehavior": ""})

    def test_emits_strict_preinvocation_protojson_with_verified_and_missing_paths(self):
        import pre_invocation_images as pii

        img1 = self.tmp_path / "001.png"
        img1.write_bytes(b"PNG")
        missing = self.tmp_path / "002.jpg"

        raw_in = json.dumps({
            "invocationNum": 0,
            "lastUserInput": f"Check [@{img1}] then [@{missing}] and repeat [@{img1}]",
        })
        stdout = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(raw_in)), mock.patch("sys.stdout", stdout):
            rc = pii.main()

        self.assertEqual(rc, 0)
        out = json.loads(stdout.getvalue())
        self.assertEqual(out["terminationBehavior"], "")
        self.assertEqual(len(out["injectSteps"]), 1)
        msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn(str(img1), msg)
        self.assertIn(str(missing), msg)
        self.assertIn("Do NOT call read_file on missing paths", msg)
        self.assertEqual(msg.count(f"read_file on: {img1}"), 1)

    def test_ignores_non_image_or_relative_tokens_safely(self):
        import pre_invocation_images as pii

        text = "[@relative/img.png] [@/tmp/notes.txt] [@/tmp/script.py] [@]"
        self.assertEqual(pii.extract_image_tokens(text), [])


if __name__ == "__main__":
    unittest.main()
