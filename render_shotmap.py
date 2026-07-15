"""Shotplot rendering using shared rink-to-image coordinates."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Sequence

_CACHE_DIR = Path(__file__).resolve().parent / ".cache"
(_CACHE_DIR / "matplotlib").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_CACHE_DIR / "matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(_CACHE_DIR))

import matplotlib.pyplot as plt
import pandas as pd

from dedupe import EVENT_PRIORITY, filter_shots
from goal_markers import draw_goal_markers
from render_utils import save_figure
from rink import draw_debug_grid, draw_rink, make_canvas, prepare_shots_for_rendering
from rink_config import DEFAULT_RINK_CONFIG, SHOT_STYLES, RinkConfig


def render_shotmap(
    shots: pd.DataFrame,
    output_path: str | Path | None = None,
    *,
    config: RinkConfig | None = None,
    team: str | None = None,
    player: str | None = None,
    strength: str = "all",
    event_types: Sequence[str] | None = None,
    home_team: str | None = None,
    away_team: str | None = None,
    home_attacks_right_first: bool = True,
    left_goal_team: str | None = None,
    right_goal_team: str | None = None,
    normalize_attack_direction: bool | None = None,
    show_rink_lines: bool = True,
    show_ice: bool = False,
    show_shots: bool = True,
    transparent: bool = True,
    show_legend: bool = True,
    show_labels: bool = False,
    show_goal_markers: bool = False,
    goal_marker: str = "star",
    show_goal_scorer: bool = False,
    show_goal_position: bool = False,
    goal_text_size: float = 30.0,
    goal_text_color: str = "#111827",
    goal_text_position: str = "right",
    goal_last_name_only: bool = True,
    goal_marker_size: float = 18.0,
    debug: bool = False,
    close: bool = True,
) -> tuple[plt.Figure, plt.Axes]:
    """Render a shotplot PNG with optional rink lines and debug grid."""

    cfg = config or DEFAULT_RINK_CONFIG
    prepared = _ensure_render_coordinates(
        shots,
        cfg,
        home_team=home_team,
        away_team=away_team,
        home_attacks_right_first=home_attacks_right_first,
        left_goal_team=left_goal_team,
        right_goal_team=right_goal_team,
        normalize_attack_direction=normalize_attack_direction,
    )
    filtered = _filter_render_shots(prepared, team=team, player=player, strength=strength, event_types=event_types)

    fig, ax = make_canvas(cfg, transparent=transparent, show_ice=show_ice)
    if show_rink_lines:
        draw_rink(ax, cfg, show_lines=True, show_outer_boundary=True)
    elif debug:
        draw_rink(ax, cfg, show_lines=False, show_outer_boundary=True)

    handles = []
    if show_shots:
        for event_type in sorted(SHOT_STYLES, key=lambda action: EVENT_PRIORITY.get(action, 999)):
            if show_goal_markers and event_type == "Goals":
                continue
            event_shots = filtered.loc[filtered["event_type"] == event_type]
            if event_shots.empty:
                continue
            style = SHOT_STYLES[event_type]
            scatter = ax.scatter(
                pd.to_numeric(event_shots["image_x"], errors="coerce"),
                pd.to_numeric(event_shots["image_y"], errors="coerce"),
                s=style["size"],
                marker=style["marker"],
                c=style["color"],
                edgecolors=style["edgecolor"],
                linewidths=style["linewidth"],
                alpha=0.95,
                label=event_type,
                zorder=style["zorder"],
            )
            handles.append(scatter)

    if show_labels and not filtered.empty:
        _draw_shot_labels(ax, filtered)

    if debug:
        draw_debug_grid(ax, cfg, shots=filtered, label_shots=True)

    if show_goal_markers:
        draw_goal_markers(
            ax,
            filtered,
            cfg,
            marker=goal_marker,
            show_scorer=show_goal_scorer,
            show_position=show_goal_position,
            last_name_only=goal_last_name_only,
            text_size=goal_text_size,
            text_color=goal_text_color,
            text_position=goal_text_position,
            marker_size=goal_marker_size,
        )

    if show_legend and handles:
        legend = ax.legend(
            handles=handles,
            loc="upper left",
            bbox_to_anchor=(0.025, 0.975),
            frameon=False,
            fontsize=10,
            labelspacing=0.65,
            handletextpad=0.4,
            borderaxespad=0,
        )
        for text in legend.get_texts():
            text.set_color("#111827")

    if output_path:
        save_figure(fig, output_path, dpi=cfg.dpi, transparent=transparent)
    if close:
        plt.close(fig)
    return fig, ax


def _ensure_render_coordinates(
    shots: pd.DataFrame,
    config: RinkConfig,
    *,
    home_team: str | None,
    away_team: str | None,
    home_attacks_right_first: bool,
    left_goal_team: str | None,
    right_goal_team: str | None,
    normalize_attack_direction: bool | None,
) -> pd.DataFrame:
    required = {"rink_x", "rink_y", "image_x", "image_y"}
    if required.issubset(shots.columns):
        return shots.copy()
    return prepare_shots_for_rendering(
        shots,
        config,
        home_team=home_team,
        away_team=away_team,
        home_attacks_right_first=home_attacks_right_first,
        left_goal_team=left_goal_team,
        right_goal_team=right_goal_team,
        normalize_attack_direction=normalize_attack_direction,
    )


def _filter_render_shots(
    shots: pd.DataFrame,
    *,
    team: str | None,
    player: str | None,
    strength: str,
    event_types: Sequence[str] | None,
) -> pd.DataFrame:
    filtered = filter_shots(shots, team=team, player=player, strength=strength)
    if event_types is not None:
        allowed = set(event_types)
        filtered = filtered.loc[filtered["event_type"].isin(allowed)].copy()
    return filtered


def _draw_shot_labels(ax: plt.Axes, shots: pd.DataFrame) -> None:
    for row in shots.itertuples(index=False):
        label = getattr(row, "event_type", "")
        ax.text(
            float(getattr(row, "image_x")) + 7,
            float(getattr(row, "image_y")) - 7,
            str(label),
            fontsize=7,
            color="#111827",
            alpha=0.85,
            zorder=10,
        )
