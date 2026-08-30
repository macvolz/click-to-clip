"""Caption system.

Pipeline-internal captions are JSON timing data (segments + word timings).
SRT / VTT / JSON / ASS are rendered *on demand* from that data, so captions
stay fully editable until export. Modes (en / hi / hinglish) are applied
lazily via the translation provider and cached per (clip, mode).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from ..ai.translation import resolve_translation_provider
from ..config import get_settings

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

MAX_CHARS = 42      # per caption line-group
MAX_LINES = 2
MAX_DUR = 4.5       # seconds per caption group


# ---------------------------------------------------------------------------
# Build & mode
# ---------------------------------------------------------------------------


def build_clip_captions(transcript: dict | None, start: float, end: float,
                        clip_id: str | None = None) -> list[dict]:
    """Cut transcript segments into the clip window; clip-relative times."""
    if not transcript or not transcript.get("segments"):
        return []
    out: list[dict] = []
    for seg in transcript["segments"]:
        a = max(seg["start"], start)
        b = min(seg["end"], end)
        if b - a < 0.15:
            continue
        # keep only words inside the window (clamped to window bounds)
        words = [w for w in seg.get("words", []) if w["end"] > a and w["start"] < b]
        if not words:
            n = max(1, len(seg.get("text", "").split()))
            span = b - a
            text_words = seg.get("text", "").split()
            words = [{"w": w, "start": a + i * span / n, "end": a + (i + 1) * span / n}
                     for i, w in enumerate(text_words)]
        out.append({
            "start": round(a - start, 3),
            "end": round(b - start, 3),
            "text": seg.get("text", ""),
            "words": [
                {
                    "w": w["w"],
                    "start": round(max(w["start"], a) - start, 3),
                    "end": round(min(w["end"], b) - start, 3),
                }
                for w in words
            ],
        })
    return group_captions(out)


def group_captions(segments: list[dict]) -> list[dict]:
    """Group word-timed segments into readable caption chunks."""
    out: list[dict] = []
    for seg in segments:
        words = seg["words"]
        cur: list[dict] = []
        cur_text = ""

        def flush():
            nonlocal cur, cur_text
            if cur:
                out.append({
                    "start": round(cur[0]["start"], 3),
                    "end": round(cur[-1]["end"], 3),
                    "text": cur_text.strip(),
                    "words": list(cur),
                })
            cur, cur_text = [], ""

        for w in words:
            piece = (" " + w["w"]) if cur_text else w["w"]
            if (cur_text + piece).strip() and (
                len(cur_text + piece) > MAX_CHARS
                or (len(cur_text.split()) > 0 and len((cur_text + piece).splitlines()[0]) > MAX_CHARS and " " in cur_text and len(cur_text) > MAX_CHARS // 2)
                or w["start"] - cur[0]["start"] > MAX_DUR if cur else False
            ):
                flush()
            cur_text += piece
            cur.append(w)
        flush()
    return [c for c in out if c["text"]]


def convert_mode(segments: list[dict], mode: str) -> tuple[list[dict], str, str]:
    """Apply a caption mode. Returns (segments, provider_name, note)."""
    if mode == "en":
        return segments, "source", ""
    settings = get_settings()
    provider = resolve_translation_provider(settings)
    note = ""
    if provider.name == "rule-based":
        note = ("Basic offline conversion (rule-based). For natural creator-style "
                "Hinglish/Hindi, configure an LLM provider (C2C_LLM_API_BASE + key).")
    out = []
    for seg in segments:
        text = provider.translate(seg["text"], mode)
        words = seg["words"]
        if text != seg["text"] and words:
            # keep original timings; attach converted text to the word list so
            # karaoke highlighting still lines up by index
            tokens = text.split()
            if len(tokens) == len(words):
                words = [{**w, "w": t} for w, t in zip(words, tokens)]
        out.append({**seg, "text": text, "words": words})
    return out, provider.name, note


# ---------------------------------------------------------------------------
# Renderers
# ---------------------------------------------------------------------------


def _ts_srt(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _ts_vtt(t: float) -> str:
    return _ts_srt(t).replace(",", ".")


def to_srt(segments: list[dict]) -> str:
    lines = []
    for i, seg in enumerate(segments, 1):
        lines += [str(i), f"{_ts_srt(seg['start'])} --> {_ts_srt(seg['end'])}", seg["text"], ""]
    return "\n".join(lines)


def to_vtt(segments: list[dict]) -> str:
    lines = ["WEBVTT", ""]
    for seg in segments:
        lines += [f"{_ts_vtt(seg['start'])} --> {_ts_vtt(seg['end'])}", seg["text"], ""]
    return "\n".join(lines)


def to_json(segments: list[dict], mode: str, provider: str, note: str = "") -> str:
    return json.dumps({"mode": mode, "provider": provider, "note": note,
                       "segments": segments}, ensure_ascii=False, indent=1)


def _ass_color(hex_color: str) -> str:
    """#RRGGBB → ASS &HAABBGGRR&"""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        h = "ffffff"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b.upper()}{g.upper()}{r.upper()}&"


def _wrap(text: str, chars: int = MAX_CHARS) -> str:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > chars:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w) if cur else w
    if cur:
        lines.append(cur)
    return lines[:MAX_LINES]


