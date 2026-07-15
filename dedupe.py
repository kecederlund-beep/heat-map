"""Shot-event deduplication and filtering."""

from __future__ import annotations

import re
from typing import Iterable

import pandas as pd


EVENT_PRIORITY: dict[str, int] = {
    "Goals": 1,
    "Shots on goal": 2,
    "Missed shots": 3,
    "Blocked shots": 4,
    "Power play shots": 5,
    "Short-handed shots": 6,
    "Shots": 7,
}

ACTION_ALIASES: dict[str, str] = {
    "goal": "Goals",
    "goals": "Goals",
    "shot on goal": "Shots on goal",
    "shots on goal": "Shots on goal",
    "sog": "Shots on goal",
    "missed shot": "Missed shots",
    "missed shots": "Missed shots",
    "blocked shot": "Blocked shots",
    "blocked shots": "Blocked shots",
    "power play shot": "Power play shots",
    "power play shots": "Power play shots",
    "powerplay shot": "Power play shots",
    "powerplay shots": "Power play shots",
    "pp shot": "Power play shots",
    "pp shots": "Power play shots",
    "short handed shot": "Short-handed shots",
    "short handed shots": "Short-handed shots",
    "short-handed shot": "Short-handed shots",
    "short-handed shots": "Short-handed shots",
    "shorthanded shot": "Short-handed shots",
    "shorthanded shots": "Short-handed shots",
    "sh shot": "Short-handed shots",
    "sh shots": "Short-handed shots",
    "shot": "Shots",
    "shots": "Shots",
}

SHOT_ACTIONS = set(EVENT_PRIORITY)


def canonical_action(action: object) -> str | None:
    """Map raw action labels to the supported shot taxonomy."""

    if action is None or pd.isna(action):
        return None
    cleaned = str(action).strip().casefold()
    cleaned = re.sub(r"[_/\\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return ACTION_ALIASES.get(cleaned)


def dedupe_shots(events: pd.DataFrame, *, coordinate_precision: int = 2) -> pd.DataFrame:
    """Collapse duplicate shot rows into one clean row per shot.

    Duplicate identity follows the requested rule:
    same start/end, same position, same player, same team. When several rows
    belong to one shot, the output row keeps the most specific event type by
    ``EVENT_PRIORITY``.

    Strength state is preserved separately. For example, a goal that also has a
    ``Power play shots`` row becomes ``event_type == "Goals"`` and
    ``strength_state == "powerplay"``.
    """

    if events.empty:
        return _empty_shots_frame(events)

    shots = events.copy()
    shots["event_type"] = shots["action"].map(canonical_action)
    shots = shots.loc[shots["event_type"].isin(SHOT_ACTIONS)].copy()
    if shots.empty:
        return _empty_shots_frame(events)

    shots["_priority"] = shots["event_type"].map(EVENT_PRIORITY)
    shots["_start_key"] = pd.to_numeric(shots["start"], errors="coerce").round(3)
    shots["_end_key"] = pd.to_numeric(shots["end"], errors="coerce").round(3)
    shots["_pos_x_key"] = pd.to_numeric(shots["pos_x"], errors="coerce").round(coordinate_precision)
    shots["_pos_y_key"] = pd.to_numeric(shots["pos_y"], errors="coerce").round(coordinate_precision)
    shots["_player_key"] = shots["player"].astype("string").fillna("").str.strip().str.casefold()
    shots["_team_key"] = shots["team"].astype("string").fillna("").str.strip().str.casefold()

    key_columns = ["_start_key", "_end_key", "_pos_x_key", "_pos_y_key", "_player_key", "_team_key"]
    clean_rows: list[pd.Series] = []
    for _, group in shots.groupby(key_columns, sort=False, dropna=False):
        ordered_group = group.sort_values(["_priority", "ID"], kind="mergesort")
        chosen = ordered_group.iloc[0].copy()
        actions = ordered_unique_by_priority(group["event_type"])

        chosen["event_type"] = actions[0]
        chosen["action"] = actions[0]
        chosen["raw_actions"] = " + ".join(actions)
        chosen["dedupe_rows"] = int(len(group))
        chosen["is_goal"] = "Goals" in actions
        chosen["is_powerplay"] = "Power play shots" in actions
        chosen["is_shorthanded"] = "Short-handed shots" in actions
        chosen["strength_state"] = _strength_state(actions)
        clean_rows.append(chosen)

    clean = pd.DataFrame(clean_rows).reset_index(drop=True)
    helper_columns = [column for column in clean.columns if column.startswith("_")]
    clean = clean.drop(columns=helper_columns, errors="ignore")

    preferred_order = [
        "ID",
        "start",
        "end",
        "duration",
        "pos_x",
        "pos_y",
        "player",
        "team",
        "action",
        "event_type",
        "raw_actions",
        "dedupe_rows",
        "is_goal",
        "is_powerplay",
        "is_shorthanded",
        "strength_state",
        "half",
    ]
    existing_preferred = [column for column in preferred_order if column in clean.columns]
    remaining = [column for column in clean.columns if column not in existing_preferred]
    return clean[existing_preferred + remaining]


def filter_shots(
    shots: pd.DataFrame,
    *,
    team: str | None = None,
    player: str | None = None,
    strength: str = "all",
) -> pd.DataFrame:
    """Filter clean shots by team, player, and strength state."""

    if shots.empty:
        return shots.copy()

    filtered = shots.copy()
    mask = pd.Series(True, index=filtered.index)

    if team:
        mask &= filtered["team"].astype("string").fillna("").str.casefold() == team.strip().casefold()

    if player:
        mask &= filtered["player"].astype("string").fillna("").str.casefold() == player.strip().casefold()

    strength_key = (strength or "all").strip().casefold().replace("-", "_").replace(" ", "_")
    if strength_key in {"pp", "powerplay", "power_play"}:
        mask &= _bool_column(filtered, "is_powerplay")
    elif strength_key in {"sh", "shorthanded", "short_handed", "short-handed"}:
        mask &= _bool_column(filtered, "is_shorthanded")
    elif strength_key in {"even", "even_strength", "ev"}:
        strength_state = filtered.get("strength_state", pd.Series("", index=filtered.index))
        mask &= strength_state.astype("string") == "even_strength"
    elif strength_key not in {"all", ""}:
        raise ValueError("strength must be one of: all, powerplay, shorthanded, even_strength")

    return filtered.loc[mask].copy()


def ordered_unique_by_priority(actions: Iterable[str]) -> list[str]:
    unique = sorted(set(actions), key=lambda action: EVENT_PRIORITY.get(action, 999))
    return unique


def _strength_state(actions: Iterable[str]) -> str:
    action_set = set(actions)
    has_powerplay = "Power play shots" in action_set
    has_shorthanded = "Short-handed shots" in action_set
    if has_powerplay and has_shorthanded:
        return "mixed_special_teams"
    if has_powerplay:
        return "powerplay"
    if has_shorthanded:
        return "shorthanded"
    return "even_strength"


def _bool_column(frame: pd.DataFrame, column: str) -> pd.Series:
    if column not in frame.columns:
        return pd.Series(False, index=frame.index)
    return frame[column].fillna(False).astype(bool)


def _empty_shots_frame(events: pd.DataFrame) -> pd.DataFrame:
    columns = list(events.columns)
    for column in (
        "event_type",
        "raw_actions",
        "dedupe_rows",
        "is_goal",
        "is_powerplay",
        "is_shorthanded",
        "strength_state",
    ):
        if column not in columns:
            columns.append(column)
    return pd.DataFrame(columns=columns)
