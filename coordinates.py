"""Coordinate calibration and projection helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from rink_config import DEFAULT_RINK_CONFIG, RinkConfig


InputSpace = Literal["rink", "source"]


@dataclass(frozen=True)
class RinkLayout:
    scale: float
    rink_left: float
    rink_top: float
    rink_pixel_width: float
    rink_pixel_height: float

    @property
    def rink_right(self) -> float:
        return self.rink_left + self.rink_pixel_width

    @property
    def rink_bottom(self) -> float:
        return self.rink_top + self.rink_pixel_height


def build_layout(config: RinkConfig | None = None) -> RinkLayout:
    """Calculate uniform scale and centered rink placement in image pixels."""

    cfg = config or DEFAULT_RINK_CONFIG
    drawable_width = max(1.0, cfg.image_width - 2 * cfg.margin)
    drawable_height = max(1.0, cfg.image_height - 2 * cfg.margin)
    scale = min(drawable_width / cfg.rink_length, drawable_height / cfg.rink_width)
    rink_pixel_width = cfg.rink_length * scale
    rink_pixel_height = cfg.rink_width * scale
    rink_left = (cfg.image_width - rink_pixel_width) / 2
    rink_top = (cfg.image_height - rink_pixel_height) / 2
    return RinkLayout(
        scale=scale,
        rink_left=rink_left,
        rink_top=rink_top,
        rink_pixel_width=rink_pixel_width,
        rink_pixel_height=rink_pixel_height,
    )


def rink_to_image(
    x: object,
    y: object,
    config: RinkConfig | None = None,
    *,
    input_space: InputSpace = "rink",
) -> tuple[object, object]:
    """Map rink/source coordinates to image-pixel coordinates.

    This is the single projection function used by shots, heatmaps, rink lines,
    goals, faceoff circles, debug grids, and labels.
    """

    cfg = config or DEFAULT_RINK_CONFIG
    scalar_input = np.isscalar(x) and np.isscalar(y)
    x_values = np.asarray(x, dtype=float)
    y_values = np.asarray(y, dtype=float)

    if input_space == "source":
        rink_x, rink_y = source_to_rink(x_values, y_values, cfg)
    elif input_space == "rink":
        rink_x, rink_y = x_values, y_values
    else:
        raise ValueError("input_space must be 'rink' or 'source'")

    layout = build_layout(cfg)
    image_x = layout.rink_left + rink_x * layout.scale
    image_y = layout.rink_top + (cfg.rink_width - rink_y) * layout.scale

    if scalar_input:
        return float(image_x), float(image_y)
    return image_x, image_y


def source_to_rink(x: object, y: object, config: RinkConfig | None = None) -> tuple[object, object]:
    """Calibrate raw CSV coordinates into canonical rink coordinates."""

    cfg = config or DEFAULT_RINK_CONFIG
    x_values = np.asarray(x, dtype=float)
    y_values = np.asarray(y, dtype=float)

    x_span = cfg.coord_x_max - cfg.coord_x_min
    y_span = cfg.coord_y_max - cfg.coord_y_min
    if x_span == 0 or y_span == 0:
        raise ValueError("Coordinate calibration spans must be non-zero")

    normalized_x = (x_values - cfg.coord_x_min) / x_span
    normalized_y = (y_values - cfg.coord_y_min) / y_span
    if cfg.flip_x:
        normalized_x = 1 - normalized_x
    if cfg.flip_y:
        normalized_y = 1 - normalized_y

    return normalized_x * cfg.rink_length, normalized_y * cfg.rink_width


def add_coordinate_columns(frame, config: RinkConfig | None = None):
    """Add ``rink_x``/``rink_y`` and ``image_x``/``image_y`` columns."""

    cfg = config or DEFAULT_RINK_CONFIG
    result = frame.copy()
    rink_x, rink_y = source_to_rink(result["pos_x"], result["pos_y"], cfg)
    result["rink_x"] = rink_x
    result["rink_y"] = rink_y
    image_x, image_y = rink_to_image(result["rink_x"], result["rink_y"], cfg)
    result["image_x"] = image_x
    result["image_y"] = image_y
    return result
