"""Shared figure export helpers."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import matplotlib.pyplot as plt


def figure_to_png_bytes(fig: plt.Figure, *, dpi: int, transparent: bool = True) -> bytes:
    buffer = BytesIO()
    facecolor = "none" if transparent else fig.get_facecolor()
    fig.savefig(buffer, format="png", dpi=dpi, transparent=transparent, facecolor=facecolor, pad_inches=0)
    buffer.seek(0)
    return buffer.getvalue()


def save_figure(fig: plt.Figure, output_path: str | Path, *, dpi: int, transparent: bool = True) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    facecolor = "none" if transparent else fig.get_facecolor()
    fig.savefig(path, dpi=dpi, transparent=transparent, facecolor=facecolor, pad_inches=0)
