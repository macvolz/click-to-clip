"""Local file source provider (direct upload of creator-owned content)."""
from __future__ import annotations

from .base import SourceInfo, SourceProvider, register


@register
class FileSourceProvider(SourceProvider):
    name = "file"

    def can_handle(self, url: str) -> bool:
        return url.startswith("file:") or url == ""

    def resolve(self, url: str) -> SourceInfo:
        name = url.removeprefix("file:")
        return SourceInfo(
            provider=self.name,
            kind="file",
            requires_file=False,
            title=name or None,
        )
