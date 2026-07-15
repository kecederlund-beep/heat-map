"""Terminal momentum graph rendering for hockey shot events."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from photoshop_momentum_export import (
    PROHIBITION_FONT_URL,
    WEIGHTS,
    MomentumEvent,
    calculate_momentum,
    momentum_duration_seconds,
    normalize_events_to_period_time,
    parse_time_seconds,
    render_momentum_graph,
    smooth_timeline,
    write_momentum_data,
)
from team_colors import normalize_hex_color, normalize_team_key, team_color


DEFAULT_LULEA_TEAM = "Luleå Hockey"


def render_momentum_from_shots(
    shots: pd.DataFrame,
    output_path: str | Path,
    data_output_path: str | Path,
    *,
    image_width: int,
    image_height: int,
    graph_left: float,
    graph_top: float,
    graph_width: float,
    graph_height: float,
    window_seconds: float = 240.0,
    lulea_team: str = DEFAULT_LULEA_TEAM,
    opponent_team: str | None = None,
    lulea_color_mode: str = "home",
    opponent_color_mode: str = "away",
    lulea_color: str | None = None,
    opponent_color: str | None = None,
    baseline_color: str = "#ffffff",
    grid_color: str = "#ffffff",
    text_color: str = "#ffffff",
    show_labels: bool = False,
    smooth_minutes: int = 1,
    show_goal_scorer: bool = False,
    goal_text_size: int = 22,
    goal_text_color: str = "#ffffff",
    goal_font_path: str = "",
    goal_font_url: str = PROHIBITION_FONT_URL,
    scale: int = 3,
) -> tuple[Path, Path]:
    """Create momentum graph PNG and momentum data CSV from clean shot rows."""

    positive_team = lulea_team or DEFAULT_LULEA_TEAM
    negative_team = opponent_team or infer_opponent_team(shots, lulea_team=positive_team) or "Opponent"
    events = normalize_events_to_period_time(shots_to_momentum_events(shots, lulea_team=positive_team))
    duration_seconds = momentum_duration_seconds(events)
    timeline = calculate_momentum(events, window_seconds=window_seconds, duration_seconds=duration_seconds)
    if smooth_minutes > 1:
        timeline = smooth_timeline(timeline, window_minutes=smooth_minutes)

    data_path = Path(data_output_path).expanduser()
    write_momentum_data(data_path, timeline)

    image = render_momentum_graph(
        events=events,
        timeline=timeline,
        width=image_width,
        height=image_height,
        graph_left=graph_left,
        graph_top=graph_top,
        graph_width=graph_width,
        graph_height=graph_height,
        duration_seconds=duration_seconds,
        positive_color=parse_rgb(
            team_color(
                positive_team,
                mode=lulea_color_mode,
                custom=lulea_color,
                fallback="#e30613",
            )
        ),
        negative_color=parse_rgb(
            team_color(
                negative_team,
                mode=opponent_color_mode,
                custom=opponent_color,
                fallback="#7c3aed",
            )
        ),
        baseline_color=parse_rgb(normalize_hex_color(baseline_color, fallback="#ffffff")),
        grid_color=parse_rgb(normalize_hex_color(grid_color, fallback="#ffffff")),
        text_color=parse_rgb(normalize_hex_color(text_color, fallback="#ffffff")),
        goal_text_color=parse_rgb(normalize_hex_color(goal_text_color, fallback="#ffffff")),
        positive_label=positive_team,
        negative_label=negative_team,
        show_labels=show_labels,
        show_goal_scorer=show_goal_scorer,
        goal_text_size=goal_text_size,
        goal_font_path=goal_font_path,
        goal_font_url=goal_font_url,
        scale=scale,
    )

    output = Path(output_path).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    return output, data_path


def shots_to_momentum_events(shots: pd.DataFrame, *, lulea_team: str) -> list[MomentumEvent]:
    events: list[MomentumEvent] = []
    if shots.empty:
        return events

    for _, row in shots.iterrows():
        event_type = str(row.get("event_type", row.get("action", ""))).strip()
        weight = WEIGHTS.get(event_type, 0.0)
        if weight <= 0:
            continue

        seconds = parse_time_seconds(row.get("start"), row.get("half"))
        if seconds is None or seconds < 0:
            continue
        period = parse_period_value(row.get("half"))

        team = str(row.get("team", "")).strip()
        side = "lulea" if is_lulea_team(team, lulea_team=lulea_team) else "opponent"
        events.append(
            MomentumEvent(
                seconds=seconds,
                side=side,
                event_type=event_type,
                weight=weight,
                period=period,
                scorer=str(row.get("player", "") or "").strip(),
            )
        )

    return events


def infer_opponent_team(shots: pd.DataFrame, *, lulea_team: str) -> str | None:
    if "team" not in shots.columns:
        return None

    seen: set[str] = set()
    for value in shots["team"].dropna():
        team = str(value).strip()
        key = normalize_team_key(team)
        if not team or key in seen:
            continue
        seen.add(key)
        if not is_lulea_team(team, lulea_team=lulea_team):
            return team
    return None


def is_lulea_team(team: object, *, lulea_team: str) -> bool:
    key = normalize_team_key(team)
    lulea_key = normalize_team_key(lulea_team)
    return key == lulea_key or key in {"lh", "lulea", "lulea hockey", "lulea/mssk", "lulea hockey/mssk"} or "lulea" in key


def parse_rgb(hex_color: str) -> tuple[int, int, int]:
    color = normalize_hex_color(hex_color).lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def parse_period_value(value: object) -> int | None:
    try:
        period = int(float(str(value).strip().replace(",", ".")))
    except (TypeError, ValueError):
        return None
    if 1 <= period <= 20:
        return period
    return None
