"""Format an editor draft without writing or executing the learner's code."""
from pathlib import Path
import subprocess

from .judge import canonical_language


def format_source(language, code):
    language = canonical_language(language)
    if not isinstance(code, str):
        raise ValueError("Expected solution code as text.")
    script = Path(__file__).with_name("format-source.mjs")
    try:
        result = subprocess.run(
            ["node", str(script), language], input=code, capture_output=True,
            encoding="utf-8", cwd=script.parent.parent, timeout=15,
        )
    except FileNotFoundError as error:
        raise RuntimeError("Formatting requires Node.js and npm ci in the repo root.") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("The formatter timed out. Your draft is unchanged.") from error
    if result.returncode:
        message = result.stderr.strip()[:1600] or "The formatter could not process this draft."
        if result.returncode == 1:
            raise ValueError(message)
        raise RuntimeError(message)
    return result.stdout
