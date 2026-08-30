"""Top-N clip selection with duplicate avoidance.

Duplicate detection = timestamp overlap (≥ gap) + semantic-ish title
similarity (difflib ratio), so "generate more clips" never returns the same
moment twice.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from ..ai.highlights import WindowScore


def _overlaps(a0: float, a1: float, b0: float, b1: float, gap: float) -> bool:
    return not (a1 + gap <= b0 or b1 + gap <= a0)


def _similar(a: str, b: str) -> float:
    a, b = a.lower().strip(), b.lower().strip()
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def pick_top(
    windows: list[WindowScore],
    take: int,
    existing_clips: list,
    gap: float = 2.0,
    min_score: int = 5,
) -> list[WindowScore]:
    chosen: list[WindowScore] = []
    spans: list[tuple[float, float]] = [
        (c.start, c.end) for c in existing_clips
    ]
    titles: list[str] = [c.title for c in existing_clips]

    for w in sorted(windows, key=lambda x: -x.score):
        if w.score < min_score:
            continue
        if any(_overlaps(w.start, w.end, s, e, gap) for s, e in spans):
            continue
        if any(_similar(w.title, t) > 0.82 for t in titles):
            continue
        chosen.append(w)
        spans.append((w.start, w.end))
        titles.append(w.title)
        if len(chosen) >= take:
            break
    return chosen


def next_batch(
    windows: list[WindowScore],
    take: int,
    existing_clips: list,
    gap: float = 2.0,
) -> list[WindowScore]:
    """'Generate more': the best windows not already covered by clips."""
    return pick_top(windows, take, existing_clips, gap=gap)
