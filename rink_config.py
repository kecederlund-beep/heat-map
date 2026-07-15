"""Central rink, calibration, and style configuration."""

from __future__ import annotations

from dataclasses import dataclass, field, replace


RINK_LENGTH = 60.0
RINK_WIDTH = 30.0
IMAGE_WIDTH = 1200
IMAGE_HEIGHT = 800
MARGIN = 60

COORD_X_MIN = 0.0
COORD_X_MAX = 60.0
COORD_Y_MIN = 0.0
COORD_Y_MAX = 30.0
FLIP_X = False
FLIP_Y = False
NORMALIZE_ATTACK_DIRECTION = True

BLUE_LINE_DISTANCE_FROM_END = 22.86
GOAL_LINE_DISTANCE_FROM_END = 4.0
OFFENSIVE_FACEOFF_DISTANCE_FROM_GOAL_LINE = 6.0
FACEOFF_DISTANCE_FROM_SIDE_BOARDS = 7.0


@dataclass(frozen=True)
class RinkStyle:
    background_color: str = "#edf7ff"
    boards_color: str = "#6b7280"
    rink_line_color: str = "#7f8792"
    red_line_color: str = "#dc2626"
    blue_line_color: str = "#2563eb"
    crease_color: str = "#38bdf8"
    debug_grid_color: str = "#94a3b8"
    debug_axis_color: str = "#111827"


@dataclass(frozen=True)
class RinkConfig:
    """Configuration shared by every renderer.

    Raw CSV coordinates are first calibrated from ``COORD_*`` bounds into rink
    coordinates, then rink coordinates are projected to image coordinates with
    one uniform scale. That keeps all rink graphics and shot locations in the
    same coordinate system.
    """

    rink_length: float = RINK_LENGTH
    rink_width: float = RINK_WIDTH
    image_width: int = IMAGE_WIDTH
    image_height: int = IMAGE_HEIGHT
    margin: int = MARGIN
    coord_x_min: float = COORD_X_MIN
    coord_x_max: float = COORD_X_MAX
    coord_y_min: float = COORD_Y_MIN
    coord_y_max: float = COORD_Y_MAX
    flip_x: bool = FLIP_X
    flip_y: bool = FLIP_Y
    normalize_attack_direction: bool = NORMALIZE_ATTACK_DIRECTION
    target_attack_direction: str = "right"
    dpi: int = 100

    red_line_x: float | None = None
    blue_line_left_x: float | None = None
    blue_line_right_x: float | None = None
    goal_line_left_x: float | None = None
    goal_line_right_x: float | None = None
    goal_width: float = 3.0
    goal_depth: float = 1.4
    crease_radius: float = 2.2
    corner_radius: float = 2.4
    faceoff_circle_radius: float = 4.5
    faceoff_dot_radius: float = 0.35
    center_dot_radius: float = 0.45
    hash_mark_width: float = 1.8
    hash_mark_y_offset: float = 2.3
    zone_faceoff_x_offset: float = OFFENSIVE_FACEOFF_DISTANCE_FROM_GOAL_LINE
    neutral_faceoff_x_offset: float = 8.0
    faceoff_y_offset: float = FACEOFF_DISTANCE_FROM_SIDE_BOARDS
    style: RinkStyle = field(default_factory=RinkStyle)

    @property
    def center_x(self) -> float:
        return self.rink_length / 2

    @property
    def center_y(self) -> float:
        return self.rink_width / 2

    @property
    def red_x(self) -> float:
        return self.red_line_x if self.red_line_x is not None else self.center_x

    @property
    def blue_left_x(self) -> float:
        return self.blue_line_left_x if self.blue_line_left_x is not None else BLUE_LINE_DISTANCE_FROM_END

    @property
    def blue_right_x(self) -> float:
        return self.blue_line_right_x if self.blue_line_right_x is not None else self.rink_length - BLUE_LINE_DISTANCE_FROM_END

    @property
    def goal_left_x(self) -> float:
        return self.goal_line_left_x if self.goal_line_left_x is not None else GOAL_LINE_DISTANCE_FROM_END

    @property
    def goal_right_x(self) -> float:
        return self.goal_line_right_x if self.goal_line_right_x is not None else self.rink_length - GOAL_LINE_DISTANCE_FROM_END

    @property
    def zone_faceoff_left_x(self) -> float:
        return self.goal_left_x + self.zone_faceoff_x_offset

    @property
    def zone_faceoff_right_x(self) -> float:
        return self.goal_right_x - self.zone_faceoff_x_offset

    @property
    def neutral_faceoff_left_x(self) -> float:
        return self.red_x - self.neutral_faceoff_x_offset

    @property
    def neutral_faceoff_right_x(self) -> float:
        return self.red_x + self.neutral_faceoff_x_offset

    @property
    def lower_faceoff_y(self) -> float:
        return self.faceoff_y_offset

    @property
    def upper_faceoff_y(self) -> float:
        return self.rink_width - self.faceoff_y_offset


DEFAULT_RINK_CONFIG = RinkConfig()


SHOT_STYLES: dict[str, dict[str, object]] = {
    "Goals": {"marker": "*", "color": "#facc15", "edgecolor": "#991b1b", "size": 230, "linewidth": 1.4, "zorder": 9},
    "Shots on goal": {"marker": "o", "color": "#2563eb", "edgecolor": "white", "size": 74, "linewidth": 0.8, "zorder": 6},
    "Missed shots": {"marker": "X", "color": "#f97316", "edgecolor": "white", "size": 86, "linewidth": 0.8, "zorder": 5},
    "Blocked shots": {"marker": "s", "color": "#64748b", "edgecolor": "white", "size": 70, "linewidth": 0.8, "zorder": 5},
    "Power play shots": {"marker": "D", "color": "#a855f7", "edgecolor": "white", "size": 80, "linewidth": 0.8, "zorder": 5},
    "Short-handed shots": {"marker": "^", "color": "#10b981", "edgecolor": "white", "size": 90, "linewidth": 0.8, "zorder": 5},
    "Shots": {"marker": ".", "color": "#111827", "edgecolor": "#111827", "size": 70, "linewidth": 0.4, "zorder": 4},
}


def with_updates(config: RinkConfig | None = None, **updates: object) -> RinkConfig:
    """Return a config copy with selected fields changed."""

    return replace(config or DEFAULT_RINK_CONFIG, **updates)
