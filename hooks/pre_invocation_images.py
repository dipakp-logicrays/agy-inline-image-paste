#!/usr/bin/env python3
"""Antigravity PreInvocation hook that resolves [@/abs/path/to/image.ext] tokens in turn order."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

IMAGE_EXT_PATTERN = r"(?:png|jpe?g|pjp|pjpeg|gif|webp|bmp|tiff?|svg)"
INLINE_IMAGE_RE = re.compile(
    rf"\[@(/(?:[^\]\r\n])+\.{IMAGE_EXT_PATTERN})\]",
    re.IGNORECASE,
)


def extract_image_tokens(text: str) -> list[str]:
    """Return all absolute inline image paths from [@/abs/path.ext] tokens in order."""
    if not text:
        return []
    return [match.group(1) for match in INLINE_IMAGE_RE.finditer(text)]


def _empty_result() -> dict:
    return {"injectSteps": [], "terminationBehavior": ""}


def build_preinvocation_result(payload: dict) -> dict:
    """Build strict PreInvocationHookResult protojson output."""
    if int(payload.get("invocationNum", -1)) != 0:
        return _empty_result()

    user_input = payload.get("lastUserInput")
    if not isinstance(user_input, str) or not user_input:
        return _empty_result()

    paths = extract_image_tokens(user_input)
    if not paths:
        return _empty_result()

    lines = [
        "Inline image tokens detected in the user prompt (in exact inline order):",
    ]
    seen_verified: set[str] = set()
    for idx, raw_path in enumerate(paths, start=1):
        resolved = Path(raw_path)
        if resolved.is_file():
            if raw_path in seen_verified:
                lines.append(f"{idx}. Duplicate reference to already-listed image: {raw_path}")
            else:
                seen_verified.add(raw_path)
                lines.append(f"{idx}. Verified image — call read_file on: {raw_path}")
        else:
            lines.append(f"{idx}. Missing image file (Do NOT call read_file on missing paths): {raw_path}")

    lines.append(
        "Read every verified image path via read_file in order before responding, "
        "treating each image at its exact inline position in the prompt."
    )

    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": "\n".join(lines),
                }
            }
        ],
        "terminationBehavior": "",
    }


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        print(json.dumps(_empty_result()))
        return 0

    if not isinstance(payload, dict):
        print(json.dumps(_empty_result()))
        return 0

    result = build_preinvocation_result(payload)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
