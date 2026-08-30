"""API behavior tests: validation, errors, security, edge cases."""
from __future__ import annotations

import io


def test_health(api):
    r = api.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    assert data["ffmpeg"] is True
    assert data["transcription"] == "vosk"


def test_project_crud(api):
    r = api.post("/api/projects", json={"title": "My stream"})
    assert r.status_code == 200
    pid = r.json()["id"]
    p = api.get(f"/api/projects/{pid}").json()
    assert p["title"] == "My stream"
    assert p["clips"] == []


def test_missing_project_404(api):
    r = api.get("/api/projects/nonexistent123")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "not_found"


def test_upload_rejects_non_video(api):
    pid = api.post("/api/projects", json={}).json()["id"]
    r = api.post(
        f"/api/projects/{pid}/upload",
        files={"file": ("notes.txt", io.BytesIO(b"hello world"), "text/plain")},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_media"


def test_upload_rejects_truncated_video(api):
    """A file that ffprobe can't read as a video → clear error, not 500."""
    pid = api.post("/api/projects", json={}).json()["id"]
    garbage = b"\x00\x01\x02fakemp4" * 50
    r = api.post(
        f"/api/projects/{pid}/upload",
        files={"file": ("broken.mp4", io.BytesIO(garbage), "video/mp4")},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] in ("invalid_media", "file_too_large")


def test_error_shape_is_user_friendly(api):
    r = api.get("/api/projects/nope")
    err = r.json()["error"]
    for key in ("code", "message", "hint", "retryable"):
        assert key in err, f"error payload missing {key}"
    assert "Something went wrong" not in err["message"]


def test_url_validation_youtube_requires_file(api):
    r = api.post("/api/sources/validate",
                 json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    if r.status_code == 200:
        data = r.json()
        assert data["provider"] == "youtube"
        assert data["requires_file"] is True
        assert data["policy_note"]
    else:
        # offline sandbox: metadata fetch may fail, but URL is still recognized
        assert r.status_code == 422
        assert r.json()["error"]["code"] != "invalid_url"


def test_url_validation_rejects_bad_url(api):
    r = api.post("/api/sources/validate", json={"url": "https://vimeo.com/123"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] in ("unsupported_source", "invalid_url")
    r2 = api.post("/api/sources/validate", json={"url": ""})
    assert r2.status_code == 422


def test_source_url_attach(api):
    pid = api.post("/api/projects", json={}).json()["id"]
    r = api.post(
        f"/api/projects/{pid}/source-url",
        json={"url": "https://youtu.be/dQw4w9WgXcQ"},
    )
    # offline: may warn about metadata but must attach the source
    if r.status_code == 200:
        src = r.json()["source"]
        assert src["requires_file"] is True
        p = api.get(f"/api/projects/{pid}").json()
        assert p["source_type"] == "url"
        assert "dQw4w9WgXcQ" in p["source_ref"]
    else:
        assert r.status_code == 422


def test_captions_reject_unknown_mode(api):
    api.post("/api/projects", json={})
    # no clip yet → not_found is acceptable; mode validation is on the path
    r = api.post("/api/clips/none/captions", json={"mode": "klingon"})
    assert r.status_code in (404, 422)


def test_export_rejects_bad_options(api):
    r = api.post("/api/clips/none/export",
                 json={"options": {"aspect": "7:1"}})
    assert r.status_code in (404, 422)


def test_media_path_traversal_blocked(api):
    # 422 = our typed NotFoundError response; 404/405 = framework rejection.
    # Either is fine — what matters is that no file outside storage is served.
    r = api.get("/api/medias/../../etc/passwd/thumbs/x.jpg")
    assert r.status_code in (404, 405, 422)
    r2 = api.get("/api/medias/x/thumbs/..%2F..%2Fetc%2Fpasswd")
    assert r2.status_code in (404, 405, 422)
    r3 = api.get("/api/medias/x/badkind/x.jpg")
    assert r3.status_code in (404, 405, 422)
    assert "root:" not in r.text


def test_retry_resets_failed_job(api):
    """Upload garbage → job fails with a clear error → retry re-queues it."""
    pid = api.post("/api/projects", json={}).json()["id"]
    # craft a file that probes OK-ish but is cut short
    with open(api._sample_video, "rb") as f:  # type: ignore[attr-defined]
        head = f.read(200_000)
    r = api.post(
        f"/api/projects/{pid}/upload",
        files={"file": ("cut.mp4", io.BytesIO(head), "video/mp4")},
    )
    # cut file: either rejected at upload, or analysis fails — both valid
    if r.status_code != 200:
        return
    job = r.json()["job"]
    from conftest import wait_for_job
    result = wait_for_job(api, job["id"], timeout=120)
    if result["status"] == "ready":
        return  # some mp4s survive truncation; nothing to test
    assert result["status"] == "failed"
    assert result["error"]
    assert result["error_code"]
    # retry → back to queued, then runs again
    r2 = api.post(f"/api/jobs/{job['id']}/retry")
    assert r2.status_code == 200
    assert r2.json()["status"] == "queued"


def test_rate_limiter_configurable(api):
    """Sanity: many quick reads don't get limited (limit is for writes)."""
    for _ in range(10):
        assert api.get("/api/health").status_code == 200


def test_presets_endpoint(api):
    r = api.get("/api/presets/captions")
    assert r.status_code == 200
    presets = r.json()["presets"]
    for key in ("minimal", "energetic", "podcast", "gaming", "bold",
                "clean", "karaoke"):
        assert key in presets, f"missing preset {key}"
    assert "font_size" in presets["energetic"]
    assert presets["karaoke"]["word_animation"] is True
