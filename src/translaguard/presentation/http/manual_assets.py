"""Shared self-hosted asset lookup for the server-rendered manual pages."""

from __future__ import annotations

from pathlib import Path

ASSET_DIRECTORY = Path(__file__).resolve().with_name("docs_assets")

FONT_MEDIA_TYPES = {
    "jetbrains-mono-400-normal-latin-ext.woff2": "font/woff2",
    "jetbrains-mono-400-normal-latin.woff2": "font/woff2",
    "source-serif-4-400-normal-latin-ext.woff2": "font/woff2",
    "source-serif-4-400-normal-latin.woff2": "font/woff2",
    "vt323-400-normal-latin-ext.woff2": "font/woff2",
    "vt323-400-normal-latin.woff2": "font/woff2",
}
