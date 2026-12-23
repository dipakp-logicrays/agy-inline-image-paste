#!/usr/bin/env python3
"""Extract an image from the X11 clipboard into a per-session 001-numbered cache file."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

DEFAULT_CACHE_DIR = Path.home() / "Pictures" / "gemini" / "antigravity-cli" / "cache" / "inline-images"
XCLIP_TIMEOUT_SEC = 5
CONVERT_TIMEOUT_SEC = 10
DEFAULT_MAX_AGE_HOURS = 24

# Lossless / native vision formats prioritized ahead of lossy or legacy formats.
MIME_PRIORITY = [
    "image/png",
    "image/x-png",
    "image/webp",
    "image/gif",
    "image/jpeg",
    "image/jpg",
    "image/pjpeg",
    "image/svg+xml",
    "image/tiff",
    "image/bmp",
    "image/x-bmp",
    "image/x-ms-bmp",
]

MIME_TO_EXT = {
    "image/png": "png",
    "image/x-png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/pjpeg": "jpg",
    "image/svg+xml": "svg",
    "image/tiff": "tiff",
    "image/bmp": "bmp",
    "image/x-bmp": "bmp",
    "image/x-ms-bmp": "bmp",
}

DIRECT_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}
CONVERT_TO_JPG_EXTS = {"pjp", "pjpeg"}
CONVERT_TO_PNG_EXTS = {"bmp", "tif", "tiff", "svg"}
SUPPORTED_FILE_EXTS = DIRECT_EXTS | CONVERT_TO_JPG_EXTS | CONVERT_TO_PNG_EXTS

NUMBERED_FILE_RE = re.compile(r"^(\d{3,})\.[A-Za-z0-9]+$")


class ClipboardImageError(RuntimeError):
    """Raised when clipboard extraction or image conversion fails."""


def sanitize_session_key(raw: str | None) -> str:
    """Normalize session key into a filesystem-safe identifier."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (raw or "").strip()).strip("_")
    return cleaned or "default"


def select_image_mime(targets: list[str]) -> str | None:
    """Select the highest-priority supported image MIME type from xclip TARGETS."""
    normalized = {t.strip().lower(): t.strip() for t in targets if t.strip()}
    for preferred in MIME_PRIORITY:
        if preferred in normalized:
            return normalized[preferred]
    return None


def get_clipboard_targets() -> list[str]:
    """Query X11 clipboard TARGETS via xclip."""
    res = subprocess.run(
        ["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"],
        capture_output=True,
        text=True,
        timeout=XCLIP_TIMEOUT_SEC,
        check=True,
    )
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def read_clipboard_bytes(target: str) -> bytes:
    """Read raw bytes for a specific X11 clipboard MIME target."""
    res = subprocess.run(
        ["xclip", "-selection", "clipboard", "-t", target, "-o"],
        capture_output=True,
        timeout=XCLIP_TIMEOUT_SEC,
        check=True,
    )
    return res.stdout


def next_sequence_number(session_dir: Path) -> int:
    """Return the next 1-based sequence index (1 -> 001) in session_dir."""
    highest = 0
    if session_dir.exists():
        for entry in session_dir.iterdir():
            if not entry.is_file():
                continue
            match = NUMBERED_FILE_RE.match(entry.name)
            if match:
                highest = max(highest, int(match.group(1)))
    return highest + 1


def prune_expired_cache(cache_dir: Path, max_age_hours: int = DEFAULT_MAX_AGE_HOURS) -> None:
    """Remove cached image files older than max_age_hours and empty session directories."""
    if not cache_dir.is_dir():
        return
    cutoff = time.time() - (max_age_hours * 3600)
    for root, dirs, files in os.walk(cache_dir, topdown=False):
        root_path = Path(root)
        for name in files:
            if name.startswith("."):
                continue
            file_path = root_path / name
            try:
                if file_path.stat().st_mtime < cutoff:
                    file_path.unlink()
            except OSError:
                continue
        for name in dirs:
            dir_path = root_path / name
            try:
                if not any(dir_path.iterdir()):
                    dir_path.rmdir()
            except OSError:
                continue


