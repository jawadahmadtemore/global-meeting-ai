"""RTL shaping for PDF export (Pashto/Dari/Arabic/Urdu).

reportlab does not shape Arabic-script text by itself. We reshape with
arabic-reshaper + python-bidi when installed; otherwise text passes through
unchanged (DOCX/TXT always preserve RTL fully).
"""
import os
import re

_RTL_RE = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoNastaliqUrdu-Regular.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
]


def contains_rtl(text: str) -> bool:
    return bool(text and _RTL_RE.search(text))


def reshape_rtl(text: str) -> str:
    """Shape RTL runs for reportlab. Non-RTL text is returned unchanged."""
    if not text or not contains_rtl(text):
        return text or ""
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
    except ImportError:
        return text
    try:
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def find_unicode_font(env_path: str = "") -> str | None:
    """Locate a Unicode TTF with Arabic-script coverage, if available.

    No font is bundled with the project (to keep the ZIP small); set
    PDF_FONT_PATH to a Noto Naskh/Nastaliq TTF for best Pashto/Dari PDF.
    DejaVu Sans (common on Linux/Render images) has partial coverage.
    """
    candidates = [env_path] if env_path else []
    candidates += FONT_CANDIDATES
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None
