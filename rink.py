"""Rink drawing and attack-direction normalization."""

from __future__ import annotations

import os
from pathlib import Path

_CACHE_DIR = Path(__file__).resolve().parent / ".cache"
(_CACHE_DIR / "matplotlib").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_CACHE_DIR / "matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(_CACHE_DIR))

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Arc, Circle, FancyBboxPatch, Rectangle

from coordinates import add_coordinate_columns, build_layout, rink_to_image
from rink_config import DEFAULT_RINK_CONFIG, RinkConfig


def prepare_shots_for_rendering(
    shots: pd.DataFrame,
    config: RinkConfig | None = None,
    *,
    home_team: str | None = None,
    away_team: str | None = None,
    home_attacks_right_first: bool = True,
    left_goal_team: str | None = None,
    right_goal_team: str | None = None,
    normalize_attack_direction: bool | None = None,
) -> pd.DataFrame:
    """Calibrate shot coordinates and optionally normalize attack direction."""

    cfg = config or DEFAULT_RINK_CONFIG
    prepared = add_coordinate_columns(shots, cfg)
    prepared["pos_x_original"] = prepared["rink_x"].astype(float)
    prepared["pos_y_original"] = prepared["rink_y"].astype(float)

    should_normalize = cfg.normalize_attack_direction if normalize_attack_direction is None else normalize_attack_direction
    if should_normalize:
        prepared = normalize_attack_direction_by_team(
            prepared,
            config=cfg,
            left_goal_team=left_goal_team or home_team,
            right_goal_team=right_goal_team or away_team,
        )
    else:
        prepared["pos_x_norm"] = prepared["pos_x_original"]
        prepared["pos_y_norm"] = prepared["pos_y_original"]
        prepared["was_flipped"] = False
        prepared["attack_direction"] = prepared["pos_x_norm"].map(lambda value: "left" if float(value) < cfg.center_x else "right")

    prepared["rink_x"] = prepared["pos_x_norm"].astype(float)
    prepared["rink_y"] = prepared["pos_y_norm"].astype(float)
    image_x, image_y = rink_to_image(prepared["pos_x_norm"], prepared["pos_y_norm"], cfg)
    prepared["image_x"] = image_x
    prepared["image_y"] = image_y
    return prepared


def normalize_attack_direction_by_team(
    shots: pd.DataFrame,
    *,
    config: RinkConfig | None = None,
    left_goal_team: str | None = None,
    right_goal_team: str | None = None,
) -> pd.DataFrame:
    """Mirror shots so selected teams attack their chosen rendered goal.

    A team assigned to the left goal will have all attempts rendered on the left
    attacking half. A team assigned to the right goal will have all attempts
    rendered on the right attacking half. When a shot is flipped, both x and y
    are mirrored:

    ``x_norm = RINK_LENGTH - x``
    ``y_norm = RINK_WIDTH - y``
    """

    cfg = config or DEFAULT_RINK_CONFIG
    result = shots.copy()
    if "rink_x" not in result.columns or "rink_y" not in result.columns:
        result = add_coordinate_columns(result, cfg)
    if "pos_x_original" not in result.columns or "pos_y_original" not in result.columns:
        result["pos_x_original"] = result["rink_x"].astype(float)
        result["pos_y_original"] = result["rink_y"].astype(float)

    desired_by_team = _desired_goal_by_team(left_goal_team=left_goal_team, right_goal_team=right_goal_team)
    normalized_x = []
    normalized_y = []
    flipped = []
    directions = []
    for row in result.itertuples(index=False):
        x = float(getattr(row, "pos_x_original"))
        y = float(getattr(row, "pos_y_original"))
        team = str(getattr(row, "team", "") or "")
        current_direction = "left" if x < cfg.center_x else "right"
        direction = desired_by_team.get(team.strip().casefold(), current_direction)
        should_flip = direction != current_direction
        normalized_x.append(cfg.rink_length - x if should_flip else x)
        normalized_y.append(cfg.rink_width - y if should_flip else y)
        flipped.append(should_flip)
        directions.append(direction)

    result["pos_x_norm"] = normalized_x
    result["pos_y_norm"] = normalized_y
    result["was_flipped"] = np.asarray(flipped, dtype=bool)
    result["attack_direction"] = directions
    result["rink_x"] = result["pos_x_norm"].astype(float)
    result["rink_y"] = result["pos_y_norm"].astype(float)
    return result


