"""Render a transparent hockey momentum graph PNG for Photoshop."""

from __future__ import annotations

import argparse
import csv
import math
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


WEIGHTS = {
    "Goals": 5.0,
    "Goal": 5.0,
    "Shots on goal": 2.0,
    "Shot on Goal": 2.0,
    "Shot on goal": 2.0,
    "Power play shots": 2.0,
    "Short-handed shots": 2.0,
    "Missed shots": 1.0,
    "Missed Shot": 1.0,
    "Missed shot": 1.0,
    "Blocked shots": 1.0,
    "Blocked Shot": 1.0,
    "Blocked shot": 1.0,
    "Shots": 1.0,
}


@dataclass(frozen=True)
class MomentumEvent:
    seconds: float
    side: str
    event_type: str
    weight: float
    period: int | None = None
    scorer: str = ""


PROHIBITION_FONT_URL = "https://res.cloudinary.com/dyswnxhhh/raw/upload/v1776922291/Prohibition-Regular_nhz5pf.ttf"
FONT_CACHE_DIR = Path(__file__).resolve().parent / ".cache" / "fonts"
PROHIBITION_FONT_PATH = FONT_CACHE_DIR / "Prohibition-Regular.ttf"
DEFAULT_DURATION_SECONDS = 3600.0
MIN_FINAL_PERIOD_SECONDS = 60.0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Render transparent momentum graph PNG.")
    parser.add_argument("--events-csv", required=True, help="CSV with time,period,side,event_type columns.")
    parser.add_argument("--output", required=True, help="Output transparent PNG.")
    parser.add_argument("--data-output", required=True, help="Momentum data CSV output.")
    parser.add_argument("--width", type=int, required=True, help="Full document width.")
    parser.add_argument("--height", type=int, required=True, help="Full document height.")
    parser.add_argument("--graph-left", type=float, required=True)
    parser.add_argument("--graph-top", type=float, required=True)
    parser.add_argument("--graph-width", type=float, required=True)
    parser.add_argument("--graph-height", type=float, required=True)
    parser.add_argument("--window-seconds", type=float, default=240.0)
    parser.add_argument("--positive-color", default="#e30613")
    parser.add_argument("--negative-color", default="#7c3aed")
    parser.add_argument("--baseline-color", default="#ffffff")
    parser.add_argument("--grid-color", default="#ffffff")
    parser.add_argument("--text-color", default="#ffffff")
    parser.add_argument("--positive-label", default="Luleå Hockey")
    parser.add_argument("--negative-label", default="Opponent")
    parser.add_argument("--show-labels", action="store_true")
    parser.add_argument("--smooth-minutes", type=int, default=1, help="Rolling average smoothing window. 1 disables smoothing.")
    parser.add_argument("--show-goal-scorer", action="store_true")
    parser.add_argument("--goal-text-size", type=int, default=22)
    parser.add_argument("--goal-text-color", default="#ffffff")
    parser.add_argument("--goal-font-path", default="")
    parser.add_argument("--goal-font-url", default=PROHIBITION_FONT_URL)
    parser.add_argument("--scale", type=int, default=3, help="Supersampling scale.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    events = read_events(args.events_csv)
    duration_seconds = momentum_duration_seconds(events)
    timeline = calculate_momentum(
        events,
        window_seconds=max(1.0, args.window_seconds),
        duration_seconds=duration_seconds,
    )
    if args.smooth_minutes > 1:
        timeline = smooth_timeline(timeline, window_minutes=args.smooth_minutes)
    write_momentum_data(args.data_output, timeline)
    image = render_momentum_graph(
        events=events,
        timeline=timeline,
        width=max(1, args.width),
        height=max(1, args.height),
        graph_left=args.graph_left,
        graph_top=args.graph_top,
        graph_width=max(10.0, args.graph_width),
        graph_height=max(10.0, args.graph_height),
        duration_seconds=duration_seconds,
        positive_color=parse_color(args.positive_color),
        negative_color=parse_color(args.negative_color),
        baseline_color=parse_color(args.baseline_color),
        grid_color=parse_color(args.grid_color),
        text_color=parse_color(args.text_color),
        goal_text_color=parse_color(args.goal_text_color),
        positive_label=args.positive_label,
        negative_label=args.negative_label,
        show_labels=args.show_labels,
        show_goal_scorer=args.show_goal_scorer,
        goal_text_size=max(6, args.goal_text_size),
        goal_font_path=args.goal_font_path,
        goal_font_url=args.goal_font_url,
        scale=max(1, min(args.scale, 5)),
    )
    output_path = Path(args.output).expanduser()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path)


