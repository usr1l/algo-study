"""Check the local judge and walkthroughs without running a learner's solution."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

from . import judge, videos


def _runner_error(language):
    sources = {
        "python": "def echo(value): return value\n",
        "javascript": "export function echo(value) { return value; }\n",
        "typescript": "export function echo(value: number): number { return value; }\n",
        "java": "class Solution { public int echo(int value) { return value; } }\n",
    }
    problem = {"slug": "runner-check", "title": "Runner check", "statement": "Return the input.",
               "parameters": [{"name": "value", "type": "int"}], "entrypoint": "echo",
               "returns": "int", "cases": [{"args": [7], "expected": 7}]}
    with tempfile.TemporaryDirectory(prefix="algo-flight-") as tmp:
        root = Path(tmp)
        judge.create_problem(root, problem)
        source = root / "problems" / problem["slug"] / judge.FILES[language]
        source.write_text(sources[language], encoding="utf-8")
        report = judge.run_problem(root, problem["slug"], language)
    if not report["passed"]:
        error = report.get("error") or next((row["error"] for row in report["results"] if "error" in row),
                                            "The sample returned the wrong answer.")
        return f"{language.title()} judge failed its startup test. {error}"
    return None


def _cloud_only_files(archive):
    # WSL's Linux stat does not expose Windows cloud placeholder attributes.
    if "microsoft" not in os.uname().release.lower() or not re.match(r"^/mnt/[a-z]/", str(archive.resolve())):
        return set()
    # FILE_ATTRIBUTE_OFFLINE, RECALL_ON_OPEN and RECALL_ON_DATA_ACCESS.
    # Read directory metadata before opening any bytes that might trigger a cloud download.
    command = ("$ErrorActionPreference='Stop'; Get-ChildItem -Force -File -LiteralPath . | "
               "Where-Object { [long]$_.Attributes -band 0x441000 } | ForEach-Object { $_.Name }")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                            cwd=archive.resolve(), capture_output=True, check=True, timeout=8)
    return set(result.stdout.decode("utf-8", errors="replace").splitlines())


def _video_check(root, slug, entries, cloud_only):
    try:
        path = videos.video_file(root, slug, entries=entries)
        if cloud_only is None:
            return {"ready": False, "detail": "Could not verify the archive's offline availability."}
        if path.name in cloud_only:
            return {"ready": False, "detail": "Cloud-only video. In File Explorer choose Always keep on this device."}
        with path.open("rb") as media:
            header = media.read(12)
        if path.suffix == ".mp4":
            valid = header[4:8] in (b"ftyp", b"moov", b"mdat", b"free", b"wide", b"skip") and len(header) == 12
        else:
            valid = header.startswith(b"\x1a\x45\xdf\xa3")
        if not valid:
            return {"ready": False, "detail": "Video file is empty or has an unrecognized media header."}
    except (LookupError, OSError, ValueError) as error:
        return {"ready": False, "detail": str(error)}
    return {"ready": True, "detail": "Local video available."}


def check(root, slugs, language):
    if not isinstance(slugs, list) or not all(isinstance(slug, str) for slug in slugs):
        raise ValueError("Provide a list of problem slugs.")
    language = judge.canonical_language(language)
    if not slugs:
        return {"items": []}
    runner_error = _runner_error(language)
    archive = videos.archive_directory(root)
    try:
        entries = list(archive.iterdir()) if archive.is_dir() else []
    except OSError:
        entries = []
    try:
        cloud_only = _cloud_only_files(archive) if entries else set()
    except (OSError, subprocess.SubprocessError):
        cloud_only = None
    items = []
    bundled = judge.curriculum(root)
    for slug in dict.fromkeys(slugs):
        count = 0
        try:
            problem = judge.get_problem(root, slug)
            count = len(problem["cases"])
            extra = judge.internal_cases(root, problem)
            if slug in bundled and not extra:
                raise ValueError("Bundled test cases are missing. Restore this problem's checks.json.")
            count += len(extra)
            tests = {"ready": not runner_error, "count": count,
                     "detail": runner_error or f"{count} local test case{'s' if count != 1 else ''}. Judge ready."}
        except (OSError, ValueError) as error:
            tests = {"ready": False, "count": count, "detail": str(error)}
        video = _video_check(root, slug, entries, cloud_only)
        items.append({"slug": slug, "tests": tests, "video": video, "ready": tests["ready"] and video["ready"]})
    return {"items": items}
