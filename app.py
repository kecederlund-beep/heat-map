"""Streamlit MVP for local hockey shotplot/heatmap generation."""

from __future__ import annotations

import os
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

_CACHE_DIR = Path(__file__).resolve().parent / ".cache"
(_CACHE_DIR / "matplotlib").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_CACHE_DIR / "matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(_CACHE_DIR))
os.environ.setdefault("MPLBACKEND", "Agg")

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from dedupe import EVENT_PRIORITY, dedupe_shots
from parser import infer_teams, read_events, read_events_buffer
from render_heatmap import HEATMAP_CMAPS, HEATMAP_PRESETS, render_heatmap
from render_momentum import DEFAULT_LULEA_TEAM, is_lulea_team, render_momentum_from_shots
from render_shotmap import render_shotmap
from render_utils import figure_to_png_bytes
from rink import prepare_shots_for_rendering
from rink_config import DEFAULT_RINK_CONFIG, RinkConfig


EVENT_OPTIONS = list(EVENT_PRIORITY.keys())
COLOR_MODE_OPTIONS = {
    "Hemma": "home",
    "Borta/inverterad": "away",
    "Egen": "custom",
}


def main() -> None:
    st.set_page_config(page_title="Hockey Shotplot Generator", layout="wide")
    st.title("Hockey shotplot / heatmap")

    uploaded = st.file_uploader("Dra in CSV- eller XLSX-fil", type=["csv", "xlsx"])
    if uploaded is None:
        st.info("Ladda upp en CSV/XLSX med kolumnerna ID, start, end, duration, pos_x, pos_y, player, team, action, half.")
        return

    try:
        events = _read_uploaded_events(uploaded.getvalue(), uploaded.name)
        clean_shots = dedupe_shots(events)
    except Exception as exc:  # noqa: BLE001 - Streamlit should show CSV problems plainly.
        st.error(f"Kunde inte läsa CSV: {exc}")
        return

    teams = _ordered_values(clean_shots["team"])
    players = _ordered_values(clean_shots["player"])
    inferred_home, inferred_away = infer_teams(clean_shots)

    cfg, controls = _sidebar_controls(teams, players, inferred_home, inferred_away)
    prepared = prepare_shots_for_rendering(
        clean_shots,
        cfg,
        left_goal_team=controls["left_goal_team"],
        right_goal_team=controls["right_goal_team"],
        normalize_attack_direction=controls["normalize_attack_direction"],
    )

    filtered = _preview_filtered(prepared, controls)
    left, right = st.columns([0.72, 0.28], gap="large")
    with left:
        if controls["plot_type"] == "momentum":
            png, momentum_data = _render_momentum_outputs(clean_shots, cfg, controls)
        else:
            png = _render_png(
                controls["plot_type"],
                prepared,
                cfg,
                controls,
                show_rink_lines=controls["show_rink_lines"],
                show_ice=controls["show_ice"],
                debug=controls["debug"],
            )
            momentum_data = None
        st.image(png, use_container_width=True)

    with right:
        st.metric("Raw events", f"{len(events):,}".replace(",", " "))
        st.metric("Deduped shots", f"{len(clean_shots):,}".replace(",", " "))
        st.metric("Preview shots", f"{len(filtered):,}".replace(",", " "))
        st.download_button(
            "Ladda ner aktuell vy",
            png,
            file_name=f"{controls['plot_type']}_preview.png",
            mime="image/png",
            use_container_width=True,
        )

        st.download_button(
            "Ladda ner clean_shots.csv",
            clean_shots.to_csv(index=False).encode("utf-8"),
            file_name="clean_shots.csv",
            mime="text/csv",
            use_container_width=True,
        )

        if momentum_data is not None:
            st.download_button(
                "Ladda ner momentum_data.csv",
                momentum_data,
                file_name="momentum_data.csv",
                mime="text/csv",
                use_container_width=True,
            )

        zip_bytes = _render_all_variants(prepared, cfg, controls)
        st.download_button(
            "Ladda ner PNG-varianter",
            zip_bytes,
            file_name="hockey_shot_exports.zip",
            mime="application/zip",
            use_container_width=True,
        )

        heat_layer_png = _render_png(
            "heatmap",
            prepared,
            cfg,
            {**controls, "transparent": True},
            show_rink_lines=False,
            show_ice=False,
            debug=False,
        )
        st.download_button(
            "Ladda ner endast heat-layer",
            heat_layer_png,
            file_name="heat_layer_only.png",
            mime="image/png",
            use_container_width=True,
        )

    if controls["debug"]:
        st.subheader("Kalibreringsdata")
        columns = [
            "team",
            "player",
            "action",
            "half",
            "pos_x_original",
            "pos_y_original",
            "pos_x_norm",
            "pos_y_norm",
            "was_flipped",
            "is_goal",
        ]
        st.dataframe(_debug_frame(filtered, columns), use_container_width=True, hide_index=True)