def read_events(path: str | Path) -> list[MomentumEvent]:
    events: list[MomentumEvent] = []
    with Path(path).expanduser().open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            event_type = clean_text(row.get("event_type"))
            weight = WEIGHTS.get(event_type, 0.0)
            if weight <= 0:
                continue

            period = parse_period(row.get("period"))
            seconds = parse_time_seconds(row.get("time"), row.get("period"))
            if seconds is None or seconds < 0:
                continue

            side = clean_text(row.get("side")).lower()
            if side not in {"lulea", "opponent"}:
                continue

            events.append(
                MomentumEvent(
                    seconds=seconds,
                    side=side,
                    event_type=event_type,
                    weight=weight,
                    period=period,
                    scorer=clean_text(row.get("scorer")) or clean_text(row.get("player")),
                )
            )
    return normalize_events_to_period_time(events)


def parse_time_seconds(value: object, period_value: object = None) -> float | None:
    text = clean_text(value)
    if text == "":
        return None

    period = parse_period(period_value)
    offset = (period - 1) * 1200.0 if period is not None else 0.0

    if ":" in text:
        parts = [part.strip() for part in text.split(":")]
        if len(parts) == 2:
            minutes = parse_float(parts[0])
            seconds = parse_float(parts[1])
            if minutes is None or seconds is None:
                return None
            return offset + minutes * 60.0 + seconds
        if len(parts) == 3:
            first = parse_float(parts[0])
            second = parse_float(parts[1])
            third = parse_float(parts[2])
            if first is None or second is None or third is None:
                return None
            return first * 3600.0 + second * 60.0 + third

    number = parse_float(text)
    if number is None:
        return None

    if period is not None and period > 1 and number <= 1200:
        return offset + number
    return number


def parse_period(value: object) -> int | None:
    text = clean_text(value)
    if text == "":
        return None

    match = re.search(r"\d+", text)
    if not match:
        return None

    period = int(match.group(0))
    if 1 <= period <= 20:
        return period
    return None


def parse_float(value: object) -> float | None:
    text = clean_text(value).replace(",", ".")
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def calculate_momentum(
    events: list[MomentumEvent],
    *,
    window_seconds: float,
    duration_seconds: float = DEFAULT_DURATION_SECONDS,
) -> list[tuple[int, float]]:
    timeline: list[tuple[int, float]] = []
    duration = max(DEFAULT_DURATION_SECONDS, duration_seconds)
    minute_count = max(60, int(math.ceil(duration / 60.0)))
    for minute in range(1, minute_count + 1):
        window_end = minute * 60.0
        window_start = max(0.0, window_end - window_seconds)
        lulea_points = 0.0
        opponent_points = 0.0

        for event in events:
            if window_start <= event.seconds <= window_end:
                if event.side == "lulea":
                    lulea_points += event.weight
                else:
                    opponent_points += event.weight

        timeline.append((minute, lulea_points - opponent_points))
    return timeline


def momentum_duration_seconds(events: list[MomentumEvent]) -> float:
    max_seconds = max([event.seconds for event in events] + [DEFAULT_DURATION_SECONDS])
    return max(DEFAULT_DURATION_SECONDS, math.ceil(max_seconds / 60.0) * 60.0)


def period_boundary_seconds(duration_seconds: float) -> list[float]:
    duration = max(DEFAULT_DURATION_SECONDS, duration_seconds)
    boundaries: list[float] = []
    boundary = 1200.0
    while boundary < duration:
        boundaries.append(boundary)
        boundary += 1200.0
    return boundaries


