"""Video export — builds FFmpeg commands for the clip editor.

Capabilities:
- aspect ratios: 16:9, 9:16, 1:1, 4:5
- layouts: original (fill / center crop), smart (face-tracking crop),
  facecam_top, gameplay_top, split (side-by-side)
- manual crop / zoom / pan
- burned-in ASS captions with the user's style (captions stay editable until
  export; they are rendered into the file only here)
- quality: 720p / 1080p / original

Everything is a single ``-filter_complex`` graph so simple and layered
layouts share one code path.
"""
from __future__ import annotations

import re

from ..config import get_settings
from ..ffmpegx import FfmpegError, ffmpeg_bin, run_ff

_CANVAS: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}


def _even(n: float) -> int:
    return max(2, int(n) // 2 * 2)


def _esc(s: str) -> str:
    """Escape a value for embedding in a filtergraph option."""
    return s.replace("\\", "\\\\").replace(":", "\\:").replace(",", "\\,")


def _target_size(aspect: str, quality: str, src_w: int, src_h: int) -> tuple[int, int]:
    w, h = _CANVAS.get(aspect, (1920, 1080))
    if quality == "720":
        return {"16:9": (1280, 720), "9:16": (720, 1280),
                "1:1": (720, 720), "4:5": (720, 900)}.get(aspect, (1280, 720))
    if quality == "original" and src_w and src_h:
        if abs(src_w / src_h - w / h) < 0.05:
            return (_even(src_w), _even(src_h))
    return (w, h)


def _cover(cur_w: int, cur_h: int, tw: int, th: int) -> tuple[int, int]:
    """Scaled dims that cover the canvas (force_original_aspect_ratio=increase)."""
    sf = max(tw / cur_w, th / cur_h)
    return (_even(cur_w * sf), _even(cur_h * sf))


def _tracking_x_expr(face_track: list[dict], scaled_w: int, crop_w: int) -> str:
    """Time-varying crop-x (px, scaled coords) following the face track."""
    if not face_track:
        return "0"
    pts = sorted(face_track, key=lambda p: p["t"])[:20]

    def px(cx: float) -> int:
        return int(max(0, min(scaled_w - crop_w, cx * scaled_w - crop_w / 2)))

    x0 = px(pts[0]["cx"])
    expr = str(x0)
    prev = pts[0]
    for p in pts[1:]:
        x1 = px(p["cx"])
        t0, t1 = round(prev["t"], 2), round(p["t"], 2)
        if t1 <= t0:
            continue
        seg = f"({x1}+({x0}-{x1})*({t1}-t)/({t1}-{t0}))"
        expr = f"if(lte(t\\,{t0})\\,{expr}\\,if(lt(t\\,{t1})\\,{seg}\\,{expr}))"
        x0, prev = x1, p
    return f"max(0\\,min({scaled_w - crop_w}\\,{expr}))"


def build_export_cmd(
    video: str, start: float, end: float, out: str,
    src_w: int, src_h: int, has_audio: bool, opts: dict,
    ass_path: str | None = None, fonts_dir: str | None = None,
) -> list[str]:
    aspect = opts.get("aspect", "16:9")
    layout = opts.get("layout", "original")
    quality = opts.get("quality", "1080")
    tw, th = _target_size(aspect, quality, src_w, src_h)

    crop = opts.get("crop") or None
    zoom = float(opts.get("zoom") or 1.0)
    pan = opts.get("pan") or {}
    facecam_box = opts.get("facecam_box") or None
    split_ratio = float(opts.get("split_ratio", 0.4))
    face_track = opts.get("face_track") or []

    chains: list[str] = []
    cur_w, cur_h = src_w, src_h

    # ---- base: manual crop + zoom (coords relative to the edited frame) ----
    base = []
    if crop:
        cw = _even(crop["w"] * src_w)
        ch = _even(crop["h"] * src_h)
        cx = int(max(0, min(src_w - cw, crop["x"] * src_w)))
        cy = int(max(0, min(src_h - ch, crop["y"] * src_h)))
        base.append(f"crop={cw}:{ch}:{cx}:{cy}")
        cur_w, cur_h = cw, ch
    if zoom > 1.01:
        zw = _even(cur_w / zoom)
        zh = _even(cur_h / zoom)
        zx = int(max(0, min(cur_w - zw, float(pan.get("x", 0.5)) * cur_w - zw / 2)))
        zy = int(max(0, min(cur_h - zh, float(pan.get("y", 0.5)) * cur_h - zh / 2)))
        base.append(f"crop={zw}:{zh}:{zx}:{zy}")
        cur_w, cur_h = zw, zh

    # A filter output pad can only feed ONE consumer, so layered layouts
    # fan the (optionally cropped/zoomed) base out with `split`.
    n_consumers = 3 if layout in ("facecam_top", "gameplay_top", "split") else 1
    labels = [f"b{i}" for i in range(n_consumers)]
    if n_consumers == 1:
        chains.append(f"[0:v]{','.join(base) + ',' if base else ''}null[b0]")
    else:
        chains.append(f"[0:v]{','.join(base) + ',' if base else 'null,'}"
                      f"split={n_consumers}{''.join('[' + lb + ']' for lb in labels)}")

    if layout in ("original", "smart"):
        sw, sh = _cover(cur_w, cur_h, tw, th)
        x_expr = _tracking_x_expr(face_track, sw, tw) if layout == "smart" else "0"
        y_expr = _even(max(0, (sh - th) // 2))
        chains.append(
            f"[b0]scale={sw}:{sh}:force_original_aspect_ratio=increase,"
            f"crop={tw}:{th}:{x_expr}:{y_expr}[outv]"
        )

    elif layout in ("facecam_top", "gameplay_top", "split"):
        if not facecam_box:
            raise FfmpegError(
                "This layout needs a facecam region — confirm the detection or set one manually.",
                cmd=None,
            )
        fb = facecam_box
        fw = _even(max(8, fb["w"] * cur_w))
        fh = _even(max(8, fb["h"] * cur_h))
        fx = int(max(0, min(cur_w - fw, fb["x"] * cur_w)))
        fy = int(max(0, min(cur_h - fh, fb["y"] * cur_h)))

        band_h = _even(th * split_ratio)      # facecam band
        gp_h = th - band_h                     # gameplay band

        chains.append(
            f"[b0]scale={tw}:{th}:force_original_aspect_ratio=increase,"
            f"crop={tw}:{th},boxblur=20:1[bg]"
        )
        chains.append(
            f"[b1]crop={fw}:{fh}:{fx}:{fy},"
            f"scale={_even(max(8, fb['w'] / fb['h'] * (band_h - 40)))}:{band_h - 40}:"
            f"force_original_aspect_ratio=decrease,setsar=1[fc]"
        )

        if layout == "split":
            left_w = _even(tw * 0.5)
            right_w = tw - left_w
            chains.append(
                f"[b2]scale={right_w}:{th}:force_original_aspect_ratio=increase,"
                f"crop={right_w}:{th}[gp]"
            )
            # facecam fit inside left band
            fit_w = _even(min(left_w - 40, (fw / fh) * (th - 80)))
            fit_h = _even((fit_w / fw) * fh)
            ox, oy = _even((left_w - fit_w) // 2), _even((th - fit_h) // 2)
            chains[-2] = (
                f"[b1]crop={fw}:{fh}:{fx}:{fy},"
                f"scale={fit_w}:{fit_h}:flags=lanczos,setsar=1[fc]"
            )
            chains.append(f"[bg][fc]overlay={ox}:{oy}[l]")
            chains.append(f"[l][gp]overlay={left_w}:0[outv]")
        else:
            fc_top = layout == "facecam_top"
            gp_y, fc_y = (0, band_h) if fc_top else (band_h, 0)
            fit_w = _even(min(tw - 40, (fw / fh) * (band_h - 40)))
            fit_h = _even((fit_w / fw) * fh)
            ox = _even((tw - fit_w) // 2)
            oy = _even(fc_y + (band_h - fit_h) // 2)
            chains[-1] = (
                f"[b1]crop={fw}:{fh}:{fx}:{fy},"
                f"scale={fit_w}:{fit_h}:flags=lanczos,setsar=1[fc]"
            )
            chains.append(
                f"[b2]scale={tw}:{gp_h}:force_original_aspect_ratio=increase,"
                f"crop={tw}:{gp_h}[gp]"
            )
            chains.append(f"[bg][gp]overlay=0:{gp_y}[l]")
            chains.append(f"[l][fc]overlay={ox}:{oy}[outv]")

    if ass_path:
        fonts = f":fontsdir={_esc(fonts_dir)}" if fonts_dir else ""
        chains.append(f"[outv]ass={_esc(ass_path)}{fonts}[finalv]")
    else:
        chains.append("[outv]null[finalv]")

    cmd = [
        ffmpeg_bin(), "-hide_banner", "-nostdin",
        "-ss", f"{start:.3f}", "-i", video, "-t", f"{max(0.5, end - start):.3f}",
        "-filter_complex", ";".join(chains),
        "-map", "[finalv]",
    ]
    if has_audio:
        cmd += ["-map", "0:a?", "-c:a", "aac", "-b:a", "192k", "-ar", "44100"]
    else:
        cmd += ["-an"]
    crf = 18 if quality in ("1080", "original") else 22
    cmd += [
        "-c:v", "libx264", "-preset", get_settings().ffmpeg_preset,
        "-crf", str(crf), "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-y", out,
    ]
    return cmd


def render_export(video: str, start: float, end: float, out: str,
                  src_w: int, src_h: int, has_audio: bool, opts: dict,
                  ass_path: str | None = None) -> None:
    cmd = build_export_cmd(
        video, start, end, out, src_w, src_h, has_audio, opts,
        ass_path=ass_path,
        fonts_dir=str(get_settings().fonts_dir) if ass_path else None,
    )
    # cmd layout: [exe, -hide_banner, -nostdin, -ss, <t>, -i, ...]
    try:
        run_ff(cmd[3:], timeout=3600, binary=cmd[0])
    except FfmpegError as exc:
        raise FfmpegError(
            "Video export failed — check the server log for details.",
            stderr_tail=exc.stderr_tail, cmd=cmd,
        ) from exc


def sanitize_filename(name: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip()
    return name[:120] or "clip.mp4"
