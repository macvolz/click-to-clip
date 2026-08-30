"""Unit tests — pure logic, no video needed."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


# --- caption formatting -----------------------------------------------------


def test_srt_format():
    from app.features.captions import to_srt

    segs = [{"start": 0.0, "end": 1.5, "text": "Hello world", "words": []}]
    out = to_srt(segs)
    assert "1\n00:00:00,000 --> 00:00:01,500\nHello world" in out


def test_vtt_format():
    from app.features.captions import to_vtt

    segs = [{"start": 2.0, "end": 3.25, "text": "Line", "words": []}]
    out = to_vtt(segs)
    assert out.startswith("WEBVTT")
    assert "00:00:02.000 --> 00:00:03.250" in out


def test_ass_renders_style_and_karaoke():
    from app.features.captions import PRESETS, to_ass

    segs = [{
        "start": 0.5, "end": 2.5, "text": "What an insane moment",
        "words": [
            {"w": "What", "start": 0.5, "end": 0.8},
            {"w": "an", "start": 0.8, "end": 1.0},
            {"w": "insane", "start": 1.0, "end": 1.6},
            {"w": "moment", "start": 1.6, "end": 2.5},
        ],
    }]
    ass = to_ass(segs, PRESETS["karaoke"], 1080, 1920)
    assert "PlayResX: 1080" in ass
    assert "PlayResY: 1920" in ass
    assert "\\k" in ass  # karaoke word highlights
    assert "Noto Sans" not in ass  # latin text → Inter
    assert "\\N" in ass or "Dialogue" in ass

    hi = to_ass(segs, PRESETS["minimal"], 1920, 1080)
    assert "PlayResY: 1080" in hi


def test_ass_devanagari_uses_noto_font():
    from app.features.captions import PRESETS, to_ass

    segs = [{"start": 0.0, "end": 1.0, "text": "ये बहुत अच्छा है", "words": []}]
    ass = to_ass(segs, PRESETS["minimal"], 1080, 1920)
    assert "Noto Sans Devanagari" in ass


def test_group_captions_respects_limits():
    from app.features.captions import group_captions

    words = [
        {"w": f"word{i}", "start": i * 0.3, "end": i * 0.3 + 0.28}
        for i in range(40)
    ]
    segs = [{"start": 0.0, "end": 12.0, "text": " ".join(w["w"] for w in words),
             "words": words}]
    grouped = group_captions(segs)
    assert len(grouped) > 1
    for g in grouped:
        assert len(g["text"]) <= 60  # soft cap
        assert g["end"] - g["start"] <= 6.0


# --- hinglish / hindi conversion --------------------------------------------


def test_hinglish_basic():
    from app.ai.translation import _translate

    out = _translate("Guys this is very crazy!", "hinglish")
    assert "bahut" in out
    assert "crazy" in out
    assert out != "Guys this is very crazy!"


def test_hindi_devanagari():
    from app.ai.translation import _translate

    out = _translate("This is very good", "hi")
    assert "बहुत" in out
    assert "अच्छा" in out


def test_translation_keeps_punctuation():
    from app.ai.translation import _translate

    out = _translate("What happened??!", "hinglish")
    assert "!!" in out or "??" in out


# --- scoring & selection -----------------------------------------------------


def _fake_energy(duration_s: float, spike_at: float | None = None) -> list[float]:
    e = [0.2] * int(duration_s * 2)
    if spike_at is not None:
        i = int(spike_at * 2)
        for k in range(max(0, i - 4), min(len(e), i + 4)):
            e[k] = 0.9
    return e


def test_score_windows_finds_spike():
    from app.ai.highlights import score_windows

    dur = 120.0
    energy = _fake_energy(dur, spike_at=30)
    segments = [{"start": 28.0, "end": 32.0,
                 "text": "Oh my god that was amazing!", "words": []}]
    windows = score_windows(dur, energy, [10.0, 60.0], segments, clip_len=20)
    assert windows
    top = max(windows, key=lambda w: w.score)
    assert 10 <= top.start <= 50  # near the spike
    assert all(0 <= w.score <= 100 for w in windows)
    assert all(w.reason for w in windows)


def test_pick_top_no_overlap():
    from app.ai.highlights import WindowScore
    from app.features.selection import pick_top

    windows = [
        WindowScore(start=0, end=15, score=90, virality=80, reason="a", title="A"),
        WindowScore(start=14, end=29, score=85, virality=70, reason="b", title="B"),
        WindowScore(start=30, end=45, score=80, virality=65, reason="c", title="C"),
        WindowScore(start=44, end=59, score=75, virality=60, reason="d", title="D"),
    ]
    chosen = pick_top(windows, 10, existing_clips=[])
    assert len(chosen) == 2  # 0-15 and 30-45 (others overlap)
    spans = [(w.start, w.end) for w in chosen]
    assert not (spans[0][1] > spans[1][0])


def test_pick_top_excludes_existing():
    from app.ai.highlights import WindowScore
    from app.features.selection import pick_top

    class FakeClip:
        def __init__(self, s, e, title):
            self.start, self.end, self.title = s, e, title

    existing = [FakeClip(0, 15, "A")]
    windows = [
        WindowScore(start=0, end=15, score=95, virality=90, reason="a", title="A"),
        WindowScore(start=20, end=35, score=70, virality=60, reason="b", title="Z"),
    ]
    chosen = pick_top(windows, 5, existing_clips=existing)
    assert len(chosen) == 1
    assert chosen[0].start == 20


def test_pick_top_rejects_similar_titles():
    from app.ai.highlights import WindowScore
    from app.features.selection import pick_top

    class FakeClip:
        def __init__(self, s, e, title):
            self.start, self.end, self.title = s, e, title

    existing = [FakeClip(0, 15, "The craziest moment of the stream")]
    windows = [
        WindowScore(start=100, end=115, score=90, virality=80, reason="x",
                    title="The craziest moment of the stream!!"),
        WindowScore(start=200, end=215, score=80, virality=70, reason="y",
                    title="Completely different highlight"),
    ]
    chosen = pick_top(windows, 5, existing_clips=existing)
    assert [w.start for w in chosen] == [200]


# --- source providers --------------------------------------------------------


def test_youtube_url_parsing():
    from app.services.sources.youtube import parse_video_id

    assert parse_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert parse_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert parse_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert parse_video_id("https://www.youtube.com/live/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert parse_video_id("https://vimeo.com/123456") is None
    assert parse_video_id("not a url") is None
    assert parse_video_id("https://www.youtube.com/watch?v=short123") is None


def test_find_provider_registry():
    from app.services.sources import find_provider

    assert find_provider("https://youtu.be/dQw4w9WgXcQ").name == "youtube"
    assert find_provider("https://example.com/whatever") is None


# --- export command building -------------------------------------------------


def test_export_cmd_16x9_original():
    from app.features.export import build_export_cmd

    cmd = build_export_cmd(
        "in.mp4", 0, 30, "out.mp4", src_w=1920, src_h=1080, has_audio=True,
        opts={"aspect": "16:9", "layout": "original", "quality": "1080"},
    )
    assert "-filter_complex" in cmd
    assert "libx264" in cmd
    assert "1920:1080" in " ".join(cmd)


def test_export_cmd_916_smart_with_tracking():
    from app.features.export import build_export_cmd

    cmd = build_export_cmd(
        "in.mp4", 0, 30, "out.mp4", src_w=1920, src_h=1080, has_audio=True,
        opts={
            "aspect": "9:16", "layout": "smart", "quality": "720",
            "face_track": [{"t": 0.0, "cx": 0.3}, {"t": 0.5, "cx": 0.7},
                            {"t": 1.0, "cx": 0.5}],
        },
    )
    joined = " ".join(cmd)
    assert "720:1280" in joined
    assert "if(lte(t" in joined  # time-varying crop x


def test_export_cmd_facecam_layout_requires_box():
    from app.features.export import build_export_cmd
    from app.ffmpegx import FfmpegError

    try:
        build_export_cmd(
            "in.mp4", 0, 30, "out.mp4", src_w=1920, src_h=1080, has_audio=True,
            opts={"aspect": "9:16", "layout": "facecam_top", "quality": "1080"},
        )
        assert False, "expected FfmpegError"
    except FfmpegError:
        pass


def test_export_cmd_facecam_top_layout():
    from app.features.export import build_export_cmd

    cmd = build_export_cmd(
        "in.mp4", 0, 30, "out.mp4", src_w=1920, src_h=1080, has_audio=True,
        opts={
            "aspect": "9:16", "layout": "facecam_top", "quality": "1080",
            "facecam_box": {"x": 0.75, "y": 0.05, "w": 0.22, "h": 0.3},
        },
    )
    joined = " ".join(cmd)
    assert "boxblur" in joined
    assert "overlay" in joined
    assert "[outv]" in joined


def test_export_cmd_crop_zoom():
    from app.features.export import build_export_cmd

    cmd = build_export_cmd(
        "in.mp4", 0, 30, "out.mp4", src_w=1920, src_h=1080, has_audio=False,
        opts={
            "aspect": "1:1", "layout": "original", "quality": "720",
            "crop": {"x": 0.25, "y": 0.0, "w": 0.5, "h": 1.0},
            "zoom": 1.2,
        },
    )
    joined = " ".join(cmd)
    assert "crop=" in joined
    assert "-an" in cmd

# --- configuration defaults -------------------------------------------------


def test_upload_limit_defaults_to_2gb():
    """Uploads must be allowed up to 2 GB out of the box (no env file)."""
    from app.config import Settings

    s = Settings(_env_file=None)
    assert s.max_upload_mb >= 2048, "upload cap must be at least 2 GiB"
    assert s.max_upload_mb * 1024 * 1024 >= 2 * 1000 * 1000 * 1000  # >= 2 GB (SI)
