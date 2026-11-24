"""Store tutor screenshots locally and pass explicit references to a provider."""
import base64
import binascii
import hashlib
from pathlib import Path
import re
import tempfile

from .judge import FILES


IMAGE_LIMIT = 8 * 1024 * 1024
REFERENCE_LIMIT = 8
SNIPPET_LIMIT = 16_000
FORMATS = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}


def image_suffix(header):
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if header.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return ".webp"
    raise ValueError("Choose a PNG, JPEG, or WebP screenshot.")


def _display_name(filename):
    if not isinstance(filename, str):
        raise ValueError("A screenshot needs a filename.")
    name = filename.replace("\\", "/").split("/")[-1].strip()
    if not name or len(name) > 255 or any(ord(c) < 32 for c in name):
        raise ValueError("Choose a screenshot with a valid filename.")
    return name


def store_image(root, filename, data):
    name = _display_name(filename)
    if not isinstance(data, str) or len(data) > ((IMAGE_LIMIT + 2) // 3) * 4:
        raise ValueError("Choose a screenshot up to 8 MiB.")
    try:
        content = base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid screenshot encoding.") from exc
    if len(content) > IMAGE_LIMIT:
        raise ValueError("Choose a screenshot up to 8 MiB.")
    suffix = image_suffix(content[:12])
    digest = hashlib.sha256(content).hexdigest()
    directory = Path(root) / ".algo-study" / "tutor-images"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    final = directory / (digest + suffix)
    if not final.exists():
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            temp.write_bytes(content)
            temp.replace(final)
        finally:
            temp.unlink(missing_ok=True)
    return {"type": "image", "id": digest, "name": name}


def image_file(root, digest):
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid screenshot reference.")
    directory = Path(root) / ".algo-study" / "tutor-images"
    for suffix, mime in FORMATS.items():
        path = directory / (digest + suffix)
        if path.is_file():
            return path, mime
    raise ValueError("This screenshot is no longer on disk. Attach it again.")


def prepare_references(root, refs, filename, provider, images, *, historical=False):
    """Images contains the ordered Codex inputs, or locally recognized text for Qode."""
    if not isinstance(refs, list) or len(refs) > REFERENCE_LIMIT:
        raise ValueError("Attach up to eight references per question.")
    prepared = []
    text_total = 0
    allowed_files = {filename, *(str(Path(filename).with_name(name)) for name in FILES.values())}
    for ref in refs:
        if not isinstance(ref, dict):
            raise ValueError("Malformed tutor reference.")
        if ref.get("type") == "code":
            start, end, snippet = ref.get("start"), ref.get("end"), ref.get("text")
            if (not isinstance(ref.get("file"), str) or ref["file"] not in allowed_files
                    or type(start) is not int or type(end) is not int
                    or not 1 <= start <= end or not isinstance(snippet, str)
                    or not 0 < len(snippet) <= SNIPPET_LIMIT
                    or end != start + snippet.count("\n") - int(snippet.endswith("\n"))):
                raise ValueError("Invalid line selection for this solution.")
            text_total += len(snippet)
            if text_total > 24_000:
                raise ValueError("Select up to 24,000 characters of code per question.")
            prepared.append({"file": ref["file"], "start": start, "end": end, "selection": snippet})
        elif ref.get("type") == "image":
            name = _display_name(ref.get("name"))
            digest = ref.get("id")
            # Older pictures keep their labels after the visual context is full.
            if historical and len(images) >= 4 and digest not in images:
                prepared.append({"screenshot": name, "archived": True})
                continue
            try:
                path, _ = image_file(root, digest)
            except ValueError:
                if not historical:
                    raise
                prepared.append({"screenshot": name, "unavailable": True})
                continue
            if digest not in images:
                if provider == "qode":
                    from .importer import _ocr_text
                    try:
                        images[digest] = _ocr_text(root, path)[:12_000]
                    except (ValueError, RuntimeError, OSError):
                        if not historical:
                            raise
                        images[digest] = None
                else:
                    images[digest] = path
            if provider == "qode":
                if images[digest] is None:
                    prepared.append({"screenshot": name, "ocr_unavailable": True})
                else:
                    prepared.append({"screenshot": name, "local_ocr_text": images[digest]})
            else:
                prepared.append({"screenshot": name, "image_number": list(images).index(digest) + 1})
        else:
            raise ValueError("Unknown tutor reference type.")
    return prepared
