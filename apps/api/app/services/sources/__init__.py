"""Source provider registry."""
from . import base, file_source, youtube  # noqa: F401  (importing registers providers)

__all__ = ["base", "SourceInfo", "SourceProvider", "find_provider", "all_providers"]
from .base import SourceInfo, SourceProvider, all_providers, find_provider  # noqa: E402