def normalize_events_to_period_time(events: list[MomentumEvent]) -> list[MomentumEvent]:
    """Compress irregular source timestamps into equal 20-minute period blocks."""

    period_values = sorted({event.period for event in events if event.period is not None and event.period > 0})
    if len(period_values) <= 1:
        return events

    if events_already_use_period_clock(events):
        return events

    period_starts: dict[int, float] = {}
    period_maxes: dict[int, float] = {}
    for period in period_values:
        seconds_in_period = [event.seconds for event in events if event.period == period]
        if not seconds_in_period:
            continue
        period_starts[period] = min(seconds_in_period)
        period_maxes[period] = max(seconds_in_period)

    normalized: list[MomentumEvent] = []
    for event in events:
        period = event.period
        if period is None or period <= 0 or period not in period_starts:
            normalized.append(event)
            continue

        period_start = period_starts[period]
        next_period = next((value for value in period_values if value > period and value in period_starts), None)
        if next_period is not None:
            period_end = period_starts[next_period]
            period_span = max(1.0, period_end - period_start)
            ratio = min(1.0, max(0.0, (event.seconds - period_start) / period_span))
            normalized_offset = ratio * 1200.0
        else:
            raw_span = max(0.0, period_maxes.get(period, period_start) - period_start)
            final_span = min(1200.0, max(MIN_FINAL_PERIOD_SECONDS, raw_span))
            if raw_span <= 0:
                normalized_offset = final_span
            else:
                normalized_offset = min(final_span, max(0.0, event.seconds - period_start))

        normalized_seconds = (period - 1) * 1200.0 + normalized_offset
        normalized.append(replace(event, seconds=normalized_seconds))

    return normalized


def events_already_use_period_clock(events: list[MomentumEvent]) -> bool:
    tolerance = 90.0
    period_events = [event for event in events if event.period is not None and event.period > 0]
    if not period_events:
        return True

    for event in period_events:
        period = event.period or 1
        expected_start = (period - 1) * 1200.0 - tolerance
        expected_end = period * 1200.0 + tolerance
        if event.seconds < expected_start or event.seconds > expected_end:
            return False
    return True


def write_momentum_data(path: str | Path, timeline: list[tuple[int, float]]) -> None:
    output_path = Path(path).expanduser()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Minute", "Momentum Score"])
        for minute, score in timeline:
            writer.writerow([minute, format_number(score)])


def smooth_timeline(timeline: list[tuple[int, float]], *, window_minutes: int) -> list[tuple[int, float]]:
    """Apply a trailing rolling average to the minute-by-minute momentum score."""

    window = max(1, int(window_minutes))
    if window <= 1:
        return timeline

    smoothed: list[tuple[int, float]] = []
    scores = [score for _, score in timeline]
    for index, (minute, _) in enumerate(timeline):
        start = max(0, index - window + 1)
        values = scores[start : index + 1]
        smoothed.append((minute, sum(values) / len(values)))
    return smoothed


