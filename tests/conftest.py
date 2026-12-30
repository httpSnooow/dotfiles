"""Shared pytest fixtures for tests/."""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import palette_lib as pl  # noqa: E402


@pytest.fixture()
def palette() -> dict:
    return pl.load_palette()


@pytest.fixture()
def allowed_hexes(palette: dict) -> set[str]:
    return pl.flat_hexes(palette) | {"#000000", "#ffffff"}
