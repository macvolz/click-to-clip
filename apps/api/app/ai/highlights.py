"""Highlight detection — deterministic multi-signal scoring.

The default pipeline combines signals that are cheap, explainable and work
offline:

- audio energy (RMS envelope, spikes)
- scene-change density (visual activity)
- transcript salience (keyword lexicon, exclamations, speech rate)
- context completeness (clip boundaries at pauses / scene cuts)
- hook strength (what happens in the first ~4s of the window)

An optional LLM provider (``C2C_LLM_*`` + ``C2C_LLM_HIGHLIGHTS=true``)
refines the top candidate windows with a semantic score that is blended in.
No single model decides — the deterministic score is the backbone.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import httpx

from ..config import Settings

# Words that correlate with highlight-worthy creator moments.
_EXCITEMENT = {
    "wow", "crazy", "insane", "unbelievable", "haha", "hahaha", "lol", "no way",
    "what the", "oh my", "best", "amazing", "incredible", "epic", "clutch",
    "first time", "never seen", "wait", "oh", "holy", "shocked", "surprised",
    "impossible", "perfect", "beautiful", "legend", "insanity", "wild", "big",
}
_IMPORTANT = {
    "important", "note", "remember", "key", "final", "champion", "winner",
    "win", "lost", "lost it", "game over", "match point", "last chance",
    "secret", "truth", "mistake", "biggest", "biggest mistake",
}
_ACTION = {
    "kill", "clutch", "ace", "headshot", "combo", "streak", "rush", "defend",
    "push", "rotate", "spawn", "boss", "rage", "ban", "nerf", "patch",
    "ranked", "diamond", "champions", "gg", "gg wp",
}


def _lexicon_score(text: str) -> tuple[float, set[str]]:
    words = set(re.findall(r"[a-z']+", text.lower()))
    hits: set[str] = set()
    for group in (_EXCITEMENT, _IMPORTANT, _ACTION):
        hits |= words & group
    n = len(hits)
    excl = text.count("!")
    return min(1.0, (n / 4.0) + min(excl, 3) * 0.15), hits


def _window_text(transcript_segments: list[dict], start: float, end: float) -> str:
    parts = []
    for seg in transcript_segments:
        if seg["end"] > start and seg["start"] < end:
            parts.append(seg.get("text", ""))
    return " ".join(parts)


@dataclass
class WindowScore:
    start: float
    end: float
    score: int
    virality: int
    reason: str
    title: str = "Highlight"
    factors: dict = field(default_factory=dict)


def score_windows(
    duration: float,
    energy: list[float],          # RMS per 0.5s
    scenes: list[float],          # scene-change timestamps
    transcript_segments: list[dict],
    clip_len: float,
    step: float = 5.0,
    llm_scores: dict[float, float] | None = None,
) -> list[WindowScore]:
    """Slide a window across the video and score each position."""
    if duration <= clip_len:
        return []

    # normalize energy
    if energy:
        mu = sum(energy) / len(energy)
        var = sum((x - mu) ** 2 for x in energy) / len(energy)
        sigma = math.sqrt(var) or 1.0
    else:
        mu, sigma = 0.0, 1.0

    win = int(clip_len * 2)  # windows of 0.5s buckets
    out: list[WindowScore] = []
    for i in range(0, max(1, int(duration * 2) - win), int(step * 2)):
        start = i / 2.0
        end = min(start + clip_len, duration)
        e_slice = energy[i:i + win] if energy else []
        e_mean = sum(e_slice) / len(e_slice) if e_slice else 0.0
        e_z = (e_mean - mu) / sigma if e_slice else 0.0

        # spikes in the first 4s (hook)
        hook_slice = energy[i:i + 8] if energy else []
        hook_z = (sum(hook_slice) / len(hook_slice) - mu) / sigma if hook_slice else 0.0

        n_scenes = sum(1 for t in scenes if start <= t <= end)
        n_scenes_hook = sum(1 for t in scenes if start <= t <= start + 4)

        text = _window_text(transcript_segments, start, end)
        lex, hits = _lexicon_score(text)

        # context completeness: boundary near a pause or scene cut
        boundary = 0.0
        if transcript_segments:
            for seg in transcript_segments:
                for b in (seg["start"], seg["end"]):
                    if abs(b - start) < 2.0 or abs(b - end) < 2.0:
                        boundary = max(boundary, 1.0)
                        break
        if not boundary:
            for t in scenes:
                if abs(t - start) < 2.0 or abs(t - end) < 2.0:
                    boundary = max(boundary, 0.6)
                    break

        # speech rate inside window (words / voiced seconds)
        rate = 0.0
        voiced = 0.0
        n_words = 0
        for seg in transcript_segments:
            if seg["end"] > start and seg["start"] < end:
                a, b = max(seg["start"], start), min(seg["end"], end)
                voiced += max(0.0, b - a)
                n_words += len(seg.get("text", "").split())
        if voiced > 2:
            rate = min(1.0, (n_words / voiced) / 3.5)

        # weighted blend (deterministic core)
        f_energy = max(0.0, min(1.0, 0.5 + e_z * 0.25))
        f_hook = max(0.0, min(1.0, 0.5 + hook_z * 0.3))
        f_scene = min(1.0, n_scenes / 6.0)
        f_lex = lex
        f_ctx = boundary
        f_rate = rate

        raw = (
            0.28 * f_energy
            + 0.18 * f_hook
            + 0.14 * f_scene
            + 0.22 * f_lex
            + 0.10 * f_ctx
            + 0.08 * f_rate
        )

        # optional LLM refinement
        llm = None
        if llm_scores:
            llm = llm_scores.get(round(start, 1))
        if llm is not None:
            raw = 0.6 * raw + 0.4 * max(0.0, min(1.0, llm))

        score = int(round(raw * 100))
        score = max(1, min(100, score + (10 if n_scenes_hook >= 2 else 0)))
        virality = int(round(min(100, score * 0.75 + f_hook * 25)))

        # title
        if text.strip():
            line = _best_line(text)
            title = (line[:80].rstrip(".!? ") or f"Highlight at {fmt_t(start)}").strip()
            title = title[:1].upper() + title[1:]
        else:
            top = max(
                (("audio energy", f_energy), ("scene activity", f_scene),
                 ("opening hook", f_hook)),
                key=lambda kv: kv[1],
            )[0]
            title = f"Highlight at {fmt_t(start)} — {top}"

        # reason — assembled from the strongest factors
        bits = []
        if f_energy >= 0.6:
            bits.append("high audio energy")
        if f_hook >= 0.65:
            bits.append("strong opening hook")
        if n_scenes >= 3:
            bits.append(f"{n_scenes} scene changes")
        if f_lex >= 0.5 and text:
            snippet = _best_line(text)
            bits.append(f"impactful line: “{snippet}”")
        elif f_lex >= 0.3:
            bits.append("excited dialogue")
        if f_ctx >= 0.6:
            bits.append("clean standalone moment")
        reason = "Strong reaction combined with " + " and ".join(bits[:3]) + "." if bits else "Notable audio/visual activity at this point."
        if llm is not None:
            reason += " (LLM semantic review: " + f"{int(llm * 100)}/100" + ")"

        out.append(WindowScore(
            start=start, end=end, score=score, virality=virality,
            reason=reason, title=title,
            factors={
                "audio_energy": round(f_energy, 3),
                "hook": round(f_hook, 3),
                "scenes": n_scenes,
                "lexicon": round(f_lex, 3),
                "context": round(f_ctx, 3),
                "speech_rate": round(f_rate, 3),
                "llm": llm,
            },
        ))
    return out


def fmt_t(t: float) -> str:
    s = int(t)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _best_line(text: str) -> str:
    """Pick the most salient line from a window's transcript for titles/reasons."""
    best, best_score = "", -1
    for line in re.split(r"[.!?]+", text):
        line = line.strip()
        if len(line) < 8 or len(line) > 90:
            continue
        s, _ = _lexicon_score(line)
        s += 0.1 if line.count("!") else 0.0
        s -= abs(len(line) - 40) / 400.0  # prefer ~40-char lines
        if s > best_score:
            best, best_score = line, s
    return best[:80]