def _sidebar_controls(
    teams: list[str],
    players: list[str],
    inferred_home: str | None,
    inferred_away: str | None,
) -> tuple[RinkConfig, dict[str, object]]:
    st.sidebar.header("Render")
    plot_type = st.sidebar.radio("Vy", ["shotplot", "heatmap", "momentum"], horizontal=True)
    team_choice = st.sidebar.selectbox("Lag", ["Alla"] + teams)
    player_choice = st.sidebar.selectbox("Spelare", ["Alla"] + players)
    event_types = st.sidebar.multiselect("Eventtyper", EVENT_OPTIONS, default=EVENT_OPTIONS)

    show_rink_lines = st.sidebar.checkbox("Visa rinklinjer", value=True)
    show_ice = st.sidebar.checkbox("Visa isbakgrund", value=False)
    show_shot_points = st.sidebar.checkbox("Visa skottpunkter", value=True)
    show_heatmap_layer = st.sidebar.checkbox("Visa heatmap", value=True)
    transparent = st.sidebar.checkbox("Transparent bakgrund vid export", value=True)
    show_legend = st.sidebar.checkbox("Visa labels/legend", value=True)
    debug = st.sidebar.checkbox("Kalibreringsläge", value=False)

    st.sidebar.header("Målmarkörer")
    show_goal_markers = st.sidebar.checkbox("Visa målmarkörer", value=True)
    show_goal_scorer = st.sidebar.checkbox("Visa målskytt", value=False)
    show_goal_position = st.sidebar.checkbox("Visa målposition", value=False)
    goal_marker = st.sidebar.selectbox("Målmarkör", ["star", "circle_g", "ring", "puck"], index=0)
    goal_marker_size = st.sidebar.slider("Målikon storlek", 14, 24, 18, 1)
    goal_text_size = st.sidebar.slider("Måltext storlek", 22, 38, 30, 1)
    goal_text_color = st.sidebar.color_picker("Måltext färg", "#111827")
    goal_text_position = st.sidebar.selectbox("Måltext position", ["right", "left", "above", "below", "auto"], index=0)
    goal_last_name_only = st.sidebar.checkbox("Visa endast efternamn", value=True)

    st.sidebar.header("Heatmap")
    heatmap_preset = st.sidebar.selectbox(
        "Heatmap preset",
        list(HEATMAP_PRESETS),
        index=list(HEATMAP_PRESETS).index("social_media"),
    )
    preset = HEATMAP_PRESETS[heatmap_preset]
    heatmap_opacity = st.sidebar.slider("Heatmap opacity", 0.05, 1.0, float(preset.opacity), 0.05)
    heatmap_sigma = st.sidebar.slider("Blur radius / gaussian sigma", 0.5, 12.0, float(preset.sigma), 0.1)
    heatmap_gamma = st.sidebar.slider("Gamma / intensity curve", 0.25, 2.5, float(preset.gamma), 0.05)
    heatmap_hotspot_boost = st.sidebar.slider("Hotspot boost", 0.5, 4.0, float(preset.hotspot_boost), 0.05)
    heatmap_blur_falloff = st.sidebar.slider("Blur falloff", 0.3, 3.0, float(preset.blur_falloff), 0.05)
    heatmap_cmap_preset = st.sidebar.selectbox(
        "Color map preset",
        list(HEATMAP_CMAPS),
        index=list(HEATMAP_CMAPS).index(preset.cmap_preset),
    )

    st.sidebar.header("Momentum")
    default_lulea_team = _default_lulea_team(teams)
    momentum_lulea_team = st.sidebar.text_input("Luleå/positivt lag", value=default_lulea_team)
    opponent_options = ["Auto"] + teams
    default_opponent = _default_opponent_team(teams, momentum_lulea_team)
    opponent_index = opponent_options.index(default_opponent) if default_opponent in opponent_options else 0
    momentum_opponent_choice = st.sidebar.selectbox("Motståndare/färg", opponent_options, index=opponent_index)

    lulea_mode_label = st.sidebar.selectbox("Luleå momentum färgläge", list(COLOR_MODE_OPTIONS), index=0)
    if COLOR_MODE_OPTIONS[lulea_mode_label] == "custom":
        momentum_lulea_color = st.sidebar.color_picker("Luleå momentum färg", "#e30613")
    else:
        momentum_lulea_color = None

    opponent_mode_label = st.sidebar.selectbox("Motståndare momentum färgläge", list(COLOR_MODE_OPTIONS), index=1)
    if COLOR_MODE_OPTIONS[opponent_mode_label] == "custom":
        momentum_opponent_color = st.sidebar.color_picker("Motståndare momentum färg", "#7c3aed")
    else:
        momentum_opponent_color = None

    momentum_show_goal_scorer = st.sidebar.checkbox("Visa målskytt i momentum", value=True)
    momentum_goal_text_size = st.sidebar.slider("Målskytt storlek momentum", 12, 48, 22, 1)
    momentum_goal_text_color = st.sidebar.color_picker("Målskytt färg momentum", "#ffffff")
    momentum_use_smoothing = st.sidebar.checkbox("Rullande medelvärde momentum", value=False)
    if momentum_use_smoothing:
        momentum_smooth_minutes = st.sidebar.slider("Medelvärde minuter", 2, 10, 3, 1)
    else:
        momentum_smooth_minutes = 1

    with st.sidebar.expander("Momentum layout", expanded=False):
        momentum_window_seconds = st.number_input("Trailing window sekunder", min_value=60, max_value=900, value=240, step=30)
        momentum_graph_left_ratio = st.slider("Graf vänster %", 0.0, 0.5, 0.08, 0.01)
        momentum_graph_top_ratio = st.slider("Graf topp %", 0.0, 0.95, 0.68, 0.01)
        momentum_graph_width_ratio = st.slider("Graf bredd %", 0.2, 1.0, 0.84, 0.01)
        momentum_graph_height_ratio = st.slider("Graf höjd %", 0.05, 0.6, 0.22, 0.01)
        momentum_baseline_color = st.color_picker("Baseline/grid färg", "#ffffff")
        momentum_show_labels = st.checkbox("Visa momentum-labels", value=False)

    st.sidebar.header("Exportstorlek")
    size_choice = st.sidebar.selectbox("Storlek", ["1200x800", "1200x1200", "Egen"])
    if size_choice == "1200x800":
        image_width, image_height = 1200, 800
    elif size_choice == "1200x1200":
        image_width, image_height = 1200, 1200
    else:
        image_width = st.sidebar.number_input("Bildbredd", min_value=300, max_value=4000, value=1200, step=50)
        image_height = st.sidebar.number_input("Bildhöjd", min_value=300, max_value=4000, value=800, step=50)

    with st.sidebar.expander("Rink och koordinatkalibrering", expanded=True):
        rink_length = st.number_input("RINK_LENGTH", value=float(DEFAULT_RINK_CONFIG.rink_length), step=1.0)
        rink_width = st.number_input("RINK_WIDTH", value=float(DEFAULT_RINK_CONFIG.rink_width), step=1.0)
        margin = st.number_input("MARGIN", min_value=0, max_value=400, value=int(DEFAULT_RINK_CONFIG.margin), step=5)
        coord_x_min = st.number_input("COORD_X_MIN", value=float(DEFAULT_RINK_CONFIG.coord_x_min), step=1.0)
        coord_x_max = st.number_input("COORD_X_MAX", value=float(DEFAULT_RINK_CONFIG.coord_x_max), step=1.0)
        coord_y_min = st.number_input("COORD_Y_MIN", value=float(DEFAULT_RINK_CONFIG.coord_y_min), step=1.0)
        coord_y_max = st.number_input("COORD_Y_MAX", value=float(DEFAULT_RINK_CONFIG.coord_y_max), step=1.0)
        flip_x = st.checkbox("FLIP_X", value=DEFAULT_RINK_CONFIG.flip_x)
        flip_y = st.checkbox("FLIP_Y", value=DEFAULT_RINK_CONFIG.flip_y)

    with st.sidebar.expander("Riktningsnormalisering", expanded=True):
        normalize_attack_direction = st.checkbox(
            "Normalisera anfallsriktning",
            value=DEFAULT_RINK_CONFIG.normalize_attack_direction,
        )
        team_options = ["Ej valt"] + teams
        left_default = team_options.index(inferred_home) if inferred_home in team_options else 0
        away_candidate = inferred_away if inferred_away != inferred_home else None
        right_default = team_options.index(away_candidate) if away_candidate in team_options else 0
        left_goal_team = st.selectbox("Lag mot vänster mål", team_options, index=left_default)
        right_goal_team = st.selectbox("Lag mot höger mål", team_options, index=right_default)

    cfg = RinkConfig(
        rink_length=float(rink_length),
        rink_width=float(rink_width),
        image_width=int(image_width),
        image_height=int(image_height),
        margin=int(margin),
        coord_x_min=float(coord_x_min),
        coord_x_max=float(coord_x_max),
        coord_y_min=float(coord_y_min),
        coord_y_max=float(coord_y_max),
        flip_x=bool(flip_x),
        flip_y=bool(flip_y),
        normalize_attack_direction=bool(normalize_attack_direction),
    )

    controls = {
        "plot_type": plot_type,
        "team": None if team_choice == "Alla" else team_choice,
        "player": None if player_choice == "Alla" else player_choice,
        "event_types": event_types,
        "strength": "all",
        "show_rink_lines": show_rink_lines,
        "show_ice": show_ice,
        "show_shot_points": show_shot_points,
        "show_heatmap_layer": show_heatmap_layer,
        "transparent": transparent,
        "show_legend": show_legend,
        "debug": debug,
        "show_goal_markers": show_goal_markers,
        "show_goal_scorer": show_goal_scorer,
        "show_goal_position": show_goal_position,
        "goal_marker": goal_marker,
        "goal_marker_size": goal_marker_size,
        "goal_text_size": goal_text_size,
        "goal_text_color": goal_text_color,
        "goal_text_position": goal_text_position,
        "goal_last_name_only": goal_last_name_only,
        "heatmap_preset": heatmap_preset,
        "heatmap_opacity": heatmap_opacity,
        "heatmap_sigma": heatmap_sigma,
        "heatmap_gamma": heatmap_gamma,
        "heatmap_hotspot_boost": heatmap_hotspot_boost,
        "heatmap_blur_falloff": heatmap_blur_falloff,
        "heatmap_cmap_preset": heatmap_cmap_preset,
        "momentum_lulea_team": momentum_lulea_team,
        "momentum_opponent_team": None if momentum_opponent_choice == "Auto" else momentum_opponent_choice,
        "momentum_lulea_color_mode": COLOR_MODE_OPTIONS[lulea_mode_label],
        "momentum_opponent_color_mode": COLOR_MODE_OPTIONS[opponent_mode_label],
        "momentum_lulea_color": momentum_lulea_color,
        "momentum_opponent_color": momentum_opponent_color,
        "momentum_window_seconds": float(momentum_window_seconds),
        "momentum_graph_left_ratio": float(momentum_graph_left_ratio),
        "momentum_graph_top_ratio": float(momentum_graph_top_ratio),
        "momentum_graph_width_ratio": float(momentum_graph_width_ratio),
        "momentum_graph_height_ratio": float(momentum_graph_height_ratio),
        "momentum_baseline_color": momentum_baseline_color,
        "momentum_grid_color": momentum_baseline_color,
        "momentum_text_color": momentum_baseline_color,
        "momentum_show_labels": momentum_show_labels,
        "momentum_smooth_minutes": int(momentum_smooth_minutes),
        "momentum_show_goal_scorer": bool(momentum_show_goal_scorer),
        "momentum_goal_text_size": int(momentum_goal_text_size),
        "momentum_goal_text_color": momentum_goal_text_color,
        "normalize_attack_direction": normalize_attack_direction,
        "left_goal_team": None if left_goal_team == "Ej valt" else left_goal_team,
        "right_goal_team": None if right_goal_team == "Ej valt" else right_goal_team,
    }
    return cfg, controls