def render_momentum_graph(
    *,
    events: list[MomentumEvent],
    timeline: list[tuple[int, float]],
    width: int,
    height: int,
    graph_left: float,
    graph_top: float,
    graph_width: float,
    graph_height: float,
    duration_seconds: float = DEFAULT_DURATION_SECONDS,
    positive_color: tuple[int, int, int],
    negative_color: tuple[int, int, int],
    baseline_color: tuple[int, int, int],
    grid_color: tuple[int, int, int],
    text_color: tuple[int, int, int],
    goal_text_color: tuple[int, int, int] = (255, 255, 255),
    positive_label: str,
    negative_label: str,
    show_labels: bool,
    show_goal_scorer: bool = False,
    goal_text_size: int = 22,
    goal_font_path: str = "",
    goal_font_url: str = PROHIBITION_FONT_URL,
    scale: int,
) -> Image.Image:
    image = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    left = graph_left * scale
    top = graph_top * scale
    graph_w = graph_width * scale
    graph_h = graph_height * scale
    right = left + graph_w
    bottom = top + graph_h
    baseline_y = top + graph_h * 0.5
    plot_top = top + graph_h * 0.08
    plot_bottom = bottom - graph_h * 0.12
    amplitude = min(baseline_y - plot_top, plot_bottom - baseline_y)

    scores = [score for _, score in timeline]
    max_abs = max([abs(score) for score in scores] + [1.0])
    max_abs *= 1.12

    duration = max(DEFAULT_DURATION_SECONDS, duration_seconds)
    total_minutes = max(60.0, duration / 60.0)

    def x_for_minute(minute: float) -> float:
        return left + (minute / total_minutes) * graph_w

    def y_for_score(score: float) -> float:
        return baseline_y - (score / max_abs) * amplitude

    for boundary_seconds in period_boundary_seconds(duration):
        x = left + (boundary_seconds / duration) * graph_w
        draw.line([(x, plot_top), (x, plot_bottom)], fill=rgba(grid_color, 90), width=max(1, scale))

    points = [(x_for_minute(minute), y_for_score(score)) for minute, score in timeline]
    positive_curve = [(x, y_for_score(max(0.0, score))) for (minute, score), (x, _) in zip(timeline, points)]
    negative_curve = [(x, y_for_score(min(0.0, score))) for (minute, score), (x, _) in zip(timeline, points)]

    if positive_curve:
        draw.polygon(
            [(positive_curve[0][0], baseline_y)] + positive_curve + [(positive_curve[-1][0], baseline_y)],
            fill=rgba(positive_color, 96),
        )
    if negative_curve:
        draw.polygon(
            [(negative_curve[0][0], baseline_y)] + negative_curve + [(negative_curve[-1][0], baseline_y)],
            fill=rgba(negative_color, 96),
        )

    if len(points) > 1:
        draw_signed_momentum_line(
            draw,
            timeline=timeline,
            x_for_minute=x_for_minute,
            y_for_score=y_for_score,
            positive_color=positive_color,
            negative_color=negative_color,
            width=max(2, 3 * scale),
        )

    draw.line([(left, baseline_y), (right, baseline_y)], fill=rgba(baseline_color, 180), width=max(1, 2 * scale))
    draw.line([(left, plot_top), (left, plot_bottom)], fill=rgba(baseline_color, 86), width=max(1, scale))

    draw_goal_markers(
        draw,
        events=events,
        x_for_second=lambda seconds: left + (seconds / duration) * graph_w,
        baseline_y=baseline_y,
        left_limit=left,
        right_limit=right,
        plot_top=plot_top,
        plot_bottom=plot_bottom,
        positive_color=positive_color,
        negative_color=negative_color,
        text_color=goal_text_color,
        font=load_goal_font(goal_text_size * scale, font_path=goal_font_path, font_url=goal_font_url),
        show_scorer=show_goal_scorer,
        scale=scale,
    )

    if show_labels:
        draw_labels(
            draw,
            left=left,
            right=right,
            top=plot_top,
            bottom=plot_bottom,
            baseline_y=baseline_y,
            text_color=text_color,
            positive_label=positive_label,
            negative_label=negative_label,
            scale=scale,
        )

    if scale > 1:
        image = image.resize((width, height), Image.Resampling.LANCZOS)
    return image


