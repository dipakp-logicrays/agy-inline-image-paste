#!/usr/bin/env bash
set -euo pipefail

REAL_SCRIPT="$(readlink -f "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(dirname "$REAL_SCRIPT")"
PASTE_SCRIPT="$SCRIPT_DIR/agy-paste-image.sh"

LOCAL_BIN_DIR="$HOME/.local/bin"
SYMLINK_PATH="$LOCAL_BIN_DIR/agy-paste-image"
SHORTCUT_NAME="agy-inline-image-paste"
BINDING_ARRAY="['<Primary><Alt>v']"

mkdir -p "$LOCAL_BIN_DIR"
ln -sf "$PASTE_SCRIPT" "$SYMLINK_PATH"
chmod +x "$PASTE_SCRIPT" "$SCRIPT_DIR/clipboard_to_file.py"

if ! command -v xdotool >/dev/null 2>&1; then
  printf 'WARNING: xdotool is not installed. Run: sudo apt install -y xdotool\n' >&2
fi

if ! command -v gsettings >/dev/null 2>&1; then
  printf 'gsettings not found; created symlink %s, skipping Cinnamon shortcut registration.\n' "$SYMLINK_PATH" >&2
  exit 0
fi

python3 - "$SHORTCUT_NAME" "$SYMLINK_PATH" "$BINDING_ARRAY" <<'PY'
import ast
import re
import subprocess
import sys

shortcut_name, command_path, binding_array = sys.argv[1], sys.argv[2], sys.argv[3]
SCHEMA = "org.cinnamon.desktop.keybindings"
SLOT_SCHEMA_PREFIX = "org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings"


def gsettings_get(schema: str, key: str) -> str:
    res = subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, check=True)
    return res.stdout.strip()


def gsettings_set(schema: str, key: str, val: str) -> None:
    subprocess.run(["gsettings", "set", schema, key, val], check=True)


def parse_list(raw: str) -> list[str]:
    cleaned = raw.strip()
    if cleaned in ("@as []", "[]", ""):
        return []
    parsed = ast.literal_eval(cleaned)
    return [str(item) for item in parsed]


def unquote(raw: str) -> str:
    cleaned = raw.strip()
    try:
        val = ast.literal_eval(cleaned)
        return str(val)
    except Exception:
        return cleaned.strip("'\"")


current_list = parse_list(gsettings_get(SCHEMA, "custom-list"))

target_slot = None
used_indices: set[int] = set()
for item in current_list:
    match = re.fullmatch(r"custom(\d+)", item)
    if match:
        used_indices.add(int(match.group(1)))
    if item == "__dummy__":
        continue
    slot_schema = f"{SLOT_SCHEMA_PREFIX}/{item}/"
    existing_name = unquote(gsettings_get(slot_schema, "name"))
    existing_cmd = unquote(gsettings_get(slot_schema, "command"))
    if existing_name == shortcut_name or existing_cmd == command_path:
        target_slot = item

if target_slot is None:
    idx = 0
    while idx in used_indices:
        idx += 1
    target_slot = f"custom{idx}"
    current_list.append(target_slot)

slot_schema = f"{SLOT_SCHEMA_PREFIX}/{target_slot}/"
gsettings_set(slot_schema, "name", shortcut_name)
gsettings_set(slot_schema, "command", command_path)
gsettings_set(slot_schema, "binding", binding_array)
gsettings_set(SCHEMA, "custom-list", repr(current_list))
print(f"Registered Cinnamon shortcut {target_slot} ({binding_array}) -> {command_path}")
PY
