"""Heatmap rendering using shared rink-to-image coordinates."""

from __future__ import annotations

import os
from pathlib import Path
from dataclasses import dataclass
from typing import Sequence

_CACHE_DIR = Path(__file__).resolve().parent / ".cache"
(_CACHE_DIR / "matplotlib").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_CACHE_DIR / "matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(_CACHE_DIR))

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from scipy.ndimage import gaussian_filter

from coordinates import build_layout
from dedupe import filter_shots
from goal_markers import draw_goal_markers
from render_utils import save_figure
from rink import draw_debug_grid, draw_rink, make_canvas, prepare_shots_for_rendering
from rink_config import DEFAULT_RINK_CONFIG, RinkConfig


@dataclass(frozen=True)
class HeatmapPreset:
    opacity: float
    sigma: float
    gamma: float
    hotspot_boost: float
    blur_falloff: float
    cmap_preset: str


HEATMAP_PRESETS: dict[str, HeatmapPreset] = {
    "subtle": HeatmapPreset(opacity=0.48, sigma=6.4, gamma=0.9, hotspot_boost=1.05, blur_falloff=1.75, cmap_preset="sport"),
    "standard": HeatmapPreset(opacity=0.74, sigma=4.8, gamma=0.75, hotspot_boost=1.32, blur_falloff=1.35, cmap_preset="sport"),
    "strong": HeatmapPreset(opacity=0.9, sigma=3.5, gamma=0.68, hotspot_boost=1.75, blur_falloff=1.18, cmap_preset="sport_bold"),
    "social_media": HeatmapPreset(opacity=1.0, sigma=2.8, gamma=0.62, hotspot_boost=2.35, blur_falloff=1.05, cmap_preset="social_media"),
}


HEATMAP_CMAPS = {
    "sport": LinearSegmentedColormap.from_list(
        "hockey_heat_sport",
        [
            (0.00, (0.0, 0.0, 0.0, 0.0)),
            (0.08, "#B8C9FF"),
            (0.20, "#7FD6FF"),
            (0.35, "#66D98F"),
            (0.52, "#FFF45A"),
            (0.68, "#FFB13B"),
            (0.84, "#FF3B30"),
            (1.00, "#8B0000"),
        ],
    ),
    "sport_bold": LinearSegmentedColormap.from_list(
        "hockey_heat_sport_bold",
        [
            (0.00, (0.0, 0.0, 0.0, 0.0)),
            (0.06, "#A9C8FF"),
            (0.18, "#59CCFF"),
            (0.32, "#18D7A4"),
            (0.48, "#7AF05B"),
            (0.60, "#FFF04A"),
            (0.72, "#FF991F"),
            (0.86, "#FF2727"),
            (1.00, "#780000"),
        ],
    ),
    "social_media": LinearSegmentedColormap.from_list(
        "hockey_heat_social_media_sport",
        [
            (0.00, (0.0, 0.0, 0.0, 0.0)),
            (0.05, "#C7D8FF"),
            (0.16, "#62D5FF"),
            (0.30, "#13D7C6"),
            (0.43, "#45E05C"),
            (0.56, "#FFF45A"),
            (0.70, "#FF9E1B"),
            (0.84, "#FF2424"),
            (0.94, "#D00000"),
            (1.00, "#5C0000"),
        ],
    ),
    "deep_red": LinearSegmentedColormap.from_list(
        "hockey_heat_deep_red",
        [
            (0.00, (0.0, 0.0, 0.0, 0.0)),
            (0.08, "#9FC9FF"),
            (0.20, "#48CFFF"),
            (0.35, "#55D86D"),
            (0.52, "#FFE84D"),
            (0.66, "#FF9828"),
            (0.80, "#F52B2B"),
            (0.92, "#B00000"),
            (1.00, "#3D0000"),
        ],
    ),
}


def render_heatmap(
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
    show_heatmap: bool = True,
    transparent: bool = True,
    debug: bool = False,
    show_goal_markers: bool = False,
    goal_marker: str = "star",
    show_goal_scorer: bool = False,
    show_goal_position: bool = False,
    goal_text_size: float = 30.0,
    goal_text_color: str = "#111827",
    goal_text_position: str = "right",
    goal_last_name_only: bool = True,
    goal_marker_size: float = 18.0,
    bins: int = 220,
    sigma: float | None = None,
    heatmap_preset: str = "standard",
    opacity: float | None = None,
    gamma: float | None = None,
    hotspot_boost: float | None = None,
    blur_falloff: float | None = None,
    cmap_preset: str | None = None,
    close: bool = True,
) -> tuple[plt.Figure, plt.Axes]:
    """Render a transparent heat-density map from deduped shots."""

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
    settings = _resolve_heatmap_settings(
        heatmap_preset=heatmap_preset,
        opacity=opacity,
        sigma=sigma,
        gamma=gamma,
        hotspot_boost=hotspot_boost,
        blur_falloff=blur_falloff,
        cmap_preset=cmap_preset,
    )

    fig, ax = make_canvas(cfg, transparent=transparent, show_ice=show_ice)
    if show_heatmap:
        _draw_heat(ax, filtered, cfg, bins=bins, settings=settings)

    if show_rink_lines:
        draw_rink(ax, cfg, show_lines=True, show_outer_boundary=True)
    elif debug:
        draw_rink(ax, cfg, show_lines=False, show_outer_boundary=True)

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

    if output_path:
        save_figure(fig, output_path, dpi=cfg.dpi, transparent=transparent)
    if close:
        plt.close(fig)
    return fig, ax