def _render_momentum_outputs(shots: pd.DataFrame, cfg: RinkConfig, controls: dict[str, object]) -> tuple[bytes, bytes]:
    with TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        graph_path = temp_path / "momentum_graph.png"
        data_path = temp_path / "momentum_data.csv"
        render_momentum_from_shots(
            shots,
            graph_path,
            data_path,
            image_width=cfg.image_width,
            image_height=cfg.image_height,
            graph_left=cfg.image_width * float(controls["momentum_graph_left_ratio"]),
            graph_top=cfg.image_height * float(controls["momentum_graph_top_ratio"]),
            graph_width=cfg.image_width * float(controls["momentum_graph_width_ratio"]),
            graph_height=cfg.image_height * float(controls["momentum_graph_height_ratio"]),
            window_seconds=float(controls["momentum_window_seconds"]),
            lulea_team=str(controls["momentum_lulea_team"]),
            opponent_team=controls["momentum_opponent_team"],
            lulea_color_mode=str(controls["momentum_lulea_color_mode"]),
            opponent_color_mode=str(controls["momentum_opponent_color_mode"]),
            lulea_color=controls["momentum_lulea_color"],
            opponent_color=controls["momentum_opponent_color"],
            baseline_color=str(controls["momentum_baseline_color"]),
            grid_color=str(controls["momentum_grid_color"]),
            text_color=str(controls["momentum_text_color"]),
            show_labels=bool(controls["momentum_show_labels"]),
            smooth_minutes=int(controls["momentum_smooth_minutes"]),
            show_goal_scorer=bool(controls["momentum_show_goal_scorer"]),
            goal_text_size=int(controls["momentum_goal_text_size"]),
            goal_text_color=str(controls["momentum_goal_text_color"]),
        )
        return graph_path.read_bytes(), data_path.read_bytes()