def normalize_attack_direction(
    shots: pd.DataFrame,
    *,
    config: RinkConfig | None = None,
    home_team: str | None = None,
    away_team: str | None = None,
    home_attacks_right_first: bool = True,
) -> pd.DataFrame:
    """Backward-compatible wrapper for older callers.

    New code should use ``normalize_attack_direction_by_team`` with explicit
    ``left_goal_team`` and ``right_goal_team``.
    """

    return normalize_attack_direction_by_team(
        shots,
        config=config,
        left_goal_team=home_team,
        right_goal_team=away_team,
    )


def make_canvas(
    config: RinkConfig | None = None,
    *,
    transparent: bool = True,
    show_ice: bool = False,
) -> tuple[plt.Figure, plt.Axes]:
    """Create an image-pixel canvas for a rink render."""

    cfg = config or DEFAULT_RINK_CONFIG
    fig = plt.figure(figsize=(cfg.image_width / cfg.dpi, cfg.image_height / cfg.dpi), dpi=cfg.dpi)
    fig.patch.set_alpha(0 if transparent else 1)
    fig.patch.set_facecolor((1, 1, 1, 0) if transparent else "white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, cfg.image_width)
    ax.set_ylim(cfg.image_height, 0)
    ax.axis("off")
    ax.set_facecolor((1, 1, 1, 0))

    if show_ice:
        layout = build_layout(cfg)
        ax.add_patch(
            FancyBboxPatch(
                (layout.rink_left, layout.rink_top),
                layout.rink_pixel_width,
                layout.rink_pixel_height,
                boxstyle=f"round,pad=0,rounding_size={cfg.corner_radius * layout.scale}",
                linewidth=0,
                facecolor=cfg.style.background_color,
                alpha=0.82,
                zorder=0,
            )
        )

    return fig, ax


def draw_rink(
    ax: plt.Axes,
    config: RinkConfig | None = None,
    *,
    show_lines: bool = True,
    show_outer_boundary: bool = True,
) -> None:
    """Draw rink details using the shared ``rink_to_image`` projection."""

    cfg = config or DEFAULT_RINK_CONFIG
    layout = build_layout(cfg)
    style = cfg.style

    if show_outer_boundary:
        ax.add_patch(
            FancyBboxPatch(
                (layout.rink_left, layout.rink_top),
                layout.rink_pixel_width,
                layout.rink_pixel_height,
                boxstyle=f"round,pad=0,rounding_size={cfg.corner_radius * layout.scale}",
                linewidth=2.0,
                edgecolor=style.boards_color,
                facecolor="none",
                alpha=0.96,
                zorder=2,
            )
        )

    if not show_lines:
        return

    _draw_vertical_rink_line(ax, cfg.red_x, cfg, style.red_line_color, linewidth=1.8, alpha=0.75, zorder=2)
    for x in (cfg.blue_left_x, cfg.blue_right_x):
        _draw_vertical_rink_line(ax, x, cfg, style.blue_line_color, linewidth=2.4, alpha=0.88, zorder=2)

    for x in (cfg.goal_left_x, cfg.goal_right_x):
        _draw_vertical_rink_line(ax, x, cfg, style.red_line_color, linewidth=1.35, alpha=0.65, zorder=2)
        _draw_goal(ax, x, cfg)
        _draw_crease(ax, x, cfg)

    _draw_center_ice(ax, cfg)
    for x in (cfg.zone_faceoff_left_x, cfg.zone_faceoff_right_x):
        for y in (cfg.lower_faceoff_y, cfg.upper_faceoff_y):
            _draw_faceoff_circle(ax, x, y, cfg)


def draw_debug_grid(
    ax: plt.Axes,
    config: RinkConfig | None = None,
    *,
    shots: pd.DataFrame | None = None,
    grid_step: float = 5.0,
    label_shots: bool = True,
) -> None:
    """Draw calibration grid, axes, boundaries, and optional shot labels."""

    cfg = config or DEFAULT_RINK_CONFIG
    style = cfg.style
    x_values = _range_values(0, cfg.rink_length, grid_step)
    y_values = _range_values(0, cfg.rink_width, grid_step)

    for x in x_values:
        alpha = 0.45 if x in {0, cfg.rink_length, cfg.center_x} else 0.22
        color = style.debug_axis_color if x in {0, cfg.rink_length, cfg.center_x} else style.debug_grid_color
        _draw_vertical_rink_line(ax, x, cfg, color, linewidth=1.0, alpha=alpha, zorder=12)
        tx, ty = rink_to_image(x, 0, cfg)
        ax.text(tx, ty + 18, f"x={x:g}", ha="center", va="top", fontsize=7, color=style.debug_axis_color, zorder=13)

    for y in y_values:
        alpha = 0.45 if y in {0, cfg.rink_width, cfg.center_y} else 0.22
        color = style.debug_axis_color if y in {0, cfg.rink_width, cfg.center_y} else style.debug_grid_color
        _draw_horizontal_rink_line(ax, y, cfg, color, linewidth=1.0, alpha=alpha, zorder=12)
        tx, ty = rink_to_image(0, y, cfg)
        ax.text(tx - 12, ty, f"y={y:g}", ha="right", va="center", fontsize=7, color=style.debug_axis_color, zorder=13)

    if shots is not None and label_shots and not shots.empty:
        for row in shots.itertuples(index=False):
            image_x = getattr(row, "image_x", None)
            image_y = getattr(row, "image_y", None)
            pos_x = getattr(row, "pos_x", None)
            pos_y = getattr(row, "pos_y", None)
            if image_x is None or image_y is None:
                continue
            ax.text(
                float(image_x) + 6,
                float(image_y) - 6,
                f"{float(pos_x):.1f},{float(pos_y):.1f}",
                fontsize=6.5,
                color="#0f172a",
                alpha=0.95,
                zorder=14,
            )


def _draw_vertical_rink_line(
    ax: plt.Axes,
    x: float,
    cfg: RinkConfig,
    color: str,
    *,
    linewidth: float,
    alpha: float,
    zorder: int,
) -> None:
    x0, y0 = rink_to_image(x, 0, cfg)
    x1, y1 = rink_to_image(x, cfg.rink_width, cfg)
    ax.plot([x0, x1], [y0, y1], color=color, linewidth=linewidth, alpha=alpha, zorder=zorder)


def _draw_horizontal_rink_line(
    ax: plt.Axes,
    y: float,
    cfg: RinkConfig,
    color: str,
    *,
    linewidth: float,
    alpha: float,
    zorder: int,
) -> None:
    x0, y0 = rink_to_image(0, y, cfg)
    x1, y1 = rink_to_image(cfg.rink_length, y, cfg)
    ax.plot([x0, x1], [y0, y1], color=color, linewidth=linewidth, alpha=alpha, zorder=zorder)


def _draw_goal(ax: plt.Axes, goal_line_x: float, cfg: RinkConfig) -> None:
    direction = -1 if goal_line_x < cfg.center_x else 1
    x0 = goal_line_x
    x1 = np.clip(goal_line_x + direction * cfg.goal_depth, 0, cfg.rink_length)
    y0 = cfg.center_y - cfg.goal_width / 2
    y1 = cfg.center_y + cfg.goal_width / 2
    _draw_rink_rect(ax, x0, y0, x1, y1, cfg, edgecolor=cfg.style.red_line_color, linewidth=1.35, alpha=0.85, zorder=3)


def _draw_crease(ax: plt.Axes, goal_line_x: float, cfg: RinkConfig) -> None:
    center_x, center_y = rink_to_image(goal_line_x, cfg.center_y, cfg)
    radius = cfg.crease_radius * build_layout(cfg).scale
    theta1, theta2 = (90, 270) if goal_line_x > cfg.center_x else (-90, 90)
    ax.add_patch(
        Arc(
            (center_x, center_y),
            width=2 * radius,
            height=2 * radius,
            angle=0,
            theta1=theta1,
            theta2=theta2,
            linewidth=1.3,
            color=cfg.style.crease_color,
            alpha=0.7,
            zorder=3,
        )
    )


def _draw_center_ice(ax: plt.Axes, cfg: RinkConfig) -> None:
    _draw_circle(ax, cfg.center_x, cfg.center_y, cfg.faceoff_circle_radius, cfg, cfg.style.red_line_color, fill=False, alpha=0.55)
    _draw_dot(ax, cfg.center_x, cfg.center_y, cfg.center_dot_radius, cfg, cfg.style.red_line_color, alpha=0.78)


def _draw_faceoff_circle(ax: plt.Axes, x: float, y: float, cfg: RinkConfig) -> None:
    _draw_circle(ax, x, y, cfg.faceoff_circle_radius, cfg, cfg.style.red_line_color, fill=False, alpha=0.55)
    _draw_dot(ax, x, y, cfg.faceoff_dot_radius, cfg, cfg.style.red_line_color, alpha=0.78)

    for sign in (-1, 1):
        _draw_horizontal_segment(
            ax,
            x - cfg.hash_mark_width / 2,
            x + cfg.hash_mark_width / 2,
            y + sign * cfg.hash_mark_y_offset,
            cfg,
            cfg.style.red_line_color,
            alpha=0.55,
        )


def _draw_circle(
    ax: plt.Axes,
    x: float,
    y: float,
    radius: float,
    cfg: RinkConfig,
    color: str,
    *,
    fill: bool,
    alpha: float,
) -> None:
    cx, cy = rink_to_image(x, y, cfg)
    radius_px = radius * build_layout(cfg).scale
    ax.add_patch(
        Circle(
            (cx, cy),
            radius_px,
            fill=fill,
            facecolor=color if fill else "none",
            edgecolor=color,
            linewidth=1.2,
            alpha=alpha,
            zorder=3,
        )
    )


def _draw_dot(ax: plt.Axes, x: float, y: float, radius: float, cfg: RinkConfig, color: str, *, alpha: float) -> None:
    _draw_circle(ax, x, y, radius, cfg, color, fill=True, alpha=alpha)


def _draw_horizontal_segment(
    ax: plt.Axes,
    x0: float,
    x1: float,
    y: float,
    cfg: RinkConfig,
    color: str,
    *,
    alpha: float,
) -> None:
    ix0, iy0 = rink_to_image(x0, y, cfg)
    ix1, iy1 = rink_to_image(x1, y, cfg)
    ax.plot([ix0, ix1], [iy0, iy1], color=color, linewidth=1.0, alpha=alpha, zorder=3)


def _draw_rink_rect(
    ax: plt.Axes,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    cfg: RinkConfig,
    *,
    edgecolor: str,
    linewidth: float,
    alpha: float,
    zorder: int,
) -> None:
    ix0, iy0 = rink_to_image(x0, y0, cfg)
    ix1, iy1 = rink_to_image(x1, y1, cfg)
    ax.add_patch(
        Rectangle(
            (min(ix0, ix1), min(iy0, iy1)),
            abs(ix1 - ix0),
            abs(iy1 - iy0),
            linewidth=linewidth,
            edgecolor=edgecolor,
            facecolor="none",
            alpha=alpha,
            zorder=zorder,
        )
    )


def _desired_goal_by_team(*, left_goal_team: str | None, right_goal_team: str | None) -> dict[str, str]:
    desired: dict[str, str] = {}
    if left_goal_team:
        desired[left_goal_team.strip().casefold()] = "left"
    if right_goal_team:
        desired[right_goal_team.strip().casefold()] = "right"
    return {team: direction for team, direction in desired.items() if team}


def _attack_direction_for_row(
    rink_x: float,
    team: str,
    half: object,
    *,
    config: RinkConfig,
    home_team: str | None,
    away_team: str | None,
    home_attacks_right_first: bool,
) -> str:
    team_key = team.strip().casefold()
    home_key = home_team.strip().casefold() if home_team else None
    away_key = away_team.strip().casefold() if away_team else None
    half_number = _safe_int(half)

    if half_number is not None and home_key and away_key and team_key in {home_key, away_key}:
        odd_half = half_number % 2 == 1
        home_attacks_right = home_attacks_right_first if odd_half else not home_attacks_right_first
        if team_key == home_key:
            return "right" if home_attacks_right else "left"
        return "left" if home_attacks_right else "right"

    return "right" if rink_x >= config.center_x else "left"


def _safe_int(value: object) -> int | None:
    try:
        if pd.isna(value):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _range_values(start: float, stop: float, step: float) -> list[float]:
    values: list[float] = []
    current = start
    while current <= stop + 1e-9:
        values.append(round(current, 6))
        current += step
    return values
