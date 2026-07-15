"""Team color helpers shared by terminal renderers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TeamPalette:
    home: str
    away: str


TEAM_PALETTES: dict[str, TeamPalette] = {
    "lulea hockey/mssk": TeamPalette("#e30613", "#f9d423"),
    "lulea/mssk": TeamPalette("#e30613", "#f9d423"),
    "lulea hockey": TeamPalette("#e30613", "#f9d423"),
    "lulea": TeamPalette("#e30613", "#f9d423"),
    "lh": TeamPalette("#e30613", "#f9d423"),
    "brynas": TeamPalette("#f6c400", "#111827"),
    "brynas if": TeamPalette("#f6c400", "#111827"),
    "br": TeamPalette("#f6c400", "#111827"),
    "sde hf": TeamPalette("#2563eb", "#f8fafc"),
    "sde": TeamPalette("#2563eb", "#f8fafc"),
    "sd": TeamPalette("#2563eb", "#f8fafc"),
    "frolunda": TeamPalette("#e30613", "#0f7a3b"),
    "frolunda hc": TeamPalette("#e30613", "#0f7a3b"),
    "fr": TeamPalette("#e30613", "#0f7a3b"),
    "modo": TeamPalette("#d71920", "#0b7a3b"),
    "mo": TeamPalette("#d71920", "#0b7a3b"),
    "hv71": TeamPalette("#005baa", "#f9d423"),
    "hv": TeamPalette("#005baa", "#f9d423"),
    "farjestad": TeamPalette("#00843d", "#f6c400"),
    "farjestad bk": TeamPalette("#00843d", "#f6c400"),
    "fbk": TeamPalette("#00843d", "#f6c400"),
    "skelleftea": TeamPalette("#f7c600", "#111827"),
    "skelleftea aik": TeamPalette("#f7c600", "#111827"),
    "sk": TeamPalette("#f7c600", "#111827"),
    "sa": TeamPalette("#f7c600", "#111827"),
    "djurgarden": TeamPalette("#0b2a66", "#e30613"),
    "djurgardens if": TeamPalette("#0b2a66", "#e30613"),
    "di": TeamPalette("#0b2a66", "#e30613"),
    "linkoping": TeamPalette("#005baa", "#e30613"),
    "linkoping hc": TeamPalette("#005baa", "#e30613"),
    "li": TeamPalette("#005baa", "#e30613"),
    "rogle": TeamPalette("#006b3f", "#f8fafc"),
    "rogle bk": TeamPalette("#006b3f", "#f8fafc"),
    "rbk": TeamPalette("#006b3f", "#f8fafc"),
    "leksand": TeamPalette("#005baa", "#f8fafc"),
    "leksands": TeamPalette("#005baa", "#f8fafc"),
    "leksands if": TeamPalette("#005baa", "#f8fafc"),
    "le": TeamPalette("#005baa", "#f8fafc"),
    "orebro": TeamPalette("#e30613", "#111827"),
    "orebro hk": TeamPalette("#e30613", "#111827"),
    "ore": TeamPalette("#e30613", "#111827"),
    "vaxjo": TeamPalette("#f58220", "#003a70"),
    "vaxjo lakers": TeamPalette("#f58220", "#003a70"),
    "vlh": TeamPalette("#f58220", "#003a70"),
    "malmo": TeamPalette("#e30613", "#111827"),
    "malmo redhawks": TeamPalette("#e30613", "#111827"),
    "mif": TeamPalette("#e30613", "#111827"),
    "timra": TeamPalette("#d71920", "#f8fafc"),
    "tik": TeamPalette("#d71920", "#f8fafc"),
    "bjorkloven": TeamPalette("#00843d", "#f6c400"),
    "bjorkloven if": TeamPalette("#00843d", "#f6c400"),
}


def normalize_team_key(value: object) -> str:
    return (
        str(value or "")
        .strip()
        .casefold()
        .replace("å", "a")
        .replace("ä", "a")
        .replace("ö", "o")
        .replace("\u030a", "")
        .replace("\u0308", "")
    )


def team_color(
    team_name: object,
    *,
    mode: str = "home",
    custom: str | None = None,
    fallback: str = "#7c3aed",
) -> str:
    """Return a color for a team using home/away/custom color mode."""

    mode_key = (mode or "home").strip().casefold()
    if mode_key == "custom":
        return normalize_hex_color(custom, fallback=fallback)

    palette = TEAM_PALETTES.get(normalize_team_key(team_name), TeamPalette(fallback, invert_hex_color(fallback)))
    if mode_key == "away":
        return normalize_hex_color(palette.away, fallback=fallback)
    return normalize_hex_color(palette.home, fallback=fallback)


def invert_hex_color(value: str) -> str:
    """Return a simple visual inverse for unknown teams."""

    color = normalize_hex_color(value, fallback="#7c3aed").lstrip("#")
    red = 255 - int(color[0:2], 16)
    green = 255 - int(color[2:4], 16)
    blue = 255 - int(color[4:6], 16)
    return f"#{red:02x}{green:02x}{blue:02x}"


def normalize_hex_color(value: object, *, fallback: str = "#ffffff") -> str:
    text = str(value or "").strip().lower()
    if not text:
        return fallback
    if not text.startswith("#"):
        text = "#" + text
    if len(text) == 4:
        text = "#" + "".join(char * 2 for char in text[1:])
    if len(text) != 7:
        return fallback
    try:
        int(text[1:], 16)
    except ValueError:
        return fallback
    return text