def draw_goal_markers(
    draw: ImageDraw.ImageDraw,
    *,
    events: list[MomentumEvent],
    x_for_second,
    baseline_y: float,
    left_limit: float,
    right_limit: float,
    plot_top: float,
    plot_bottom: float,
    positive_color: tuple[int, int, int],
    negative_color: tuple[int, int, int],
    text_color: tuple[int, int, int],
    font: ImageFont.ImageFont,
    show_scorer: bool,
    scale: int,
) -> None:
    goal_events = [event for event in events if event.event_type in {"Goals", "Goal"}]
    puck_radius = max(3, int(4 * scale))
    occupied_label_boxes: list[tuple[float, float, float, float]] = []

    for event in goal_events:
        x = x_for_second(event.seconds)
        if event.side == "lulea":
            end_y = plot_top + 8 * scale
            marker_color = positive_color
        else:
            end_y = plot_bottom - 8 * scale
            marker_color = negative_color

        draw.line([(x, baseline_y), (x, end_y)], fill=rgba(marker_color, 150), width=max(1, scale))
        draw.ellipse(
            [
                x - puck_radius,
                end_y - puck_radius,
                x + puck_radius,
                end_y + puck_radius,
            ],
            fill=rgba((8, 10, 14), 238),
            outline=rgba((255, 255, 255), 210),
            width=max(1, scale),
        )
        if show_scorer and clean_text(event.scorer):
            label = goal_scorer_label(event.scorer)
            if label:
                placement = place_goal_scorer_label(
                    draw=draw,
                    label=label,
                    x=x,
                    y=end_y,
                    side=event.side,
                    font=font,
                    occupied_boxes=occupied_label_boxes,
                    left_limit=left_limit,
                    right_limit=right_limit,
                    scale=scale,
                )
                occupied_label_boxes.append(placement["box"])
                draw_goal_scorer_label(
                    draw,
                    label=label,
                    text_x=placement["text_x"],
                    text_y=placement["text_y"],
                    text_color=text_color,
                    font=font,
                    scale=scale,
                )


