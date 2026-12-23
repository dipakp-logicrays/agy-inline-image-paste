import json
import os
import subprocess
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = Path.home() / "Pictures" / "gemini" / "antigravity-cli" / "cache" / "inline-images"


class TestPluginManifest(unittest.TestCase):
    def test_creates_plugin_json_with_valid_name_version_and_description_fields(self):
        plugin_json_path = PLUGIN_ROOT / "plugin.json"
        self.assertTrue(plugin_json_path.is_file(), f"Missing {plugin_json_path}")
        data = json.loads(plugin_json_path.read_text(encoding="utf-8"))
        self.assertEqual(data.get("name"), "inline-image-paste")
        self.assertTrue(data.get("version"))
        self.assertTrue(data.get("description"))

    def test_places_hooks_json_directly_at_plugin_root_using_antigravity_schema(self):
        hooks_json_path = PLUGIN_ROOT / "hooks.json"
        self.assertTrue(hooks_json_path.is_file(), f"Missing {hooks_json_path}")
        data = json.loads(hooks_json_path.read_text(encoding="utf-8"))
        self.assertIn("inline-image-paste", data)
        self.assertNotIn("hooks", data)

    def test_creates_cache_directory(self):
        self.assertTrue(CACHE_DIR.is_dir(), f"Missing cache directory {CACHE_DIR}")

    def test_creates_scripts_hooks_rules_and_tests_subdirectories(self):
        for sub in ("scripts", "hooks", "rules", "tests"):
            self.assertTrue((PLUGIN_ROOT / sub).is_dir(), f"Missing subdir {sub}")

    def test_validates_plugin_manifests_cleanly_via_agy_plugin_validate_strict(self):
        result = subprocess.run(
            ["agy", "plugin", "validate", str(PLUGIN_ROOT), "--strict"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"agy plugin validate --strict failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
