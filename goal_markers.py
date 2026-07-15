"""Goal marker overlays for shotplots and heatmaps."""

from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Literal
from urllib.error import URLError
from urllib.request import urlopen

_CACHE_DIR = Path(__file__).resolve().parent / ".cache"
(_CACHE_DIR / "matplotlib").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_CACHE_DIR / "matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(_CACHE_DIR))

import matplotlib.pyplot as plt
from matplotlib import font_manager
import matplotlib.patheffects as pe
import pandas as pd

from rink_config import DEFAULT_RINK_CONFIG, RinkConfig


GoalMarker = Literal["star", "circle_g", "ring", "puck"]
TextPosition = Literal["right", "left", "above", "below", "auto"]
PROHIBITION_FONT_URL = "https://res.cloudinary.com/dyswnxhhh/raw/upload/v1776922291/Prohibition-Regular_nhz5pf.ttf"
FONT_CACHE_DIR = _CACHE_DIR / "fonts"
PROHIBITION_FONT_PATH = FONT_CACHE_DIR / "Prohibition-Regular.ttf"


def draw_goal_markers(
    ax: plt.Axes,
    shots: pd.DataFrame,
    config: RinkConfig | None = None,
    *,
    marker: GoalMarker = "star",
    show_scorer: bool = False,
    show_position: bool = False,
    last_name_only: bool = True,
    text_size: float = 12.0,
    text_color: str = "#111827",
    text_position: TextPosition = "right",
    marker_size: float = 18.0,
) -> None:
    """Draw deduped goal markers on top of an existing render."""

    cfg = config or DEFAULT_RINK_CONFIG
    goals = shots.loc[shots.get("event_type", pd.Series(dtype=str)) == "Goals"].copy()
    if goals.empty:
        return

    occupied_text_boxes: list[tuple[float, float, float, float]] = []
    for goal in goals.itertuples(index=False):
        x = float(getattr(goal, "image_x"))
        y = float(getattr(goal, "image_y"))
        _draw_marker(ax, x, y, marker=marker, marker_size=marker_size)

        label = _goal_label(
            goal,
            show_scorer=show_scorer,
            show_position=show_position,
            last_name_only=last_name_only,
        )
        if label:
            _draw_goal_text(
                ax,
                x,
                y,
                label,
                cfg,
                position=text_position,
                size=text_size,
                color=text_color,
                marker_size=marker_size,
                occupied_boxes=occupied_text_boxes,
            )


def _draw_marker(ax: plt.Axes, x: float, y: float, *, marker: GoalMarker, marker_size: float) -> None:
    marker_px = float(max(12.0, min(marker_size, 24.0)))
    marker_pt = _px_to_points(ax, marker_px)
    glow_pt = _px_to_points(ax, marker_px * 1.55)

    if marker == "star":
        ax.scatter([x], [y], s=glow_pt**2, marker="*", c="#ef233c", alpha=0.22, linewidths=0, zorder=98)
        ax.scatter(
            [x],
            [y],
            s=marker_pt**2,
            marker="*",
            c="#dc2626",
            edgecolors="white",
            linewidths=1.15,
            zorder=101,
        )
        return

    if marker == "circle_g":
        ax.scatter([x], [y], s=marker_pt**2, marker="o", c="#dc2626", edgecolors="white", linewidths=1.25, zorder=101)
        ax.text(
            x,
            y + 0.3,
            "G",
            ha="center",
            va="center",
            fontsize=_px_to_points(ax, marker_px * 0.68),
            color="white",
            weight="bold",
            zorder=102,
        )
        return

    if marker == "ring":
        ax.scatter([x], [y], s=(marker_pt * 1.18) ** 2, marker="o", facecolors="none", edgecolors="white", linewidths=2.0, zorder=100)
        ax.scatter([x], [y], s=marker_pt**2, marker="o", facecolors="none", edgecolors="#dc2626", linewidths=1.35, zorder=101)
        return

    if marker == "puck":
        ax.scatter([x], [y], s=(marker_pt * 0.88) ** 2, marker="o", c="#09090b", edgecolors="white", linewidths=1.1, zorder=101)
        ax.scatter([x], [y], s=(marker_pt * 1.12) ** 2, marker="o", facecolors="none", edgecolors="#dc2626", linewidths=0.95, zorder=100)
        return

    raise ValueError("marker must be one of: star, circle_g, ring, puck")


