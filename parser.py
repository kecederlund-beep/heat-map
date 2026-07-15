"""CSV parsing helpers for hockey shot-event data."""

from __future__ import annotations

from pathlib import Path
from typing import IO, Iterable
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pandas as pd


REQUIRED_COLUMNS: tuple[str, ...] = (
    "ID",
    "start",
    "end",
    "duration",
    "pos_x",
    "pos_y",
    "player",
    "team",
    "action",
    "half",
)

NUMERIC_COLUMNS: tuple[str, ...] = ("ID", "start", "end", "duration", "pos_x", "pos_y", "half")
TEXT_COLUMNS: tuple[str, ...] = ("player", "team", "action")

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def read_events(csv_path: str | Path, *, encoding: str | None = None) -> pd.DataFrame:
    """Read and lightly validate the raw event CSV.

    The parser intentionally performs only safe, structural cleanup:
    column-name trimming, type coercion, and whitespace cleanup. Shot-specific
    classification belongs in ``dedupe.py`` so future API readers can reuse the
    same dedupe path.
    """

    path = Path(csv_path).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"CSV file does not exist: {path}")

    if path.suffix.casefold() == ".xlsx":
        events = read_xlsx_first_sheet(path)
    else:
        read_kwargs = {"encoding": encoding} if encoding else {}
        events = pd.read_csv(path, **read_kwargs)
    return normalize_events_frame(events)


def read_xlsx_first_sheet(path: str | Path) -> pd.DataFrame:
    """Read the first XLSX worksheet without requiring openpyxl."""

    rows = read_xlsx_rows(Path(path).expanduser())
    if not rows:
        return pd.DataFrame()

    header = [str(cell).strip() for cell in rows[0]]
    data_rows = rows[1:]
    width = len(header)
    padded_rows = [row[:width] + [""] * max(0, width - len(row)) for row in data_rows]
    return pd.DataFrame(padded_rows, columns=header)


def read_xlsx_rows(path: Path) -> list[list[str]]:
    with ZipFile(path) as archive:
        shared_strings = read_shared_strings(archive)
        sheet_name = first_sheet_name(archive)
        root = ET.fromstring(archive.read(sheet_name))
        rows: list[list[str]] = []
        for row in root.findall(f".//{{{MAIN_NS}}}row"):
            values = row_values(row, shared_strings)
            if any(str(cell).strip() for cell in values):
                rows.append(values)
        return rows


def first_sheet_name(archive: ZipFile) -> str:
    names = archive.namelist()
    if "xl/worksheets/sheet1.xml" in names:
        return "xl/worksheets/sheet1.xml"
    sheets = sorted(name for name in names if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"))
    if not sheets:
        raise ValueError("XLSX-filen verkar sakna worksheet-data.")
    return sheets[0]


def read_shared_strings(archive: ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    strings: list[str] = []
    for item in root.findall(f"{{{MAIN_NS}}}si"):
        parts = [text.text or "" for text in item.iter(f"{{{MAIN_NS}}}t")]
        strings.append("".join(parts))
    return strings


def row_values(row: ET.Element, shared_strings: list[str]) -> list[str]:
    cells: dict[int, str] = {}
    max_index = -1
    for cell in row.findall(f"{{{MAIN_NS}}}c"):
        reference = cell.attrib.get("r", "")
        column_index = cell_reference_to_index(reference)
        if column_index is None:
            continue
        cells[column_index] = cell_value(cell, shared_strings)
        max_index = max(max_index, column_index)
    return [cells.get(index, "") for index in range(max_index + 1)]


def cell_reference_to_index(reference: str) -> int | None:
    letters = ""
    for char in reference.upper():
        if not char.isalpha():
            break
        letters += char
    if not letters:
        return None

    index = 0
    for char in letters:
        index = index * 26 + ord(char) - ord("A") + 1
    return index - 1


def cell_value(cell: ET.Element, shared_strings: list[str]) -> str:
    cell_type = cell.attrib.get("t", "")
    if cell_type == "inlineStr":
        parts = [text.text or "" for text in cell.iter(f"{{{MAIN_NS}}}t")]
        return "".join(parts)

    value = cell.find(f"{{{MAIN_NS}}}v")
    if value is None or value.text is None:
        return ""

    raw = value.text
    if cell_type == "s":
        try:
            return shared_strings[int(raw)]
        except (IndexError, ValueError):
            return raw
    return raw


def read_events_buffer(buffer: IO[bytes] | IO[str], *, encoding: str | None = None) -> pd.DataFrame:
    """Read events from a file-like object, for example Streamlit uploads."""

    read_kwargs = {"encoding": encoding} if encoding else {}
    events = pd.read_csv(buffer, **read_kwargs)
    return normalize_events_frame(events)


def normalize_events_frame(events: pd.DataFrame) -> pd.DataFrame:
    """Validate and normalize an already-loaded event DataFrame."""

    events.columns = [str(column).strip() for column in events.columns]
    _validate_columns(events.columns)

    events = events.copy()
    for column in TEXT_COLUMNS:
        events[column] = events[column].astype("string").fillna("").str.strip()

    for column in NUMERIC_COLUMNS:
        events[column] = pd.to_numeric(events[column], errors="coerce")

    invalid_key_rows = events[["start", "end", "pos_x", "pos_y"]].isna().any(axis=1)
    if invalid_key_rows.any():
        events = events.loc[~invalid_key_rows].copy()

    # Period/half values are often whole numbers, but keep nullable support for
    # feeds that do not provide a period on every row.
    events["half"] = events["half"].astype("Int64")
    return events


def infer_teams(events: pd.DataFrame) -> tuple[str | None, str | None]:
    """Return the first two teams in data order.

    This is used as a convenience fallback for home/away exports. For production
    data, pass ``--home-team`` and ``--away-team`` explicitly when the match feed
    can provide them.
    """

    teams = _ordered_unique(events.get("team", pd.Series(dtype="string")))
    home_team = teams[0] if len(teams) >= 1 else None
    away_team = teams[1] if len(teams) >= 2 else None
    return home_team, away_team


def _validate_columns(columns: Iterable[str]) -> None:
    missing = [column for column in REQUIRED_COLUMNS if column not in columns]
    if missing:
        missing_text = ", ".join(missing)
        required_text = ", ".join(REQUIRED_COLUMNS)
        raise ValueError(f"Missing required CSV columns: {missing_text}. Required columns: {required_text}")


def _ordered_unique(values: Iterable[object]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value is None or pd.isna(value):
            continue
        text = str(value).strip()
        key = text.casefold()
        if text and key not in seen:
            seen.add(key)
            result.append(text)
    return result
