"""Vision provider — streaming-layout (facecam / gameplay) detection.

Offline OpenCV Haar-cascade based. It is intentionally conservative:

- samples ~24 frames across the video
- looks for a *small, stable, off-center* face across frames — the classic
  facecam picture-in-picture
- reports a confidence; the UI always lets the user confirm or override

If no faces are found (or opencv is missing), detection simply reports
``detected=False`` and the layout tooling falls back to manual regions.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import Settings


def _sample_frames(video: str, n: int = 24, width: int = 480) -> list:
    """Return decoded grayscale frames via ffmpeg (no cv2 video IO dependency)."""
    from ..ffmpegx import ffmpeg_bin

    frames = []
    import subprocess  # noqa: PLC0415
    import tempfile  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as tmp:
        pattern = Path(tmp) / "f_%04d.png"
        proc = subprocess.run(
            [ffmpeg_bin(), "-hide_banner", "-nostdin", "-i", video,
             "-vf", f"fps=1,scale={width}:-2",
             "-frames:v", str(n), str(pattern), "-y"],
            capture_output=True, text=True, timeout=600,
        )
        if proc.returncode != 0:
            return []
        frame_files = sorted(Path(tmp).glob("f_*.png"))
        # decode PNGs without PIL: use numpy + manual? — use cv2 if available
        try:
            import cv2  # noqa: PLC0415
            for f in frame_files:
                img = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE)
                if img is not None:
                    frames.append(img)
        except Exception:
            return []
    return frames


def detect_facecam(video: str, settings: Settings | None = None) -> dict:
    """Detect a facecam box. Returns:

    {"detected": bool, "confidence": 0..1, "box": {x,y,w,h} (normalized 0..1),
     "face_track": [{t, cx}], "method": str}
    """
    try:
        import cv2  # noqa: PLC0415
    except Exception:
        return {"detected": False, "confidence": 0.0, "box": None,
                "face_track": [], "method": "none",
                "note": "OpenCV not installed — manual layout adjustment only."}

    frames = _sample_frames(video)
    if len(frames) < 4:
        return {"detected": False, "confidence": 0.0, "box": None,
                "face_track": [], "method": "opencv-haar",
                "note": "Not enough frames sampled for layout analysis."}

    cascade_file = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    cascade = cv2.CascadeClassifier(cascade_file)

    per_frame: list[list[tuple]] = []
    face_track: list[dict] = []
    n = len(frames)
    for idx, frame in enumerate(frames):
        t = idx / n  # normalized time
        faces = cascade.detectMultiScale(
            frame, scaleFactor=1.1, minNeighbors=5,
            minSize=(24, 24), maxSize=(frame.shape[1] // 2, frame.shape[0] // 2),
        )
        boxes = []
        cx_all = []
        for (x, y, w, h) in faces:
            area = (w * h) / (frame.shape[0] * frame.shape[1])
            if area > 0.20:  # facecam faces are small
                continue
            boxes.append((x / frame.shape[1], y / frame.shape[0],
                          w / frame.shape[1], h / frame.shape[0]))
            cx_all.append((x + w / 2) / frame.shape[1])
        per_frame.append(boxes)
        if cx_all:
            face_track.append({"t": round(t, 4), "cx": round(sum(cx_all) / len(cx_all), 4)})

    # stability: how many frames share a similar small face box (IoU-ish)
    def iou(a, b) -> float:
        x1 = max(a[0], b[0])
        y1 = max(a[1], b[1])
        x2 = min(a[0] + a[2], b[0] + b[2])
        y2 = min(a[1] + a[3], b[1] + b[3])
        inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        uni = a[2] * a[3] + b[2] * b[3] - inter
        return inter / uni if uni > 0 else 0.0

    best_box, best_support = None, 0.0
    for boxes in per_frame:
        for box in boxes:
            support = sum(1 for other in per_frame
                          for ob in other if iou(box, ob) > 0.4) / n
            if support > best_support:
                best_support, best_box = support, box

    detected = False
    confidence = 0.0
    box = None
    if best_box is not None and best_support >= 0.35:
        x, y, w, h = best_box
        # off-center check: facecam is usually near an edge/corner
        cx, cy = x + w / 2, y + h / 2
        edge = min(cx, 1 - cx, cy, 1 - cy)
        smallness = 1.0 - min(1.0, (w * h) / 0.10)
        confidence = min(0.95, best_support * 0.7 + (0.3 if edge < 0.35 else 0.0) + smallness * 0.15)
        if best_support >= 0.45 and edge < 0.45:
            detected = True
            # pad the box slightly for a nicer crop
            pad = 0.25
            x = max(0.0, x - w * pad / 2)
            y = max(0.0, y - h * pad / 2)
            w = min(1.0 - x, w * (1 + pad))
            h = min(1.0 - y, h * (1 + pad))
            box = {"x": round(x, 4), "y": round(y, 4), "w": round(w, 4), "h": round(h, 4)}

    return {
        "detected": detected,
        "confidence": round(confidence, 3),
        "box": box,
        "face_track": face_track,
        "method": "opencv-haar" if frames else "none",
    }


def load_facecam(project) -> dict | None:
    """Read stored facecam JSON from a project row (already normalized)."""
    if not project.facecam:
        return None
    return json.loads(project.facecam) if isinstance(project.facecam, str) else project.facecam
