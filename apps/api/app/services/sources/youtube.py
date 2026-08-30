"""YouTube source provider.

We read *public* metadata only (oEmbed — the same API YouTube's embed widget
uses; no auth, no scraping, no download). We do not stream or download video
content from YouTube: Click to Clip only processes files the uploader is
authorized to process. The provider therefore always sets ``requires_file``
and the UI presents the authorized-file workflow.
"""
from __future__ import annotations

import re

import httpx

from ...errors import InvalidURLError, PrivateVideoError
from .base import SourceInfo, SourceProvider, register

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_URL_RE = re.compile(
    r"""^(?:https?://)?
        (?:
            (?:www\.)?youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|live/|embed/)(?P<a>[A-Za-z0-9_-]{11})
            |
            (?:www\.)?youtu\.be/(?P<b>[A-Za-z0-9_-]{11})
        )
    """,
    re.VERBOSE,
)


def parse_video_id(url: str) -> str | None:
    m = _URL_RE.match(url.strip())
    if not m:
        return None
    vid = m.group("a") or m.group("b")
    return vid if _ID_RE.match(vid) else None


@register
class YouTubeSourceProvider(SourceProvider):
    name = "youtube"

    def can_handle(self, url: str) -> bool:
        return parse_video_id(url) is not None

    def resolve(self, url: str) -> SourceInfo:
        vid = parse_video_id(url)
        if not vid:
            raise InvalidURLError(log=f"unparseable YouTube URL: {url!r}")

        info = SourceInfo(
            provider=self.name,
            kind="url",
            url=url.strip(),
            requires_file=True,
            policy_note=(
                "Click to Clip doesn't download videos from YouTube for you — it only "
                "processes files you're authorized to process. If this is your video (or "
                "you have permission), upload the original file or an authorized export "
                "and we'll analyze it locally."
            ),
        )

        try:
            resp = httpx.get(
                "https://www.youtube.com/oembed",
                params={"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"},
                headers={"User-Agent": "ClickToClip/0.1 (+https://github.com/macvolz/click-to-clip)"},
                timeout=6.0,
                follow_redirects=True,
            )
            if resp.status_code == 401:
                raise PrivateVideoError(log=f"oEmbed 401 for {vid}")
            resp.raise_for_status()
            data = resp.json()
            info.title = data.get("title")
            info.author = data.get("author_name")
        except PrivateVideoError:
            raise
        except Exception as exc:  # offline, blocked, removed, region-locked…
            info.warnings.append(
                "Couldn't fetch public metadata for this link (it may be private, "
                "removed, or the server has no internet access). You can still "
                "continue by uploading the video file."
            )
            info.warnings[-1] = (
                "Couldn't fetch public metadata for this link (it may be private, "
                "removed, or the server has no internet access). " + str(exc)[:120]
            )
        return info
