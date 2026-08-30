"""End-to-end pipeline test: upload → analyze → clips → captions → export."""
from __future__ import annotations

import json

import pytest
from conftest import upload_sample, wait_for_job


@pytest.fixture(scope="module")
def analyzed(api):
    """Upload the sample video and wait until analysis is READY."""
    project, job = upload_sample(api)
    result = wait_for_job(api, job["id"], timeout=420)
    assert result["status"] == "ready", f"analysis failed: {result}"
    return project["id"]


def test_analysis_completed(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    assert p["duration"] is not None and 50 <= p["duration"] <= 70
    assert p["width"] == 640 and p["height"] == 360
    assert p["job"]["status"] == "ready"
    assert p["job"]["progress"] == 100
    # stage view: all done
    assert all(s["done"] for s in p["job"]["stages"])


def test_transcript_generated(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    assert p["transcript_available"], p["warnings"]
    assert not any("No speech" in w for w in p["warnings"])


def test_top_clips_generated(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    clips = p["clips"]
    assert len(clips) >= 1
    assert len(clips) <= 10
    # non-overlapping
    spans = sorted((c["start"], c["end"]) for c in clips)
    for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
        assert a1 <= b0 + 0.01, f"clips overlap: {spans}"
    for c in clips:
        assert 0 <= c["score"] <= 100
        assert 0 <= c["virality"] <= 100
        assert c["title"].strip()
        assert c["reason"].strip()
        assert c["end"] > c["start"] >= 0
        assert c["preview_url"], "clip should have a preview file"
        assert c["thumbnail_url"], "clip should have a thumbnail"
    # sorted by index
    assert [c["index"] for c in clips] == sorted(c["index"] for c in clips)


def test_media_files_served(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    c = p["clips"][0]
    r = api.get(c["preview_url"])
    assert r.status_code == 200
    assert r.headers["content-type"] == "video/mp4"
    r2 = api.get(c["thumbnail_url"])
    assert r2.status_code == 200
    assert r2.headers["content-type"] == "image/jpeg"


def test_preview_is_playable_mp4(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    c = p["clips"][0]
    r = api.get(c["preview_url"])
    data = r.content
    assert len(data) > 50_000
    # MP4 signature: 'ftyp' box within the first 12 bytes
    assert b"ftyp" in data[:16]


def test_caption_modes(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    clip = p["clips"][0]
    for mode in ("en", "hinglish", "hi"):
        r = api.post(f"/api/clips/{clip['id']}/captions", json={"mode": mode})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["mode"] == mode
        assert isinstance(data["segments"], list)
        assert data["segments"], "expected at least one caption segment"
        for seg in data["segments"]:
            assert seg["end"] > seg["start"] >= 0
            assert seg["text"].strip()
            assert 0 <= seg["start"] <= clip["duration"]
    # hinglish should differ from english
    en = api.post(f"/api/clips/{clip['id']}/captions", json={"mode": "en"}).json()
    hi = api.post(f"/api/clips/{clip['id']}/captions", json={"mode": "hi"}).json()
    en_text = " ".join(s["text"] for s in en["segments"])
    hi_text = " ".join(s["text"] for s in hi["segments"])
    assert en_text != hi_text


def test_caption_downloads_srt_vtt_json(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    clip = p["clips"][0]
    r = api.get(f"/api/clips/{clip['id']}/captions.srt?mode=hinglish")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert "-->" in r.text
    r = api.get(f"/api/clips/{clip['id']}/captions.vtt?mode=en")
    assert r.status_code == 200
    assert r.text.startswith("WEBVTT")
    r = api.get(f"/api/clips/{clip['id']}/captions.json?mode=hi")
    assert r.status_code == 200
    data = json.loads(r.text)
    assert data["mode"] == "hi"
    assert data["segments"]


def test_generate_more_clips_dedupes(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    before = [(c["start"], c["end"], c["title"]) for c in p["clips"]]
    r = api.post("/api/clips/generate", json={"project_id": analyzed})
    assert r.status_code == 200, r.text
    job = r.json()["job"]
    result = wait_for_job(api, job["id"], timeout=300)
    p2 = api.get(f"/api/projects/{analyzed}").json()
    assert len(p2["clips"]) >= len(before)
    spans = sorted((c["start"], c["end"]) for c in p2["clips"])
    for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
        assert a1 <= b0 + 0.01, f"overlap after generate-more: {spans}"
    if result["status"] == "ready":
        new = set((c["start"], c["end"]) for c in p2["clips"]) - set(before)
        assert new, "job ready but no new clips appeared"
    else:
        # 60s video with 15s clips: top moments are already covered, so a
        # friendly "no new moments" failure is the expected other outcome.
        assert result["status"] == "failed"
        assert result["error"] and "went wrong" not in result["error"].lower()
        assert "overlap" in result["error"].lower() or "new moments" in result["error"].lower()


def test_export_720p_16x9(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    clip = p["clips"][0]
    opts = {"aspect": "16:9", "layout": "original", "quality": "720",
            "captions": {"enabled": False}}
    r = api.post(f"/api/clips/{clip['id']}/export", json={"options": opts})
    assert r.status_code == 200, r.text
    job = r.json()["job"]
    result = wait_for_job(api, job["id"], timeout=420)
    assert result["status"] == "ready", result
    r2 = api.get(f"/api/clips/{clip['id']}/download?job_id={job['id']}")
    assert r2.status_code == 200
    data = r2.content
    assert len(data) > 30_000
    assert b"ftyp" in data[:16]
    assert "mp4" in r2.headers.get("content-disposition", "").lower()


def test_export_916_with_captions(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    clip = p["clips"][0]
    opts = {
        "aspect": "9:16", "layout": "original", "quality": "720",
        "captions": {"enabled": True, "mode": "hinglish", "style": {}},
    }
    r = api.post(f"/api/clips/{clip['id']}/export", json={"options": opts})
    assert r.status_code == 200, r.text
    job = r.json()["job"]
    result = wait_for_job(api, job["id"], timeout=420)
    assert result["status"] == "ready", result
    r2 = api.get(f"/api/clips/{clip['id']}/download?job_id={job['id']}")
    assert r2.status_code == 200
    assert len(r2.content) > 30_000


def test_export_reuses_identical_job(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    clip = p["clips"][0]
    opts = {"aspect": "1:1", "layout": "original", "quality": "720",
            "captions": {"enabled": False}}
    r1 = api.post(f"/api/clips/{clip['id']}/export", json={"options": opts})
    job1 = r1.json()["job"]
    wait_for_job(api, job1["id"], timeout=420)
    r2 = api.post(f"/api/clips/{clip['id']}/export", json={"options": opts})
    job2 = r2.json()["job"]
    assert job1["id"] == job2["id"], "identical export should reuse the job"


def test_project_json_export(api, analyzed):
    r = api.get(f"/api/projects/{analyzed}/export.json")
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == analyzed
    assert data["clips"]
    assert data["facecam"] is not None


def test_facecam_reported(api, analyzed):
    p = api.get(f"/api/projects/{analyzed}").json()
    fc = p["facecam"]
    assert isinstance(fc, dict)
    assert "detected" in fc and "confidence" in fc and "method" in fc
    # synthetic test video has no real face → should report not detected
    assert fc["detected"] is False
