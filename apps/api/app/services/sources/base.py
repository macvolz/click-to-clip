"""Source ingestion providers.

A ``SourceProvider`` knows how to recognize and resolve one kind of content
source. Adding a new source (e.g. a self-hosted media server you own) means
adding a new provider class and registering it — nothing else changes.

Policy (see README "Legal & platform design"):
- Direct file upload is always supported (creator-owned / authorized files).
- URL sources are validated and their public metadata read, but the service
  never bypasses platform access controls. For sources the user may not be
  allowed to download, the provider returns ``requires_file=True`` and the UI
  walks the user through the authorized-file workflow.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SourceInfo:
    provider: str
    kind: str  # "file" | "url"
    url: str | None = None
    title: str | None = None
    author: str | None = None
    duration: float | None = None
    requires_file: bool = False
    policy_note: str | None = None
    warnings: list[str] = field(default_factory=list)


class SourceProvider:
    name = "base"

    def can_handle(self, url: str) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    def resolve(self, url: str) -> SourceInfo:  # pragma: no cover - interface
        raise NotImplementedError


_REGISTRY: list[SourceProvider] = []


def register(provider: SourceProvider | type) -> SourceProvider:
    if isinstance(provider, type):
        provider = provider()
    _REGISTRY.append(provider)
    return provider


def all_providers() -> list[SourceProvider]:
    return list(_REGISTRY)


def find_provider(url: str) -> SourceProvider | None:
    for p in _REGISTRY:
        if p.can_handle(url):
            return p
    return None