def _render_png(
    plot_type: str,
    shots: pd.DataFrame,
    cfg: RinkConfig,
    controls: dict[str, object],
    *,
    show_rink_lines: bool,
    show_ice: bool,
    debug: bool,
) -> bytes:
    common = {
        "config": cfg,
        "team": controls["team"],
        "player": controls["player"],
        "strength": controls["strength"],
        "event_types": controls["event_types"],
        "left_goal_team": controls["left_goal_team"],
        "right_goal_team": controls["right_goal_team"],
        "normalize_attack_direction": bool(controls["normalize_attack_direction"]),
        "show_rink_lines": show_rink_lines,
        "show_ice": show_ice,
        "transparent": bool(controls["transparent"]),
        "debug": debug,
        "close": False,
    }
    if plot_type == "shotplot":
        fig, _ = render_shotmap(
            shots,
            show_legend=bool(controls["show_legend"]),
            show_labels=bool(controls["show_legend"]) and debug,
            show_shots=bool(controls["show_shot_points"]),
            show_goal_markers=bool(controls["show_goal_markers"]),
            goal_marker=str(controls["goal_marker"]),
            goal_marker_size=float(controls["goal_marker_size"]),
            show_goal_scorer=bool(controls["show_goal_scorer"]),
            show_goal_position=bool(controls["show_goal_position"]),
            goal_text_size=float(controls["goal_text_size"]),
            goal_text_color=str(controls["goal_text_color"]),
            goal_text_position=str(controls["goal_text_position"]),
            goal_last_name_only=bool(controls["goal_last_name_only"]),
            **common,
        )
    else:
        fig, _ = render_heatmap(
            shots,
            bins=260,
            show_heatmap=bool(controls["show_heatmap_layer"]),
            show_goal_markers=bool(controls["show_goal_markers"]),
            goal_marker=str(controls["goal_marker"]),
            goal_marker_size=float(controls["goal_marker_size"]),
            show_goal_scorer=bool(controls["show_goal_scorer"]),
            show_goal_position=bool(controls["show_goal_position"]),
            goal_text_size=float(controls["goal_text_size"]),
            goal_text_color=str(controls["goal_text_color"]),
            goal_text_position=str(controls["goal_text_position"]),
            goal_last_name_only=bool(controls["goal_last_name_only"]),
            heatmap_preset=str(controls["heatmap_preset"]),
            opacity=float(controls["heatmap_opacity"]),
            sigma=float(controls["heatmap_sigma"]),
            gamma=float(controls["heatmap_gamma"]),
            hotspot_boost=float(controls["heatmap_hotspot_boost"]),
            blur_falloff=float(controls["heatmap_blur_falloff"]),
            cmap_preset=str(controls["heatmap_cmap_preset"]),
            **common,
        )

    png = figure_to_png_bytes(fig, dpi=cfg.dpi, transparent=bool(controls["transparent"]))
    plt.close(fig)
    return png