# ---------------------------------------------------------------------------
# Optional LLM semantic refinement
# ---------------------------------------------------------------------------


def llm_refine(settings: Settings, windows: list[WindowScore], transcript_segments: list[dict]) -> dict[float, float]:
    """Ask an LLM to semantically score the top windows. Returns {start: 0..1}."""
    if not (settings.llm_api_base and settings.llm_api_key):
        return {}
    top = windows[:30]
    items = []
    for w in top:
        text = _window_text(transcript_segments, w.start, w.end)[:200]
        items.append({"t": f"{int(w.start // 60)}:{int(w.start % 60):02d}", "text": text})
    try:
        resp = httpx.post(
            f"{settings.llm_api_base.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json={
                "model": settings.llm_model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": (
                        "You score how clip-worthy each 30s window of a video is, "
                        "0.0-1.0, for short-form social media. Return JSON: "
                        '{"scores": {"<t>": <float>, ...}} for every input key.'
                    )},
                    {"role": "user", "content": str(items)},
                ],
            },
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        import json as _json
        obj = _json.loads(content)
        raw_scores = obj.get("scores", {})
        mapping: dict[float, float] = {}
        for w in top:
            key = f"{int(w.start // 60)}:{int(w.start % 60):02d}"
            if key in raw_scores:
                mapping[round(w.start, 1)] = float(raw_scores[key])
        return mapping
    except Exception:
        return {}
