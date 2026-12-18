import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"


def _make_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class TestX11Scripts(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)
        self.bin_dir = self.tmp / "bin"
        self.bin_dir.mkdir()
        self.state_dir = self.tmp / "state"
        self.state_dir.mkdir()

    def tearDown(self):
        self.tmpdir.cleanup()

    def _base_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env["HOME"] = str(self.tmp / "home")
        Path(env["HOME"]).mkdir(exist_ok=True)
        env["AGY_PASTE_DELAY_SEC"] = "0"
        return env

    def test_fails_gracefully_with_clear_install_message_when_xdotool_is_missing(self):
        paste_sh = SCRIPTS_DIR / "agy-paste-image.sh"
        self.assertTrue(paste_sh.is_file(), f"Missing {paste_sh}")

        # Provide xclip, python3, notify-send, and coreutils without xdotool (hermetic even if xdotool is installed in /usr/bin)
        _make_executable(self.bin_dir / "xclip", "#!/bin/sh\nexit 0\n")
        _make_executable(self.bin_dir / "python3", "#!/bin/sh\nexit 0\n")
        for core in ("readlink", "dirname", "mktemp", "cat", "tr", "sleep", "rm"):
            resolved = shutil.which(core)
            if resolved:
                (self.bin_dir / core).symlink_to(resolved)
        _make_executable(
            self.bin_dir / "notify-send",
            f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {self.state_dir / 'notify.log'}\n",
        )
        env = self._base_env()
        env["PATH"] = f"{self.bin_dir}"

        res = subprocess.run(["/bin/bash", str(paste_sh)], env=env, capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("sudo apt install -y xdotool", res.stderr)
        self.assertIn("xdotool", (self.state_dir / "notify.log").read_text(encoding="utf-8"))

    def test_resolves_clipboard_extractor_via_symlink_and_types_token_without_newline(self):
        paste_sh = SCRIPTS_DIR / "agy-paste-image.sh"
        self.assertTrue(paste_sh.is_file(), f"Missing {paste_sh}")

        # Stage minimal scripts dir with fake clipboard_to_file.py
        fake_plugin = self.tmp / "fake_plugin"
        fake_scripts = fake_plugin / "scripts"
        fake_scripts.mkdir(parents=True)
        shutil.copy2(paste_sh, fake_scripts / "agy-paste-image.sh")
        (fake_scripts / "agy-paste-image.sh").chmod(0o755)

        _make_executable(
            fake_scripts / "clipboard_to_file.py",
            (
                "#!/usr/bin/env python3\n"
                "import sys\n"
                f"open('{self.state_dir / 'ctf_args.txt'}', 'w').write(' '.join(sys.argv[1:]))\n"
                "print('[@/tmp/my cache/001.png]')\n"
            ),
        )
        symlink_path = self.tmp / "local_bin" / "agy-paste-image"
        symlink_path.parent.mkdir()
        symlink_path.symlink_to(fake_scripts / "agy-paste-image.sh")

        _make_executable(self.bin_dir / "xclip", "#!/bin/sh\nexit 0\n")
        _make_executable(
            self.bin_dir / "xdotool",
            (
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "if sys.argv[1] == 'getactivewindow':\n"
                "    if len(sys.argv) > 2 and sys.argv[2] == 'getwindowname':\n"
                "        print('Antigravity CLI • session one')\n"
                "    else:\n"
                "        print('123456')\n"
                "elif sys.argv[1] == 'type':\n"
                f"    open('{self.state_dir / 'typed_args.txt'}', 'w').write(' '.join(sys.argv[1:]))\n"
                f"    open('{self.state_dir / 'typed_stdin.txt'}', 'wb').write(sys.stdin.buffer.read())\n"
            ),
        )

        env = self._base_env()
        env["PATH"] = f"{self.bin_dir}:{os.environ['PATH']}"

        res = subprocess.run([str(symlink_path)], env=env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

        typed = (self.state_dir / "typed_stdin.txt").read_text(encoding="utf-8")
        self.assertEqual(typed, "[@/tmp/my cache/001.png] ")
        self.assertNotIn("\n", typed)
        self.assertNotIn("\r", typed)
        typed_args = (self.state_dir / "typed_args.txt").read_text(encoding="utf-8")
        self.assertIn("--clearmodifiers", typed_args)
        self.assertIn("--file -", typed_args)
        ctf_args = (self.state_dir / "ctf_args.txt").read_text(encoding="utf-8")
        self.assertIn("--session-key", ctf_args)

    def test_sends_notification_and_exits_nonzero_when_clipboard_has_no_image(self):
        paste_sh = SCRIPTS_DIR / "agy-paste-image.sh"
        self.assertTrue(paste_sh.is_file(), f"Missing {paste_sh}")

        fake_scripts = self.tmp / "noimg_scripts"
        fake_scripts.mkdir()
        shutil.copy2(paste_sh, fake_scripts / "agy-paste-image.sh")
        (fake_scripts / "agy-paste-image.sh").chmod(0o755)
        _make_executable(
            fake_scripts / "clipboard_to_file.py",
            "#!/usr/bin/env python3\nimport sys\nprint('No supported image found in clipboard.', file=sys.stderr)\nsys.exit(1)\n",
        )
        _make_executable(self.bin_dir / "xclip", "#!/bin/sh\nexit 0\n")
        _make_executable(
            self.bin_dir / "xdotool",
            "#!/bin/sh\nif [ \"$1\" = \"getactivewindow\" ]; then echo 999; fi\n",
        )
        _make_executable(
            self.bin_dir / "notify-send",
            f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {self.state_dir / 'notify_empty.log'}\n",
        )

        env = self._base_env()
        env["PATH"] = f"{self.bin_dir}:{os.environ['PATH']}"

        res = subprocess.run([str(fake_scripts / "agy-paste-image.sh")], env=env, capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("No supported image", (self.state_dir / "notify_empty.log").read_text(encoding="utf-8"))

    def _run_installer_with_fake_gsettings(self, initial_db: dict[str, str]) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
        import json

        installer = SCRIPTS_DIR / "install-shortcut.sh"
        self.assertTrue(installer.is_file(), f"Missing {installer}")

        db_file = self.state_dir / "gsettings_db.json"
        db_file.write_text(json.dumps(initial_db), encoding="utf-8")

        _make_executable(self.bin_dir / "xclip", "#!/bin/sh\nexit 0\n")
        _make_executable(self.bin_dir / "xdotool", "#!/bin/sh\nexit 0\n")
        _make_executable(
            self.bin_dir / "gsettings",
            (
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                f"db_path = '{db_file}'\n"
                "db = json.load(open(db_path))\n"
                "op = sys.argv[1]\n"
                "key = f'{sys.argv[2]} {sys.argv[3]}'\n"
                "if op == 'get':\n"
                "    print(db.get(key, \"''\"))\n"
                "elif op == 'set':\n"
                "    db[key] = sys.argv[4]\n"
                "    json.dump(db, open(db_path, 'w'))\n"
            ),
        )

        env = self._base_env()
        env["PATH"] = f"{self.bin_dir}:{os.environ['PATH']}"
        res = subprocess.run([str(installer)], env=env, capture_output=True, text=True)
        return res, json.loads(db_file.read_text(encoding="utf-8"))

    def test_handles_empty_and_populated_custom_list_preserving_custom0_and_idempotent(self):
        # Empty @as []
        res1, db1 = self._run_installer_with_fake_gsettings({
            "org.cinnamon.desktop.keybindings custom-list": "@as []",
        })
        self.assertEqual(res1.returncode, 0, res1.stderr)
        self.assertEqual(db1["org.cinnamon.desktop.keybindings custom-list"], "['custom0']")
        slot0 = "org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom0/"
        self.assertEqual(db1[f"{slot0} binding"], "['<Primary><Alt>v']")
        self.assertNotIn("~", db1[f"{slot0} command"])
        self.assertTrue(db1[f"{slot0} command"].endswith("/.local/bin/agy-paste-image"))

        # Populated with existing custom0 (Flameshot Print)
        flameshot_slot = "org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom0/"
        populated = {
            "org.cinnamon.desktop.keybindings custom-list": "['__dummy__', 'custom0']",
            f"{flameshot_slot} name": "'flameshot'",
            f"{flameshot_slot} command": "'/usr/bin/flatpak run org.flameshot.Flameshot gui'",
            f"{flameshot_slot} binding": "['Print']",
        }
        res2, db2 = self._run_installer_with_fake_gsettings(populated)
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertEqual(
            db2["org.cinnamon.desktop.keybindings custom-list"],
            "['__dummy__', 'custom0', 'custom1']",
        )
        self.assertEqual(db2[f"{flameshot_slot} binding"], "['Print']")

        # Re-run idempotently: reuses custom1 without adding custom2
        res3, db3 = self._run_installer_with_fake_gsettings(db2)
        self.assertEqual(res3.returncode, 0, res3.stderr)
        self.assertEqual(
            db3["org.cinnamon.desktop.keybindings custom-list"],
            "['__dummy__', 'custom0', 'custom1']",
        )


if __name__ == "__main__":
    unittest.main()
