"""Design tokens from the authoritative TUI specification."""

from __future__ import annotations

from collections.abc import Mapping

TOKENS: dict[str, str] = {
    "bg": "#0B0F14",
    "surface": "#111827",
    "surface2": "#1F2937",
    "border": "#223046",
    "text": "#E5E7EB",
    "muted": "#94A3B8",
    "accent": "#2DD4BF",
    "accent2": "#60A5FA",
    "ok": "#34D399",
    "warn": "#F59E0B",
    "error": "#EF4444",
}


def reduced_motion(env: Mapping[str, str]) -> bool:
    """Return True when animation and gradients must be disabled."""
    return env.get("CML_REDUCED_MOTION") == "1" or env.get("NO_COLOR") is not None
