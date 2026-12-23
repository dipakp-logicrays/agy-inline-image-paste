#!/usr/bin/env python3
"""Antigravity SessionStart hook that records the latest conversationId for per-session image folders."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

CACHE_DIR = Path.home() / "Pictures" / "gemini" / "antigravity-cli" / "cache" / "inline-images"


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}

    conv_id = str(payload.get("conversationId") or "").strip()
    if conv_id:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            state_path = CACHE_DIR / ".active_session.json"
            state_path.write_text(
                json.dumps({"conversationId": conv_id, "startedAt": time.time()}),
                encoding="utf-8",
            )
        except OSError:
            pass

    print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
