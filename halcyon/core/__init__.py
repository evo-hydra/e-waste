"""
FDMC-compliant core package entrypoint.

This namespace re-exports the primary Halcyon service constructs so that
downstream agents can import from `core` rather than the legacy module layout.
"""

from typing import TYPE_CHECKING

from halcyon_core.config import HalcyonSettings  # noqa: F401

__all__ = ["HalcyonSettings", "HalcyonCoreService"]

if TYPE_CHECKING:  # pragma: no cover
    from halcyon_core.service import HalcyonCoreService


def __getattr__(name: str):
    if name == "HalcyonCoreService":
        from halcyon_core.service import HalcyonCoreService as _HalcyonCoreService

        return _HalcyonCoreService
    raise AttributeError(f"module 'core' has no attribute {name!r}")