def _draw_heat(ax: plt.Axes, shots: pd.DataFrame, cfg: RinkConfig, *, bins: int, settings: HeatmapPreset) -> None:
    x = pd.to_numeric(shots.get("image_x", pd.Series(dtype=float)), errors="coerce").to_numpy(dtype=float)
    y = pd.to_numeric(shots.get("image_y", pd.Series(dtype=float)), errors="coerce").to_numpy(dtype=float)
    valid = np.isfinite(x) & np.isfinite(y)
    x = x[valid]
    y = y[valid]
    if len(x) == 0:
        return

    x_bins = max(20, int(bins))
    y_bins = max(20, int(round(x_bins * cfg.image_height / cfg.image_width)))
    heat, x_edges, y_edges = np.histogram2d(
        x,
        y,
        bins=[x_bins, y_bins],
        range=[[0, cfg.image_width], [0, cfg.image_height]],
    )
    heat = gaussian_filter(heat.T, sigma=settings.sigma)
    if heat.max() <= 0:
        return

    heat = heat / heat.max()
    boosted_heat = np.clip(heat * settings.hotspot_boost, 0, 1)
    heat_for_color = np.clip(np.power(boosted_heat, settings.gamma), 0, 1)
    alpha_source = np.clip(np.power(boosted_heat, settings.blur_falloff), 0, 1)
    alpha = np.clip(alpha_source * settings.opacity, 0, settings.opacity)
    alpha = _mask_alpha_to_rink(alpha, x_edges, y_edges, cfg)
    ax.imshow(
        heat_for_color,
        extent=[x_edges[0], x_edges[-1], y_edges[-1], y_edges[0]],
        origin="upper",
        cmap=HEATMAP_CMAPS[settings.cmap_preset],
        alpha=alpha,
        interpolation="bilinear",
        zorder=4,
    )


def _resolve_heatmap_settings(
    *,
    heatmap_preset: str,
    opacity: float | None,
    sigma: float | None,
    gamma: float | None,
    hotspot_boost: float | None,
    blur_falloff: float | None,
    cmap_preset: str | None,
) -> HeatmapPreset:
    key = (heatmap_preset or "standard").strip().casefold()
    if key not in HEATMAP_PRESETS:
        valid = ", ".join(HEATMAP_PRESETS)
        raise ValueError(f"Unknown heatmap preset '{heatmap_preset}'. Valid presets: {valid}")

    base = HEATMAP_PRESETS[key]
    cmap_key = (cmap_preset or base.cmap_preset).strip().casefold()
    if cmap_key not in HEATMAP_CMAPS:
        valid = ", ".join(HEATMAP_CMAPS)
        raise ValueError(f"Unknown heatmap color map '{cmap_preset}'. Valid color maps: {valid}")

    return HeatmapPreset(
        opacity=float(np.clip(base.opacity if opacity is None else opacity, 0.0, 1.0)),
        sigma=max(0.1, float(base.sigma if sigma is None else sigma)),
        gamma=max(0.1, float(base.gamma if gamma is None else gamma)),
        hotspot_boost=max(0.1, float(base.hotspot_boost if hotspot_boost is None else hotspot_boost)),
        blur_falloff=max(0.1, float(base.blur_falloff if blur_falloff is None else blur_falloff)),
        cmap_preset=cmap_key,
    )


def _mask_alpha_to_rink(alpha: np.ndarray, x_edges: np.ndarray, y_edges: np.ndarray, cfg: RinkConfig) -> np.ndarray:
    layout = build_layout(cfg)
    x_centers = (x_edges[:-1] + x_edges[1:]) / 2
    y_centers = (y_edges[:-1] + y_edges[1:]) / 2
    inside_x = (x_centers >= layout.rink_left) & (x_centers <= layout.rink_right)
    inside_y = (y_centers >= layout.rink_top) & (y_centers <= layout.rink_bottom)
    inside = inside_y[:, None] & inside_x[None, :]
    return np.where(inside, alpha, 0)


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
