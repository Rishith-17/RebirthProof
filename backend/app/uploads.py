"""Secure handling of single-file and ZIP uploads."""
from __future__ import annotations

import io
import posixpath
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

from . import config


class UploadError(ValueError):
    pass


_BAD_CHARS = re.compile(r"[\x00-\x1f<>:\"|?*]")


def safe_relpath(name: str) -> str:
    """Normalise an archive/client path; reject absolute paths, drive letters and traversal."""
    if not name or len(name) > 255:
        raise UploadError("invalid file name length")
    name = name.replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise UploadError(f"absolute path not allowed: {name!r}")
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise UploadError(f"path traversal not allowed: {name!r}")
    if any(_BAD_CHARS.search(p) or p.endswith((" ", ".")) for p in parts):
        raise UploadError(f"illegal characters in path: {name!r}")
    rel = posixpath.join(*parts)
    if PurePosixPath(rel).is_absolute():
        raise UploadError("absolute path not allowed")
    return rel


def _decode(rel: str, data: bytes) -> str:
    if b"\x00" in data:
        raise UploadError(f"binary content not allowed: {rel}")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def extract_upload(filename: str, data: bytes) -> tuple[list[tuple[str, str]], list[str]]:
    """Return ([(relpath, text)], skipped) from a raw upload (single file or .zip)."""
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise UploadError(f"upload exceeds {config.MAX_UPLOAD_BYTES} bytes")
    base = safe_relpath(PurePosixPath(filename.replace("\\", "/")).name or "upload")
    if base.lower().endswith(".zip"):
        return _extract_zip(data)
    ext = PurePosixPath(base).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise UploadError(f"file type {ext or '(none)'} not allowed")
    if len(data) > config.MAX_FILE_BYTES:
        raise UploadError(f"file exceeds {config.MAX_FILE_BYTES} bytes")
    return [(base, _decode(base, data))], []


def _extract_zip(data: bytes) -> tuple[list[tuple[str, str]], list[str]]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise UploadError("invalid ZIP archive") from e
    infos = zf.infolist()
    if len(infos) > config.MAX_ZIP_ENTRIES:
        raise UploadError(f"ZIP has more than {config.MAX_ZIP_ENTRIES} entries")
    out, skipped, seen, total = [], [], set(), 0
    for info in infos:
        if info.is_dir():
            continue
        rel = safe_relpath(info.filename)
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise UploadError(f"symbolic links not allowed: {rel}")
        if info.flag_bits & 0x1:
            raise UploadError(f"encrypted entries not allowed: {rel}")
        if PurePosixPath(rel).suffix.lower() not in config.ALLOWED_EXTENSIONS:
            skipped.append(rel)
            continue
        if info.file_size > config.MAX_FILE_BYTES:
            raise UploadError(f"{rel} exceeds {config.MAX_FILE_BYTES} bytes")
        if info.compress_size and info.file_size / info.compress_size > config.MAX_COMPRESSION_RATIO:
            raise UploadError(f"suspicious compression ratio for {rel}")
        key = rel.lower()
        if key in seen:
            raise UploadError(f"duplicate path in ZIP: {rel}")
        seen.add(key)
        with zf.open(info) as fh:  # bounded read: never trust header sizes
            blob = fh.read(config.MAX_FILE_BYTES + 1)
        if len(blob) > config.MAX_FILE_BYTES:
            raise UploadError(f"{rel} exceeds {config.MAX_FILE_BYTES} bytes")
        total += len(blob)
        if total > config.MAX_ZIP_TOTAL_BYTES:
            raise UploadError("ZIP total uncompressed size exceeds limit")
        out.append((rel, _decode(rel, blob)))
    if not out:
        raise UploadError("ZIP contains no supported files")
    return out, skipped


def write_within(base: Path, rel: str, text: str) -> Path:
    """Write text under base, refusing anything that resolves outside it."""
    base = base.resolve()
    target = (base / safe_relpath(rel)).resolve()
    if not target.is_relative_to(base):
        raise UploadError("path escapes project directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="")
    return target