def _goal_label(goal: object, *, show_scorer: bool, show_position: bool, last_name_only: bool) -> str:
    lines: list[str] = []
    if show_scorer:
        player = str(getattr(goal, "player", "") or "").strip()
        if player:
            lines.append(_format_player_name(player, last_name_only=last_name_only))
    if show_position:
        x = _safe_float(getattr(goal, "pos_x_norm", getattr(goal, "rink_x", math.nan)))
        y = _safe_float(getattr(goal, "pos_y_norm", getattr(goal, "rink_y", math.nan)))
        if math.isfinite(x) and math.isfinite(y):
            lines.append(f"{x:.1f}, {y:.1f}")
    return "\n".join(lines)


def _draw_goal_text(
    ax: plt.Axes,
    x: float,
    y: float,
    label: str,
    cfg: RinkConfig,
    *,
    position: TextPosition,
    size: float,
    color: str,
    marker_size: float,
    occupied_boxes: list[tuple[float, float, float, float]],
) -> None:
    text_px = float(max(18.0, min(size, 42.0)))
    resolved = _resolve_position(position, x, y, cfg, label=label, text_px=text_px, marker_size=marker_size)
    placement = _resolve_non_overlapping_text_placement(
        label,
        x,
        y,
        cfg,
        preferred=resolved,
        requested=position,
        text_px=text_px,
        marker_size=marker_size,
        occupied_boxes=occupied_boxes,
    )
    text_pt = _px_to_points(ax, text_px)
    occupied_boxes.append(placement["box"])  # type: ignore[arg-type]
    _draw_goal_text_connector(
        ax,
        marker_x=x,
        marker_y=y,
        box=placement["box"],  # type: ignore[arg-type]
        color=color,
        marker_size=marker_size,
    )
    ax.text(
        placement["text_x"],
        placement["text_y"],
        label,
        ha=placement["ha"],
        va=placement["va"],
        fontsize=text_pt,
        fontproperties=_prohibition_font(text_pt),
        color=color,
        weight="bold",
        zorder=103,
        linespacing=0.9,
        path_effects=[pe.withStroke(linewidth=2.3, foreground="white", alpha=0.92)],
    )


def _resolve_non_overlapping_text_placement(
    label: str,
    x: float,
    y: float,
    cfg: RinkConfig,
    *,
    preferred: Literal["right", "left", "above", "below"],
    requested: TextPosition,
    text_px: float,
    marker_size: float,
    occupied_boxes: list[tuple[float, float, float, float]],
) -> dict[str, object]:
    candidates: list[dict[str, object]] = []
    positions = _candidate_positions(preferred, requested)
    lane_offsets = [0, -1, 1, -2, 2]
    padding = max(10.0, marker_size * 0.65)

    for position in positions:
        for lane in lane_offsets:
            candidate = _text_placement_candidate(
                label,
                x,
                y,
                cfg,
                position=position,
                text_px=text_px,
                marker_size=marker_size,
                lane=lane,
            )
            candidate["score"] = _placement_score(
                candidate["box"],  # type: ignore[arg-type]
                occupied_boxes,
                cfg,
                padding=padding,
                lane=lane,
                position=position,
                preferred=preferred,
            )
            candidates.append(candidate)
            if candidate["score"] == 0:
                return candidate

    return min(candidates, key=lambda item: float(item["score"]))