def _render_all_variants(shots: pd.DataFrame, cfg: RinkConfig, controls: dict[str, object]) -> bytes:
    variants = {
        "shotplot_with_rink.png": ("shotplot", True),
        "shotplot_without_rink.png": ("shotplot", False),
        "heatmap_with_rink.png": ("heatmap", True),
        "heatmap_without_rink.png": ("heatmap", False),
    }
    buffer = BytesIO()
    with ZipFile(buffer, mode="w", compression=ZIP_DEFLATED) as archive:
        for filename, (plot_type, with_rink) in variants.items():
            png = _render_png(
                plot_type,
                shots,
                cfg,
                controls,
                show_rink_lines=with_rink,
                show_ice=bool(controls["show_ice"]) if with_rink else False,
                debug=False,
            )
            archive.writestr(filename, png)
        heat_layer_controls = {**controls, "transparent": True}
        archive.writestr(
            "heat_layer_only.png",
            _render_png(
                "heatmap",
                shots,
                cfg,
                {**heat_layer_controls, "show_goal_markers": False, "show_heatmap_layer": True},
                show_rink_lines=False,
                show_ice=False,
                debug=False,
            ),
        )
        momentum_png, momentum_data = _render_momentum_outputs(shots, cfg, controls)
        archive.writestr("momentum_graph.png", momentum_png)
        archive.writestr("momentum_data.csv", momentum_data)
    buffer.seek(0)
    return buffer.getvalue()