def place_goal_scorer_label(
    draw: ImageDraw.ImageDraw,
    *,
    label: str,
    x: float,
    y: float,
    side: str,
    font: ImageFont.ImageFont,
    occupied_boxes: list[tuple[float, float, float, float]],
    left_limit: float,
    right_limit: float,
    scale: int,
) -> dict[str, float | tuple[float, float, float, float]]:
    bbox = draw.textbbox((0, 0), label, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    lane_gap = max(3 * scale, int(text_height * 0.22))
    padding = 5 * scale
    candidates: list[dict[str, float | tuple[float, float, float, float]]] = []

    for lane in range(0, 8):
        text_x = x - text_width / 2
        text_x = max(left_limit, min(right_limit - text_width, text_x))
        if side == "lulea":
            text_y = y - text_height - 11 * scale - lane * (text_height + lane_gap)
        else:
            text_y = y + 10 * scale + lane * (text_height + lane_gap)

        box = (text_x, text_y, text_x + text_width, text_y + text_height)
        candidate = {"text_x": text_x, "text_y": text_y, "box": box}
        candidates.append(candidate)
        if not any(rects_overlap(box, occupied, padding=padding) for occupied in occupied_boxes):
            return candidate

    best = min(
        candidates,
        key=lambda candidate: total_overlap_area(candidate["box"], occupied_boxes, padding=padding),  # type: ignore[arg-type]
    )
    return best


def draw_goal_scorer_label(
    draw: ImageDraw.ImageDraw,
    *,
    label: str,
    text_x: float,
    text_y: float,
    text_color: tuple[int, int, int],
    font: ImageFont.ImageFont,
    scale: int,
) -> None:

    shadow_offset = max(1, scale)
    draw.text(
        (text_x + shadow_offset, text_y + shadow_offset),
        label,
        fill=rgba((0, 0, 0), 190),
        font=font,
    )
    draw.text((text_x, text_y), label, fill=rgba(text_color, 235), font=font)


def rects_overlap(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
    *,
    padding: float,
) -> bool:
    return not (
        first[2] + padding <= second[0]
        or first[0] >= second[2] + padding
        or first[3] + padding <= second[1]
        or first[1] >= second[3] + padding
    )


def total_overlap_area(
    box: tuple[float, float, float, float],
    occupied_boxes: list[tuple[float, float, float, float]],
    *,
    padding: float,
) -> float:
    total = 0.0
    expanded = (box[0] - padding, box[1] - padding, box[2] + padding, box[3] + padding)
    for occupied in occupied_boxes:
        overlap_width = max(0.0, min(expanded[2], occupied[2]) - max(expanded[0], occupied[0]))
        overlap_height = max(0.0, min(expanded[3], occupied[3]) - max(expanded[1], occupied[1]))
        total += overlap_width * overlap_height
    return total


def goal_scorer_label(full_name: object) -> str:
    name = clean_text(full_name)
    if not name:
        return ""
    if " " not in name:
        return name
    return name.rsplit(" ", 1)[0].strip() or name


def load_goal_font(
    size: int,
    *,
    font_path: str = "",
    font_url: str = PROHIBITION_FONT_URL,
) -> ImageFont.ImageFont:
    resolved = resolve_goal_font_path(font_path=font_path, font_url=font_url)
    if resolved is not None:
        try:
            return ImageFont.truetype(str(resolved), size=max(6, int(size)))
        except OSError:
            pass
    return ImageFont.load_default()


def resolve_goal_font_path(*, font_path: str = "", font_url: str = PROHIBITION_FONT_URL) -> Path | None:
    if clean_text(font_path):
        custom_path = Path(font_path).expanduser()
        if custom_path.exists():
            return custom_path

    if PROHIBITION_FONT_PATH.exists():
        return PROHIBITION_FONT_PATH

    if not clean_text(font_url):
        return None

    try:
        FONT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(font_url, timeout=5) as response:
            PROHIBITION_FONT_PATH.write_bytes(response.read())
        return PROHIBITION_FONT_PATH
    except (OSError, TimeoutError, urllib.error.URLError):
        return None


def draw_signed_momentum_line(
    draw: ImageDraw.ImageDraw,
    *,
    timeline: list[tuple[int, float]],
    x_for_minute,
    y_for_score,
    positive_color: tuple[int, int, int],
    negative_color: tuple[int, int, int],
    width: int,
) -> None:
    for index in range(1, len(timeline)):
        previous_minute, previous_score = timeline[index - 1]
        current_minute, current_score = timeline[index]
        previous_point = (x_for_minute(previous_minute), y_for_score(previous_score))
        current_point = (x_for_minute(current_minute), y_for_score(current_score))

        if math.isclose(previous_score, 0.0) and math.isclose(current_score, 0.0):
            continue
        if previous_score >= 0 and current_score >= 0:
            draw.line([previous_point, current_point], fill=rgba(positive_color, 224), width=width)
        elif previous_score <= 0 and current_score <= 0:
            draw.line([previous_point, current_point], fill=rgba(negative_color, 224), width=width)
        else:
            denominator = abs(previous_score) + abs(current_score)
            if denominator <= 0:
                crossing_ratio = 0.5
            else:
                crossing_ratio = abs(previous_score) / denominator

            crossing_minute = previous_minute + (current_minute - previous_minute) * crossing_ratio
            crossing_point = (x_for_minute(crossing_minute), y_for_score(0.0))
            first_color = positive_color if previous_score > 0 else negative_color
            second_color = positive_color if current_score > 0 else negative_color
            draw.line([previous_point, crossing_point], fill=rgba(first_color, 224), width=width)
            draw.line([crossing_point, current_point], fill=rgba(second_color, 224), width=width)


def draw_labels(
    draw: ImageDraw.ImageDraw,
    *,
    left: float,
    right: float,
    top: float,
    bottom: float,
    baseline_y: float,
    text_color: tuple[int, int, int],
    positive_label: str,
    negative_label: str,
    scale: int,
) -> None:
    font = ImageFont.load_default()
    fill = rgba(text_color, 185)
    draw.text((left, top - 18 * scale), f"{positive_label} momentum", fill=fill, font=font)
    draw.text((left, bottom + 5 * scale), f"{negative_label} momentum", fill=fill, font=font)
    draw.text((right - 46 * scale, baseline_y + 4 * scale), "0", fill=fill, font=font)


def parse_color(value: str) -> tuple[int, int, int]:
    text = clean_text(value).lstrip("#")
    if len(text) == 3:
        text = "".join(char * 2 for char in text)
    if len(text) != 6:
        return (255, 255, 255)
    try:
        return tuple(int(text[index : index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        return (255, 255, 255)


def rgba(color: tuple[int, int, int], alpha: int) -> tuple[int, int, int, int]:
    return (color[0], color[1], color[2], max(0, min(255, alpha)))


def clean_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip().replace("\ufeff", "")


def format_number(value: float) -> str:
    if math.isclose(value, round(value)):
        return str(int(round(value)))
    return f"{value:.3f}".rstrip("0").rstrip(".")


if __name__ == "__main__":
    main()