def _candidate_positions(
    preferred: Literal["right", "left", "above", "below"],
    requested: TextPosition,
) -> list[Literal["right", "left", "above", "below"]]:
    if requested == "auto":
        opposite = {"right": "left", "left": "right", "above": "below", "below": "above"}[preferred]
        order = [preferred, opposite, "above", "below", "right", "left"]
    else:
        opposite = {"right": "left", "left": "right", "above": "below", "below": "above"}[preferred]
        order = [preferred, opposite]

    result: list[Literal["right", "left", "above", "below"]] = []
    for position in order:
        if position not in result:
            result.append(position)
    return result


def _text_placement_candidate(
    label: str,
    x: float,
    y: float,
    cfg: RinkConfig,
    *,
    position: Literal["right", "left", "above", "below"],
    text_px: float,
    marker_size: float,
    lane: int,
) -> dict[str, object]:
    width = _estimate_text_width(label, text_px)
    height = _estimate_text_height(label, text_px)
    gap = max(8.0, marker_size * 0.55)
    lane_gap = max(8.0, text_px * 0.32)
    margin = 12.0

    offsets = {
        "right": (marker_size / 2 + gap, lane * (height + lane_gap), "left", "center"),
        "left": (-(marker_size / 2 + gap), lane * (height + lane_gap), "right", "center"),
        "above": (lane * (width * 0.55 + lane_gap), -(marker_size / 2 + gap), "center", "bottom"),
        "below": (lane * (width * 0.55 + lane_gap), marker_size / 2 + gap, "center", "top"),
    }
    dx, dy, ha, va = offsets[position]
    text_x = x + dx
    text_y = y + dy

    box = _text_box(text_x, text_y, width, height, ha=ha, va=va)
    shift_x = 0.0
    shift_y = 0.0
    if box[0] < margin:
        shift_x = margin - box[0]
    elif box[2] > cfg.image_width - margin:
        shift_x = cfg.image_width - margin - box[2]
    if box[1] < margin:
        shift_y = margin - box[1]
    elif box[3] > cfg.image_height - margin:
        shift_y = cfg.image_height - margin - box[3]

    text_x += shift_x
    text_y += shift_y
    box = _text_box(text_x, text_y, width, height, ha=ha, va=va)
    return {
        "text_x": text_x,
        "text_y": text_y,
        "box": box,
        "ha": ha,
        "va": va,
        "text_px": text_px,
        "position": position,
    }


def _text_box(
    text_x: float,
    text_y: float,
    width: float,
    height: float,
    *,
    ha: str,
    va: str,
) -> tuple[float, float, float, float]:
    if ha == "left":
        left = text_x
    elif ha == "right":
        left = text_x - width
    else:
        left = text_x - width / 2

    if va == "top":
        top = text_y
    elif va == "bottom":
        top = text_y - height
    else:
        top = text_y - height / 2

    return left, top, left + width, top + height


def _placement_score(
    box: tuple[float, float, float, float],
    occupied_boxes: list[tuple[float, float, float, float]],
    cfg: RinkConfig,
    *,
    padding: float,
    lane: int,
    position: str,
    preferred: str,
) -> float:
    overlap = _total_overlap_area(box, occupied_boxes, padding=padding)
    boundary_penalty = _boundary_penalty(box, cfg)
    lane_penalty = abs(lane) * 80.0
    position_penalty = 0.0 if position == preferred else 140.0
    return overlap * 100.0 + boundary_penalty * 80.0 + lane_penalty + position_penalty


def _draw_goal_text_connector(
    ax: plt.Axes,
    *,
    marker_x: float,
    marker_y: float,
    box: tuple[float, float, float, float],
    color: str,
    marker_size: float,
) -> None:
    target_x, target_y = _nearest_point_on_box(marker_x, marker_y, box)
    distance = math.hypot(target_x - marker_x, target_y - marker_y)
    if distance < marker_size * 1.35:
        return

    ax.plot(
        [marker_x, target_x],
        [marker_y, target_y],
        color=color,
        linewidth=1.1,
        alpha=0.75,
        zorder=102,
        path_effects=[pe.withStroke(linewidth=2.4, foreground="white", alpha=0.75)],
    )


