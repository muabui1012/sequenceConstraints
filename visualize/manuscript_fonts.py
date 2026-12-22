"""Register installed Times New Roman faces when present, with serif fallback."""

import hashlib
import os
from pathlib import Path
import warnings

from matplotlib import font_manager

FONT_FAMILY = "Times New Roman"
FONT_DIR = (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
            if os.name == "nt" else Path("/mnt/c/Windows/Fonts"))
FONT_FILES = ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf")


def register_fonts():
    if all((FONT_DIR / filename).is_file() for filename in FONT_FILES):
        faces = []
        for filename in FONT_FILES:
            path = FONT_DIR / filename
            font_manager.fontManager.addfont(str(path))
            faces.append({"file": filename, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        for weight, filename in (("normal", "times.ttf"), ("bold", "timesbd.ttf")):
            resolved = font_manager.findfont(
                font_manager.FontProperties(family=[FONT_FAMILY], weight=weight),
                fallback_to_default=False,
            )
            if Path(resolved).resolve() != (FONT_DIR / filename).resolve():
                raise ValueError(f"Unexpected Times font resolution: {resolved}")
        return {
            "family": FONT_FAMILY,
            "faces": faces,
            "manuscript_family": "Times (ptm)",
            "match_scope": "Times New Roman typeface",
        }
    warnings.warn("Times New Roman font files not found; falling back to DejaVu Serif.", stacklevel=2)
    return {
        "family": "DejaVu Serif",
        "faces": [],
        "manuscript_family": "Times (ptm)",
        "match_scope": "Fallback serif font when Times New Roman TTF files are unavailable",
    }
