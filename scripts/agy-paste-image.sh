#!/usr/bin/env bash
set -euo pipefail

notify_error() {
  local msg="$1"
  printf '%s\n' "$msg" >&2
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -u normal "Antigravity Inline Image Paste" "$msg" || true
  fi
}

for cmd in xclip python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    notify_error "Missing required tool '$cmd'. Install dependencies with: sudo apt install -y xdotool xclip imagemagick"
    exit 1
  fi
done

if ! command -v xdotool >/dev/null 2>&1; then
  notify_error "Missing 'xdotool'. Install it with: sudo apt install -y xdotool"
  exit 1
fi

REAL_SCRIPT="$(readlink -f "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(dirname "$REAL_SCRIPT")"
EXTRACTOR="$SCRIPT_DIR/clipboard_to_file.py"

if [ ! -f "$EXTRACTOR" ]; then
  notify_error "Missing extractor script: $EXTRACTOR"
  exit 1
fi

derive_session_key() {
  local win_id win_title active_json conv_id
  win_id="$(xdotool getactivewindow 2>/dev/null || echo '0')"
  win_title="$(xdotool getactivewindow getwindowname 2>/dev/null || echo '')"
  active_json="$HOME/Pictures/gemini/antigravity-cli/cache/inline-images/.active_session.json"
  conv_id=""
  if [ -f "$active_json" ]; then
    conv_id="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("conversationId",""))' "$active_json" 2>/dev/null || true)"
  fi
  python3 - "$win_id" "$win_title" "$conv_id" <<'PY'
import hashlib, sys
win_id, win_title, conv_id = sys.argv[1], sys.argv[2], sys.argv[3]
if win_title.strip() in ("", "Antigravity CLI", "Terminal") and conv_id:
    seed = f"{win_id}:{conv_id}"
else:
    seed = f"{win_id}:{win_title}"
digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:8]
print(f"s_{win_id}_{digest}")
PY
}

SESSION_KEY="${AGY_SESSION_KEY:-$(derive_session_key)}"

ERR_FILE="$(mktemp)"
cleanup() {
  rm -f "$ERR_FILE"
}
trap cleanup EXIT

if ! RAW_TOKEN="$(python3 "$EXTRACTOR" --session-key "$SESSION_KEY" 2>"$ERR_FILE")"; then
  ERR_MSG="$(cat "$ERR_FILE" 2>/dev/null || true)"
  [ -n "$ERR_MSG" ] || ERR_MSG="No supported image found in clipboard."
  notify_error "$ERR_MSG"
  exit 1
fi

# Strip carriage returns/newlines so xdotool never submits the prompt early.
TOKEN="$(printf '%s' "$RAW_TOKEN" | tr -d '\r\n')"
if [ -z "$TOKEN" ]; then
  notify_error "Extracted image token was empty."
  exit 1
fi

DELAY_SEC="${AGY_PASTE_DELAY_SEC:-0.2}"
if [ "$DELAY_SEC" != "0" ]; then
  sleep "$DELAY_SEC"
fi

printf '%s ' "$TOKEN" | xdotool type --clearmodifiers --delay 2 --file -