def _nearest_point_on_box(
    x: float,
    y: float,
    box: tuple[float, float, float, float],
) -> tuple[float, float]:
    return (
        min(max(x, box[0]), box[2]),
        min(max(y, box[1]), box[3]),
    )


def _total_overlap_area(
    box: tuple[float, float, float, float],
    occupied_boxes: list[tuple[float, float, float, float]],
    *,
    padding: float,
) -> float:
    expanded = (box[0] - padding, box[1] - padding, box[2] + padding, box[3] + padding)
    total = 0.0
    for occupied in occupied_boxes:
        overlap_width = max(0.0, min(expanded[2], occupied[2]) - max(expanded[0], occupied[0]))
        overlap_height = max(0.0, min(expanded[3], occupied[3]) - max(expanded[1], occupied[1]))
        total += overlap_width * overlap_height
    return total


def _boundary_penalty(box: tuple[float, float, float, float], cfg: RinkConfig) -> float:
    return (
        max(0.0, -box[0])
        + max(0.0, -box[1])
        + max(0.0, box[2] - cfg.image_width)
        + max(0.0, box[3] - cfg.image_height)
    )


def _resolve_position(
    position: TextPosition,
    x: float,
    y: float,
    cfg: RinkConfig,
    *,
    label: str,
    text_px: float,
    marker_size: float,
) -> Literal["right", "left", "above", "below"]:
    if position != "auto":
        preferred = position
        if _text_fits(label, text_px, cfg, x=x, position=preferred, marker_size=marker_size):
            return preferred
        opposite = {"right": "left", "left": "right", "above": "below", "below": "above"}[preferred]
        if _text_fits(label, text_px, cfg, x=x, position=opposite, marker_size=marker_size):
            return opposite
        return "above" if y > cfg.image_height * 0.5 else "below"

    if x > cfg.image_width * 0.78:
        return "left"
    if x < cfg.image_width * 0.22:
        return "right"
    if y < cfg.image_height * 0.22:
        return "below"
    return "right"


def _text_fits(label: str, text_px: float, cfg: RinkConfig, *, x: float, position: str, marker_size: float) -> bool:
    width = _estimate_text_width(label, text_px)
    gap = max(8.0, marker_size * 0.55) + marker_size / 2
    margin = 18.0
    if position == "right":
        return x + gap + width <= cfg.image_width - margin
    if position == "left":
        return x - gap - width >= margin
    return width <= cfg.image_width - 2 * margin


def _estimate_text_width(label: str, text_px: float) -> float:
    longest_line = max(label.splitlines() or [""], key=len)
    return len(longest_line) * text_px * 0.68


def _estimate_text_height(label: str, text_px: float) -> float:
    line_count = max(1, len(label.splitlines()))
    return line_count * text_px * 1.2


def _format_player_name(player: str, *, last_name_only: bool) -> str:
    full_name = player.strip()
    if not last_name_only:
        return full_name
    if not full_name:
        return ""
    if " " not in full_name:
        return full_name
    last_name, _first_name = full_name.rsplit(" ", 1)
    return last_name.strip()


def _safe_float(value: object) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan


def _px_to_points(ax: plt.Axes, px: float) -> float:
    return px * 72.0 / ax.figure.dpi


def _prohibition_font(size_pt: float) -> font_manager.FontProperties | None:
    font_path = _ensure_prohibition_font()
    if font_path is None:
        return None
    return font_manager.FontProperties(fname=str(font_path), size=size_pt, weight="bold")


def _ensure_prohibition_font() -> Path | None:
    if PROHIBITION_FONT_PATH.exists():
        return PROHIBITION_FONT_PATH
    try:
        FONT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with urlopen(PROHIBITION_FONT_URL, timeout=4) as response:
            PROHIBITION_FONT_PATH.write_bytes(response.read())
        return PROHIBITION_FONT_PATH
    except (OSError, URLError, TimeoutError):
        return None