def _convert_image(src_path: Path, src_ext: str, dst_path: Path) -> None:
    """Normalize exotic image formats into raster PNG/JPEG using ImageMagick convert."""
    if src_ext == "svg":
        cmd = ["convert", "-background", "none", str(src_path), str(dst_path)]
    elif src_ext in {"tif", "tiff"}:
        cmd = ["convert", f"{src_path}[0]", str(dst_path)]
    else:
        cmd = ["convert", str(src_path), str(dst_path)]

    try:
        subprocess.run(
            cmd,
            capture_output=True,
            timeout=CONVERT_TIMEOUT_SEC,
            check=True,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        raise ClipboardImageError(f"Failed to convert .{src_ext} image via convert: {exc}") from exc


def _resolve_target_ext(src_ext: str) -> tuple[str, bool]:
    """Return (final_ext, needs_convert) for an input image extension."""
    ext = src_ext.lower().lstrip(".")
    if ext == "jpeg":
        return "jpg", False
    if ext in DIRECT_EXTS:
        return ext, False
    if ext in CONVERT_TO_JPG_EXTS:
        return "jpg", True
    if ext in CONVERT_TO_PNG_EXTS:
        return "png", True
    raise ClipboardImageError(f"Unsupported image extension: .{ext}")


def _write_or_normalize_file(
    raw_bytes: bytes | None,
    src_file: Path | None,
    src_ext: str,
    session_dir: Path,
) -> Path:
    """Persist raw bytes or an existing file into session_dir with 001-based naming."""
    final_ext, needs_convert = _resolve_target_ext(src_ext)
    seq = next_sequence_number(session_dir)
    dest_path = (session_dir / f"{seq:03d}.{final_ext}").resolve()

    if not needs_convert:
        if raw_bytes is not None:
            dest_path.write_bytes(raw_bytes)
        elif src_file is not None:
            shutil.copyfile(src_file, dest_path)
        return dest_path

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_src = Path(tmp_dir) / f"input.{src_ext.lower().lstrip('.')}"
        if raw_bytes is not None:
            tmp_src.write_bytes(raw_bytes)
        elif src_file is not None:
            shutil.copyfile(src_file, tmp_src)
        _convert_image(tmp_src, src_ext.lower().lstrip("."), dest_path)

    if not dest_path.is_file() or dest_path.stat().st_size == 0:
        raise ClipboardImageError("Converted image output was empty.")
    return dest_path


def _parse_first_image_uri(uri_bytes: bytes) -> Path | None:
    """Return the first existing local image Path from a text/uri-list payload."""
    text = uri_bytes.decode("utf-8", errors="replace")
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parsed = urlparse(stripped)
        if parsed.scheme and parsed.scheme != "file":
            continue
        local_path = Path(unquote(parsed.path if parsed.scheme == "file" else stripped))
        ext = local_path.suffix.lower().lstrip(".")
        if ext in SUPPORTED_FILE_EXTS and local_path.is_file():
            return local_path
    return None


def extract_clipboard_image(
    cache_dir: Path = DEFAULT_CACHE_DIR,
    session_key: str = "default",
    max_age_hours: int = DEFAULT_MAX_AGE_HOURS,
) -> str:
    """Extract clipboard image into per-session 001.<ext> file and return [@/path]."""
    prune_expired_cache(cache_dir, max_age_hours=max_age_hours)
    safe_key = sanitize_session_key(session_key)
    session_dir = cache_dir / safe_key
    session_dir.mkdir(parents=True, exist_ok=True)

    try:
        targets = get_clipboard_targets()
    except (subprocess.SubprocessError, OSError) as exc:
        raise ClipboardImageError(f"Failed to read clipboard targets: {exc}") from exc

    mime = select_image_mime(targets)
    if mime is not None:
        try:
            payload = read_clipboard_bytes(mime)
        except (subprocess.SubprocessError, OSError) as exc:
            raise ClipboardImageError(f"Failed to read clipboard image ({mime}): {exc}") from exc
        if not payload:
            raise ClipboardImageError(f"Clipboard image payload for {mime} was empty.")
        src_ext = "pjpeg" if mime.lower() == "image/pjpeg" else MIME_TO_EXT[mime.lower()]
        saved = _write_or_normalize_file(payload, None, src_ext, session_dir)
        return f"[@{saved}]"

    lower_targets = {t.lower(): t for t in targets}
    if "text/uri-list" in lower_targets:
        try:
            uri_payload = read_clipboard_bytes(lower_targets["text/uri-list"])
        except (subprocess.SubprocessError, OSError) as exc:
            raise ClipboardImageError(f"Failed to read clipboard file URI list: {exc}") from exc
        image_file = _parse_first_image_uri(uri_payload)
        if image_file is not None:
            saved = _write_or_normalize_file(None, image_file, image_file.suffix, session_dir)
            return f"[@{saved}]"

    raise ClipboardImageError("No supported image found in clipboard.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Save X11 clipboard image and print [@/path].")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--session-key", default="default")
    parser.add_argument("--max-age-hours", type=int, default=DEFAULT_MAX_AGE_HOURS)
    args = parser.parse_args(argv)

    try:
        token = extract_clipboard_image(
            cache_dir=args.cache_dir,
            session_key=args.session_key,
            max_age_hours=args.max_age_hours,
        )
    except ClipboardImageError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
