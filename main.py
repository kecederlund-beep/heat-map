"""Command-line entrypoint for batch PNG exports."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

from dedupe import EVENT_PRIORITY, dedupe_shots
from parser import infer_teams, read_events
from render_heatmap import HEATMAP_CMAPS, HEATMAP_PRESETS, render_heatmap
from render_momentum import DEFAULT_LULEA_TEAM, render_momentum_from_shots
from render_shotmap import render_shotmap
from rink import prepare_shots_for_rendering
from rink_config import DEFAULT_RINK_CONFIG, RinkConfig


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate calibrated hockey shotplot and heatmap PNGs.")
    parser.add_argument("csv", help="Input CSV or XLSX path.")
    parser.add_argument("--out", default="outputs", help="Output directory. Default: outputs")
    parser.add_argument("--home-team", default=None, help="Home team name for direction normalization.")
    parser.add_argument("--away-team", default=None, help="Away team name for direction normalization.")
    parser.add_argument("--left-goal-team", default=None, help="Team to render attacking the left goal.")
    parser.add_argument("--right-goal-team", default=None, help="Team to render attacking the right goal.")
    parser.add_argument("--team", default=None, help="Optional team filter.")
    parser.add_argument("--player", default=None, help="Optional player filter.")
    parser.add_argument("--event-types", default=None, help="Comma-separated event types. Default: all deduped shot types.")
    parser.add_argument(
        "--strength",
        default="all",
        choices=["all", "powerplay", "shorthanded", "even_strength"],
        help="Optional strength filter. Default: all",
    )

    parser.add_argument("--rink-length", type=float, default=DEFAULT_RINK_CONFIG.rink_length)
    parser.add_argument("--rink-width", type=float, default=DEFAULT_RINK_CONFIG.rink_width)
    parser.add_argument("--image-width", type=int, default=DEFAULT_RINK_CONFIG.image_width)
    parser.add_argument("--image-height", type=int, default=DEFAULT_RINK_CONFIG.image_height)
    parser.add_argument("--margin", type=int, default=DEFAULT_RINK_CONFIG.margin)
    parser.add_argument("--coord-x-min", type=float, default=DEFAULT_RINK_CONFIG.coord_x_min)
    parser.add_argument("--coord-x-max", type=float, default=DEFAULT_RINK_CONFIG.coord_x_max)
    parser.add_argument("--coord-y-min", type=float, default=DEFAULT_RINK_CONFIG.coord_y_min)
    parser.add_argument("--coord-y-max", type=float, default=DEFAULT_RINK_CONFIG.coord_y_max)
    parser.add_argument("--flip-x", action="store_true", help="Flip source x before projecting.")
    parser.add_argument("--flip-y", action="store_true", help="Flip source y before projecting.")
    parser.add_argument("--no-normalize-attack-direction", action="store_true", help="Disable attack-direction normalization.")
    parser.add_argument("--home-attacks-left-first", action="store_true", help="Home team attacks left in half/period 1.")
    parser.add_argument("--show-ice", action="store_true", help="Render a light ice surface background.")
    parser.add_argument("--opaque-background", action="store_true", help="Export with opaque white figure background.")
    parser.add_argument("--hide-legend", action="store_true", help="Hide shotplot legend.")
    parser.add_argument("--hide-shot-points", action="store_true", help="Hide shot points on shotplot exports.")
    parser.add_argument("--hide-heatmap", action="store_true", help="Hide heat layer on heatmap exports.")
    parser.add_argument("--show-goal-markers", action="store_true", help="Draw goal markers on shotplot and heatmap exports.")
    parser.add_argument("--show-goals-on-heatmap", action="store_true", help="Draw goal markers on heatmap exports.")
    parser.add_argument("--show-goal-scorer", action="store_true", help="Show scorer name next to goal markers.")
    parser.add_argument("--show-goal-position", action="store_true", help="Show normalized goal position next to goal markers.")
    parser.add_argument("--goal-marker", choices=["star", "circle_g", "ring", "puck"], default="star")
    parser.add_argument("--goal-marker-size", type=float, default=18.0)
    parser.add_argument("--goal-text-size", type=float, default=30.0)
    parser.add_argument("--goal-text-color", default="#111827")
    parser.add_argument("--goal-text-position", choices=["right", "left", "above", "below", "auto"], default="right")
    parser.add_argument("--goal-full-name", action="store_true", help="Show full scorer name instead of last name only.")
    parser.add_argument("--debug", action="store_true", help="Also export debug_calibration.png with grid and coordinate labels.")
    parser.add_argument("--heatmap-bins", type=int, default=240)
    parser.add_argument("--heatmap-preset", choices=list(HEATMAP_PRESETS), default="social_media")
    parser.add_argument("--heatmap-opacity", type=float, default=None, help="Override heatmap opacity, 0.0-1.0.")
    parser.add_argument("--heatmap-sigma", type=float, default=None, help="Override gaussian blur radius/sigma.")
    parser.add_argument("--heatmap-gamma", type=float, default=None, help="Override gamma/intensity curve.")
    parser.add_argument("--heatmap-hotspot-boost", type=float, default=None, help="Override hotspot boost multiplier.")
    parser.add_argument("--heatmap-blur-falloff", type=float, default=None, help="Override alpha falloff around hotspots.")
    parser.add_argument("--heatmap-cmap-preset", choices=list(HEATMAP_CMAPS), default=None)
    parser.add_argument("--momentum", action="store_true", help="Also export momentum_graph.png and momentum_data.csv.")
    parser.add_argument("--momentum-output", default=None, help="Momentum PNG path. Default: <out>/momentum_graph.png")
    parser.add_argument("--momentum-data-output", default=None, help="Momentum CSV path. Default: <out>/momentum_data.csv")
    parser.add_argument("--momentum-image-width", type=int, default=None, help="Momentum PNG canvas width. Default: --image-width")
    parser.add_argument("--momentum-image-height", type=int, default=None, help="Momentum PNG canvas height. Default: --image-height")
    parser.add_argument("--momentum-graph-left", type=float, default=None, help="Graph left position in pixels.")
    parser.add_argument("--momentum-graph-top", type=float, default=None, help="Graph top position in pixels.")
    parser.add_argument("--momentum-graph-width", type=float, default=None, help="Graph width in pixels.")
    parser.add_argument("--momentum-graph-height", type=float, default=None, help="Graph height in pixels.")
    parser.add_argument("--momentum-window-seconds", type=float, default=240.0, help="Trailing window size. Default: 240 seconds.")
    parser.add_argument("--momentum-lulea-team", default=DEFAULT_LULEA_TEAM, help="Team that should be positive/up. Default: Luleå Hockey")
    parser.add_argument("--momentum-opponent-team", default=None, help="Opponent team for color selection. Default: inferred.")
    parser.add_argument(
        "--momentum-lulea-color-mode",
        choices=["home", "away", "custom"],
        default="home",
        help="Color mode for Luleå/positive side. Default: home",
    )
    parser.add_argument(
        "--momentum-opponent-color-mode",
        choices=["home", "away", "custom"],
        default="away",
        help="Color mode for opponent/negative side. Default: away",
    )
    parser.add_argument("--momentum-lulea-color", default=None, help="Custom positive color, e.g. #e30613.")
    parser.add_argument("--momentum-opponent-color", default=None, help="Custom negative color, e.g. #f7c600.")
    parser.add_argument("--momentum-baseline-color", default="#ffffff")
    parser.add_argument("--momentum-grid-color", default="#ffffff")
    parser.add_argument("--momentum-text-color", default="#ffffff")
    parser.add_argument("--momentum-show-labels", action="store_true")
    parser.add_argument(
        "--momentum-smooth-minutes",
        type=int,
        default=1,
        help="Trailing rolling average in minutes. 1 disables smoothing.",
    )
    parser.add_argument("--momentum-show-goal-scorer", action="store_true", help="Show scorer surname at momentum goal markers.")
    parser.add_argument("--momentum-goal-text-size", type=int, default=22)
    parser.add_argument("--momentum-goal-text-color", default="#ffffff")
    parser.add_argument("--momentum-goal-font-path", default="", help="Optional local .ttf path for momentum scorer labels.")
    parser.add_argument(
        "--momentum-goal-font-url",
        default="https://res.cloudinary.com/dyswnxhhh/raw/upload/v1776922291/Prohibition-Regular_nhz5pf.ttf",
        help="Font URL used when no local momentum goal font path is supplied.",
    )
    parser.add_argument("--momentum-scale", type=int, default=3, help="Momentum supersampling scale. Default: 3")
    parser.add_argument("--coordinate-precision", type=int, default=2)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    cfg = RinkConfig(
        rink_length=args.rink_length,
        rink_width=args.rink_width,
        image_width=args.image_width,
        image_height=args.image_height,
        margin=args.margin,
        coord_x_min=args.coord_x_min,
        coord_x_max=args.coord_x_max,
        coord_y_min=args.coord_y_min,
        coord_y_max=args.coord_y_max,
        flip_x=args.flip_x,
        flip_y=args.flip_y,
        normalize_attack_direction=not args.no_normalize_attack_direction,
    )

    events = read_events(args.csv)
    shots = dedupe_shots(events, coordinate_precision=args.coordinate_precision)
    home_team, away_team = _resolve_teams(shots, args.home_team, args.away_team)
    left_goal_team = args.left_goal_team or home_team
    right_goal_team = args.right_goal_team or away_team
    prepared = prepare_shots_for_rendering(
        shots,
        cfg,
        left_goal_team=left_goal_team,
        right_goal_team=right_goal_team,
        normalize_attack_direction=not args.no_normalize_attack_direction,
    )
    prepared.to_csv(out_dir / "clean_shots.csv", index=False)

    common = {
        "config": cfg,
        "team": args.team,
        "player": args.player,
        "strength": args.strength,
        "event_types": _parse_event_types(args.event_types),
        "left_goal_team": left_goal_team,
        "right_goal_team": right_goal_team,
        "normalize_attack_direction": not args.no_normalize_attack_direction,
        "transparent": not args.opaque_background,
    }
    goal_common = {
        "show_goal_markers": args.show_goal_markers,
        "goal_marker": args.goal_marker,
        "goal_marker_size": args.goal_marker_size,
        "show_goal_scorer": args.show_goal_scorer,
        "show_goal_position": args.show_goal_position,
        "goal_text_size": args.goal_text_size,
        "goal_text_color": args.goal_text_color,
        "goal_text_position": args.goal_text_position,
        "goal_last_name_only": not args.goal_full_name,
    }
    heatmap_goal_common = {**goal_common, "show_goal_markers": args.show_goal_markers or args.show_goals_on_heatmap}

    render_shotmap(
        prepared,
        out_dir / "shotplot_with_rink.png",
        show_rink_lines=True,
        show_ice=args.show_ice,
        show_shots=not args.hide_shot_points,
        show_legend=not args.hide_legend,
        **goal_common,
        **common,
    )
    render_shotmap(
        prepared,
        out_dir / "shotplot_without_rink.png",
        show_rink_lines=False,
        show_ice=False,
        show_shots=not args.hide_shot_points,
        show_legend=False,
        **goal_common,
        **common,
    )
    render_heatmap(
        prepared,
        out_dir / "heatmap_with_rink.png",
        show_rink_lines=True,
        show_ice=args.show_ice,
        show_heatmap=not args.hide_heatmap,
        bins=args.heatmap_bins,
        heatmap_preset=args.heatmap_preset,
        opacity=args.heatmap_opacity,
        sigma=args.heatmap_sigma,
        gamma=args.heatmap_gamma,
        hotspot_boost=args.heatmap_hotspot_boost,
        blur_falloff=args.heatmap_blur_falloff,
        cmap_preset=args.heatmap_cmap_preset,
        **heatmap_goal_common,
        **common,
    )
    render_heatmap(
        prepared,
        out_dir / "heatmap_without_rink.png",
        show_rink_lines=False,
        show_ice=False,
        show_heatmap=not args.hide_heatmap,
        bins=args.heatmap_bins,
        heatmap_preset=args.heatmap_preset,
        opacity=args.heatmap_opacity,
        sigma=args.heatmap_sigma,
        gamma=args.heatmap_gamma,
        hotspot_boost=args.heatmap_hotspot_boost,
        blur_falloff=args.heatmap_blur_falloff,
        cmap_preset=args.heatmap_cmap_preset,
        **heatmap_goal_common,
        **common,
    )
    render_heatmap(
        prepared,
        out_dir / "heat_layer_only.png",
        show_rink_lines=False,
        show_ice=False,
        show_heatmap=True,
        bins=args.heatmap_bins,
        heatmap_preset=args.heatmap_preset,
        opacity=args.heatmap_opacity,
        sigma=args.heatmap_sigma,
        gamma=args.heatmap_gamma,
        hotspot_boost=args.heatmap_hotspot_boost,
        blur_falloff=args.heatmap_blur_falloff,
        cmap_preset=args.heatmap_cmap_preset,
        show_goal_markers=False,
        **{**common, "transparent": True},
    )

    momentum_png = None
    momentum_data = None
    if args.momentum:
        momentum_width = args.momentum_image_width or cfg.image_width
        momentum_height = args.momentum_image_height or cfg.image_height
        momentum_left = args.momentum_graph_left if args.momentum_graph_left is not None else momentum_width * 0.08
        momentum_top = args.momentum_graph_top if args.momentum_graph_top is not None else momentum_height * 0.68
        momentum_graph_width = args.momentum_graph_width if args.momentum_graph_width is not None else momentum_width * 0.84
        momentum_graph_height = args.momentum_graph_height if args.momentum_graph_height is not None else momentum_height * 0.22
        momentum_png, momentum_data = render_momentum_from_shots(
            shots,
            args.momentum_output or out_dir / "momentum_graph.png",
            args.momentum_data_output or out_dir / "momentum_data.csv",
            image_width=momentum_width,
            image_height=momentum_height,
            graph_left=momentum_left,
            graph_top=momentum_top,
            graph_width=momentum_graph_width,
            graph_height=momentum_graph_height,
            window_seconds=args.momentum_window_seconds,
            lulea_team=args.momentum_lulea_team,
            opponent_team=args.momentum_opponent_team,
            lulea_color_mode=args.momentum_lulea_color_mode,
            opponent_color_mode=args.momentum_opponent_color_mode,
            lulea_color=args.momentum_lulea_color,
            opponent_color=args.momentum_opponent_color,
            baseline_color=args.momentum_baseline_color,
            grid_color=args.momentum_grid_color,
            text_color=args.momentum_text_color,
            show_labels=args.momentum_show_labels,
            smooth_minutes=args.momentum_smooth_minutes,
            show_goal_scorer=args.momentum_show_goal_scorer,
            goal_text_size=args.momentum_goal_text_size,
            goal_text_color=args.momentum_goal_text_color,
            goal_font_path=args.momentum_goal_font_path,
            goal_font_url=args.momentum_goal_font_url,
            scale=args.momentum_scale,
        )

    if args.debug:
        render_shotmap(
            prepared,
            out_dir / "debug_calibration.png",
            show_rink_lines=True,
            show_ice=args.show_ice,
            show_legend=False,
            show_labels=False,
            debug=True,
            show_shots=not args.hide_shot_points,
            **goal_common,
            **common,
        )

    print(f"Clean shots: {out_dir / 'clean_shots.csv'}")
    print(f"Rendered calibrated PNG exports to: {out_dir}")
    if momentum_png is not None and momentum_data is not None:
        print(f"Momentum graph: {momentum_png}")
        print(f"Momentum data: {momentum_data}")
    if left_goal_team or right_goal_team:
        print(f"Direction teams: left_goal={left_goal_team or '-'}, right_goal={right_goal_team or '-'}")


def _resolve_teams(shots, home_team: str | None, away_team: str | None) -> tuple[str | None, str | None]:
    inferred_home, inferred_away = infer_teams(shots)
    return home_team or inferred_home, away_team or inferred_away


def _parse_event_types(raw: str | None) -> list[str] | None:
    if raw is None:
        return None
    aliases = {event.casefold(): event for event in EVENT_PRIORITY}
    selected = []
    for item in raw.split(","):
        key = item.strip().casefold()
        if not key:
            continue
        if key not in aliases:
            valid = ", ".join(EVENT_PRIORITY)
            raise ValueError(f"Unknown event type '{item.strip()}'. Valid values: {valid}")
        selected.append(aliases[key])
    return selected


if __name__ == "__main__":
    main()