def _preview_filtered(shots: pd.DataFrame, controls: dict[str, object]) -> pd.DataFrame:
    filtered = shots.copy()
    if controls["team"]:
        filtered = filtered.loc[filtered["team"].astype("string") == controls["team"]]
    if controls["player"]:
        filtered = filtered.loc[filtered["player"].astype("string") == controls["player"]]
    if controls["event_types"] is not None:
        filtered = filtered.loc[filtered["event_type"].isin(controls["event_types"])]
    return filtered


@st.cache_data(show_spinner=False)
def _read_uploaded_events(file_bytes: bytes, file_name: str) -> pd.DataFrame:
    if file_name.lower().endswith(".xlsx"):
        with NamedTemporaryFile(suffix=".xlsx", delete=False) as temp_file:
            temp_file.write(file_bytes)
            temp_path = temp_file.name
        try:
            return read_events(temp_path)
        finally:
            try:
                os.unlink(temp_path)
            except OSError:
                pass

    return read_events_buffer(BytesIO(file_bytes))


def _default_lulea_team(teams: list[str]) -> str:
    for team in teams:
        if is_lulea_team(team, lulea_team=DEFAULT_LULEA_TEAM):
            return team
    return DEFAULT_LULEA_TEAM


def _default_opponent_team(teams: list[str], lulea_team: str) -> str:
    for team in teams:
        if not is_lulea_team(team, lulea_team=lulea_team):
            return team
    return "Auto"


def _debug_frame(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    debug = frame.copy()
    for column in columns:
        if column not in debug.columns:
            debug[column] = ""
    numeric_columns = ["pos_x_original", "pos_y_original", "pos_x_norm", "pos_y_norm"]
    for column in numeric_columns:
        debug[column] = pd.to_numeric(debug[column], errors="coerce").round(2)
    return debug[columns]


def _ordered_values(series: pd.Series) -> list[str]:
    values = []
    seen = set()
    for value in series.dropna():
        text = str(value).strip()
        key = text.casefold()
        if text and key not in seen:
            values.append(text)
            seen.add(key)
    return values


if __name__ == "__main__":
    main()
