"""Serve the local walkthrough matched to an exercise and its catalog video ID."""
import json
import os
from pathlib import Path
import re

from . import judge, materials


MEDIA_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mkv": "video/x-matroska"}


COURSE_FOLDERS = {
    "system-design": "System Design",
    "data-structures-and-algorithms": "Data Structures and Algorithms",
}


def course_catalog(root, collection):
    if collection not in COURSE_FOLDERS:
        raise LookupError("Unknown course collection.")
    return json.loads((root / "catalog" / f"{collection}.json").read_text(encoding="utf-8"))


def archive_directory(root):
    return Path(os.environ.get("ALGO_STUDY_VIDEO_DIR") or root / ".algo-study/videos")


def video_file(root, slug, collection="problems", *, entries=None):
    archive = archive_directory(root)
    if collection == "problems":
        judge.get_problem(root, slug)
        pack = materials.read(root, slug)
        match = re.fullmatch(r"https://www\.youtube\.com/watch\?v=([\w-]{11})", pack["video"]) if pack else None
        video_id = match[1] if match else None
    elif collection in COURSE_FOLDERS:
        archive = archive / COURSE_FOLDERS[collection]
        video_id = next((lesson.get("video_id") for section in course_catalog(root, collection)["sections"]
                         for lesson in section["lessons"] if lesson["slug"] == slug), None)
    else:
        raise LookupError("Unknown video collection.")
    if video_id:
        if entries is None:
            entries = archive.iterdir() if archive.is_dir() else ()
        stem = f" - {slug} [{video_id}]"
        for file in entries:
            if (file.stem[3:] == stem and re.fullmatch(r"[0-9]{3}", file.name[:3])
                    and file.suffix in MEDIA_TYPES and not file.is_symlink() and file.is_file()):
                return file
    raise LookupError("No local walkthrough for this problem yet.")


def byte_range(header, size):
    """Return inclusive bounds of a single HTTP byte range."""
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if not match or not any(match.groups()) or not size:
        raise ValueError("Unsatisfiable byte range")
    start, end = match.groups()
    if start:
        first = int(start)
        last = min(int(end), size - 1) if end else size - 1
    else:
        first, last = max(0, size - int(end)), size - 1
    if first > last:
        raise ValueError("Unsatisfiable byte range")
    return first, last


def stream(handler, path):
    with path.open("rb") as file:
        size = os.fstat(file.fileno()).st_size
        header = handler.headers.get("Range")
        try:
            first, last = byte_range(header, size) if header is not None else (0, size - 1)
        except ValueError:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{size}")
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
        remaining = last - first + 1
        handler.send_response(206 if header is not None else 200)
        handler.send_header("Content-Type", MEDIA_TYPES[path.suffix])
        handler.send_header("Accept-Ranges", "bytes")
        handler.send_header("Content-Length", str(remaining))
        handler.send_header("X-Content-Type-Options", "nosniff")
        if header is not None:
            handler.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        handler.end_headers()
        if handler.command == "HEAD":
            return
        file.seek(first)
        while remaining:
            chunk = file.read(min(remaining, 256 * 1024))
            if not chunk:
                return
            handler.wfile.write(chunk)
            remaining -= len(chunk)