def to_ass(segments: list[dict], style: dict, canvas_w: int, canvas_h: int) -> str:
    """Render ASS with the user's style. Karaoke (\\k) when word_animation on."""
    font = style.get("font_family") or "Inter"
    if DEVANAGARI_RE.search(" ".join(s["text"] for s in segments)):
        font = "Noto Sans Devanagari"
    size = canvas_h * float(style.get("font_size", 4.5)) / 100.0
    bold = int(style.get("font_weight", 700)) >= 600
    color = _ass_color(style.get("color", "#FFFFFF"))
    outline_c = _ass_color(style.get("outline_color", "#000000"))
    shadow_c = _ass_color(style.get("shadow_color", "#000000"))
    highlight = _ass_color(style.get("highlight_color", "#FFD500"))
    outline_w = max(0.0, float(style.get("outline", 2.5)) * canvas_h / 1080.0)
    shadow = max(0.0, float(style.get("shadow", 2.0)) * canvas_h / 1080.0)
    border_style = 4 if style.get("box") else 1
    if style.get("box"):
        shadow = 0.0

    # position: 0 = bottom, 100 = top; keep inside margins
    pos = max(0, min(100, float(style.get("position", 12))))
    if pos < 50:
        margin_v = int(pos / 100.0 * canvas_h * 0.5)
        align = 2  # bottom center
    else:
        margin_v = int((100 - pos) / 100.0 * canvas_h * 0.5)
        align = 8  # top center

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {canvas_w}",
        f"PlayResY: {canvas_h}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: C2C,{font},{int(size)},{color},{highlight},{outline_c},"
        f"{shadow_c if not style.get('box') else '&H80000000&'},{-1 if bold else 0},0,0,0,"
        f"100,100,0,0,{border_style},{outline_w:.2f},{shadow:.2f},{align},30,30,"
        f"{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    def ts(t: float) -> str:
        h = int(t // 3600)
        m = int(t % 3600) // 60
        s = t % 60
        return f"{h:d}:{m:02d}:{s:05.2f}"

    karaoke = bool(style.get("word_animation"))
    for seg in segments:
        text = seg["text"]
        if karaoke and seg.get("words"):
            parts = []
            for w in seg["words"]:
                cs = max(1, int((w["end"] - w["start"]) * 100))
                parts.append(f"{{\\k{cs}}}{w['w']}")
            text = " ".join(parts)
        lines_text = "\\N".join(_wrap(text))  # \N = ASS line break
        lines.append(f"Dialogue: 0,{ts(seg['start'])},{ts(seg['end'])},C2C,,0,0,0,,{lines_text}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Presets (frontend + API share these)
# ---------------------------------------------------------------------------

PRESETS: dict[str, dict] = {
    "minimal": {
        "font_family": "Inter", "font_size": 3.8, "font_weight": 500,
        "color": "#FFFFFF", "outline_color": "#000000", "shadow_color": "#000000",
        "highlight_color": "#FFD500", "outline": 1.5, "shadow": 1,
        "box": False, "word_animation": False, "position": 10,
    },
    "energetic": {
        "font_family": "Inter", "font_size": 5.2, "font_weight": 900,
        "color": "#FFFFFF", "outline_color": "#0B0B0F", "shadow_color": "#000000",
        "highlight_color": "#FFD500", "outline": 3.5, "shadow": 3,
        "box": False, "word_animation": True, "position": 14,
    },
    "podcast": {
        "font_family": "Inter", "font_size": 4.2, "font_weight": 600,
        "color": "#F5F5F7", "outline_color": "#1A1A1E", "shadow_color": "#000000",
        "highlight_color": "#8B5CF6", "outline": 2, "shadow": 2,
        "box": False, "word_animation": False, "position": 8,
    },
    "gaming": {
        "font_family": "Inter", "font_size": 5.0, "font_weight": 800,
        "color": "#FFFFFF", "outline_color": "#101014", "shadow_color": "#000000",
        "highlight_color": "#38BDF8", "outline": 3, "shadow": 4,
        "box": False, "word_animation": True, "position": 16,
    },
    "bold": {
        "font_family": "Inter", "font_size": 5.6, "font_weight": 900,
        "color": "#FFFFFF", "outline_color": "#000000", "shadow_color": "#000000",
        "highlight_color": "#FF3B30", "outline": 4, "shadow": 3,
        "box": False, "word_animation": True, "position": 12,
    },
    "clean": {
        "font_family": "Inter", "font_size": 4.0, "font_weight": 400,
        "color": "#FFFFFF", "outline_color": "#000000", "shadow_color": "#000000",
        "highlight_color": "#FFD500", "outline": 2, "shadow": 1.5,
        "box": False, "word_animation": False, "position": 10,
    },
    "karaoke": {
        "font_family": "Inter", "font_size": 4.8, "font_weight": 700,
        "color": "#E5E5EA", "outline_color": "#000000", "shadow_color": "#000000",
        "highlight_color": "#FFD500", "outline": 2.5, "shadow": 2,
        "box": False, "word_animation": True, "position": 12,
    },
}


@dataclass
class CaptionStyle:
    font_family: str = "Inter"
    font_size: float = 4.5
    font_weight: int = 700
    color: str = "#FFFFFF"
    outline_color: str = "#000000"
    shadow_color: str = "#000000"
    highlight_color: str = "#FFD500"
    outline: float = 2.5
    shadow: float = 2.0
    box: bool = False
    word_animation: bool = False
    position: float = 12

    @classmethod
    def from_any(cls, data: dict | None) -> dict:
        base = dict(PRESETS["energetic"])
        if data:
            base.update({k: v for k, v in data.items() if k in base})
        return base


def default_style() -> dict:
    return dict(PRESETS["energetic"])
