"""Plotly rendering helpers for the in-browser SUMO visualisation (TT-72/TT-73).

Pure-function module: no Streamlit imports, no global state, no I/O. The
``Signal Control`` tab clones :func:`base_intersection_figure` once per pane,
then per yielded snapshot calls :func:`draw_vehicles` + :func:`draw_signal`
to paint vehicles and traffic-light heads onto the cloned base.

Visual design (TT-73 polish)
----------------------------
* Dark asphalt ``#1c1c1c`` body with bright white ``#f5f5f5`` markings to
  look like a top-down satellite view of a real intersection.
* Vehicles are oriented arrows (Plotly ``symbol="arrow"``) coloured by
  speed on a red->yellow->green ramp.
* Stop lines, dashed lane dividers and crosswalk hatching are drawn as
  layout shapes so they stay below the dynamic vehicle/signal traces.
* Signal heads are full three-bulb traffic-light icons (R/Y/G stacked
  vertically) with the active bulb bright and the others dim grey.
"""

from __future__ import annotations

import copy
import math
from typing import Any

import plotly.graph_objects as go

# ── Colour palette ──────────────────────────────────────────────────────────

_GRASS = "#0e1117"            # page background (matches streamlit dark theme)
_ASPHALT = "#1c1c1c"
_INTERSECTION = "#161616"
_LANE_LINE = "#f5f5f5"
_STOP_LINE = "#ffffff"
_CROSSWALK = "#e5e5e5"
_SIGNAL_HOUSING = "#0a0a0a"
_BULB_DIM = "#2a2a2a"

# Active-bulb colours.
_BULB_RED = "#ff3b30"
_BULB_YELLOW = "#ffcc00"
_BULB_GREEN = "#34c759"

# Raw RYG character -> which bulb is active ("r" / "y" / "g" / None).
_STATE_TO_BULB: dict[str, str] = {
    "r": "r",
    "R": "r",
    "y": "y",
    "Y": "y",
    "o": "y",
    "O": "y",
    "u": "y",
    "g": "g",
    "G": "g",
    "s": "g",
}

# Speed colour scale: deep red at 0 m/s -> yellow at ~6 m/s -> green at >13 m/s.
_SPEED_COLOURSCALE = [
    [0.0, "#ff3b30"],
    [0.35, "#ff9500"],
    [0.6, "#ffcc00"],
    [1.0, "#34c759"],
]
_SPEED_MAX_MPS = 14.0  # SUMO default car maxSpeed in scenario.py is 13.9 m/s.

# Geometry constants (SUMO metres). Tuned for the 1x1 scenario in
# ``simulation.scenario`` with 200 m attach-length stubs.
_HALF_ROAD = 8.0          # half-width of each two-lane corridor
_HALF_INTER = 12.0        # half-side of central intersection box
_STOP_LINE_WIDTH = 1.6    # thickness of the white stop bar
_CROSSWALK_STRIPES = 6    # short white bars on each pedestrian crossing
_CROSSWALK_DEPTH = 4.0    # how far the crosswalk extends into the road


def _active_bulb(char: str) -> str | None:
    return _STATE_TO_BULB.get(char)


# ── Static base figure ──────────────────────────────────────────────────────


def _add_crosswalk(
    fig: go.Figure,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    horizontal: bool,
) -> None:
    """Draw a zebra crosswalk between the two corner points as short white bars."""
    if horizontal:
        # Bars run vertically across a horizontal road.
        x_lo, x_hi = sorted((x0, x1))
        y_lo, y_hi = sorted((y0, y1))
        n = _CROSSWALK_STRIPES
        stripe = (x_hi - x_lo) / (n * 2 - 1)
        for i in range(n):
            bx0 = x_lo + i * 2 * stripe
            fig.add_shape(
                type="rect",
                x0=bx0,
                y0=y_lo,
                x1=bx0 + stripe,
                y1=y_hi,
                fillcolor=_CROSSWALK,
                line={"width": 0},
                layer="below",
            )
    else:
        x_lo, x_hi = sorted((x0, x1))
        y_lo, y_hi = sorted((y0, y1))
        n = _CROSSWALK_STRIPES
        stripe = (y_hi - y_lo) / (n * 2 - 1)
        for i in range(n):
            by0 = y_lo + i * 2 * stripe
            fig.add_shape(
                type="rect",
                x0=x_lo,
                y0=by0,
                x1=x_hi,
                y1=by0 + stripe,
                fillcolor=_CROSSWALK,
                line={"width": 0},
                layer="below",
            )


def base_intersection_figure(
    bounds: tuple[float, float, float, float],
    *,
    title: str | None = None,
) -> go.Figure:
    """Build the static intersection background.

    Renders the dark asphalt body, dashed lane dividers, four bright-white
    stop lines, and zebra crosswalks. All static art is added as
    ``layer="below"`` shapes so per-frame vehicle/signal traces sit on top.
    """
    x_min, y_min, x_max, y_max = bounds
    width = x_max - x_min
    height = y_max - y_min
    pad_x = width * 0.05
    pad_y = height * 0.05

    cx = (x_min + x_max) / 2.0
    cy = (y_min + y_max) / 2.0

    fig = go.Figure()

    # Page-coloured background so the pane blends into the dark theme.
    fig.add_shape(
        type="rect",
        x0=x_min - pad_x,
        y0=y_min - pad_y,
        x1=x_max + pad_x,
        y1=y_max + pad_y,
        fillcolor=_GRASS,
        line={"width": 0},
        layer="below",
    )

    # NS asphalt corridor.
    fig.add_shape(
        type="rect",
        x0=cx - _HALF_ROAD,
        y0=y_min - pad_y,
        x1=cx + _HALF_ROAD,
        y1=y_max + pad_y,
        fillcolor=_ASPHALT,
        line={"width": 0},
        layer="below",
    )
    # EW asphalt corridor.
    fig.add_shape(
        type="rect",
        x0=x_min - pad_x,
        y0=cy - _HALF_ROAD,
        x1=x_max + pad_x,
        y1=cy + _HALF_ROAD,
        fillcolor=_ASPHALT,
        line={"width": 0},
        layer="below",
    )
    # Central intersection box (slightly darker so it reads as a junction).
    fig.add_shape(
        type="rect",
        x0=cx - _HALF_INTER,
        y0=cy - _HALF_INTER,
        x1=cx + _HALF_INTER,
        y1=cy + _HALF_INTER,
        fillcolor=_INTERSECTION,
        line={"width": 0},
        layer="below",
    )

    # Dashed lane centrelines on each of the four approach stubs.
    for x0, y0, x1, y1 in (
        (cx, y_min - pad_y, cx, cy - _HALF_INTER),
        (cx, cy + _HALF_INTER, cx, y_max + pad_y),
        (x_min - pad_x, cy, cx - _HALF_INTER, cy),
        (cx + _HALF_INTER, cy, x_max + pad_x, cy),
    ):
        fig.add_shape(
            type="line",
            x0=x0,
            y0=y0,
            x1=x1,
            y1=y1,
            line={"color": _LANE_LINE, "width": 1, "dash": "dash"},
            layer="below",
        )

    # Stop lines: bright white bars where each approach meets the box.
    # North approach (vehicles coming south from +y).
    fig.add_shape(
        type="rect",
        x0=cx,
        y0=cy + _HALF_INTER,
        x1=cx + _HALF_ROAD,
        y1=cy + _HALF_INTER + _STOP_LINE_WIDTH,
        fillcolor=_STOP_LINE,
        line={"width": 0},
        layer="below",
    )
    # South approach (vehicles coming north from -y).
    fig.add_shape(
        type="rect",
        x0=cx - _HALF_ROAD,
        y0=cy - _HALF_INTER - _STOP_LINE_WIDTH,
        x1=cx,
        y1=cy - _HALF_INTER,
        fillcolor=_STOP_LINE,
        line={"width": 0},
        layer="below",
    )
    # East approach (vehicles coming west from +x).
    fig.add_shape(
        type="rect",
        x0=cx + _HALF_INTER,
        y0=cy - _HALF_ROAD,
        x1=cx + _HALF_INTER + _STOP_LINE_WIDTH,
        y1=cy,
        fillcolor=_STOP_LINE,
        line={"width": 0},
        layer="below",
    )
    # West approach (vehicles coming east from -x).
    fig.add_shape(
        type="rect",
        x0=cx - _HALF_INTER - _STOP_LINE_WIDTH,
        y0=cy,
        x1=cx - _HALF_INTER,
        y1=cy + _HALF_ROAD,
        fillcolor=_STOP_LINE,
        line={"width": 0},
        layer="below",
    )

    # Zebra crosswalks just outside each stop line.
    _add_crosswalk(
        fig,
        cx - _HALF_ROAD,
        cy + _HALF_INTER + _STOP_LINE_WIDTH,
        cx + _HALF_ROAD,
        cy + _HALF_INTER + _STOP_LINE_WIDTH + _CROSSWALK_DEPTH,
        horizontal=True,
    )
    _add_crosswalk(
        fig,
        cx - _HALF_ROAD,
        cy - _HALF_INTER - _STOP_LINE_WIDTH - _CROSSWALK_DEPTH,
        cx + _HALF_ROAD,
        cy - _HALF_INTER - _STOP_LINE_WIDTH,
        horizontal=True,
    )
    _add_crosswalk(
        fig,
        cx + _HALF_INTER + _STOP_LINE_WIDTH,
        cy - _HALF_ROAD,
        cx + _HALF_INTER + _STOP_LINE_WIDTH + _CROSSWALK_DEPTH,
        cy + _HALF_ROAD,
        horizontal=False,
    )
    _add_crosswalk(
        fig,
        cx - _HALF_INTER - _STOP_LINE_WIDTH - _CROSSWALK_DEPTH,
        cy - _HALF_ROAD,
        cx - _HALF_INTER - _STOP_LINE_WIDTH,
        cy + _HALF_ROAD,
        horizontal=False,
    )

    fig.update_layout(
        title={
            "text": title,
            "font": {"color": _LANE_LINE, "size": 14},
            "x": 0.02,
            "xanchor": "left",
        }
        if title
        else None,
        xaxis={
            "range": [x_min - pad_x, x_max + pad_x],
            "showgrid": False,
            "zeroline": False,
            "visible": False,
            "scaleanchor": "y",
            "scaleratio": 1.0,
            "fixedrange": True,
        },
        yaxis={
            "range": [y_min - pad_y, y_max + pad_y],
            "showgrid": False,
            "zeroline": False,
            "visible": False,
            "fixedrange": True,
        },
        margin={"l": 4, "r": 4, "t": 28 if title else 4, "b": 4},
        plot_bgcolor=_ASPHALT,
        paper_bgcolor="#0e1117",
        showlegend=False,
        height=520,
        dragmode=False,
    )
    return fig


def clone_base(fig: go.Figure) -> go.Figure:
    """Return a deep copy of a cached base figure so per-frame edits are safe."""
    return copy.deepcopy(fig)


# ── Per-frame overlays ──────────────────────────────────────────────────────


def draw_vehicles(fig: go.Figure, vehicles: list[dict[str, Any]]) -> go.Figure:
    """Overlay each vehicle as a speed-coloured arrow oriented by SUMO heading.

    SUMO's vehicle angle is degrees clockwise from north. Plotly's ``angle``
    marker attribute is degrees clockwise from straight-up (i.e. north), so
    they match directly.
    """
    if not vehicles:
        # Add an empty trace so frame indexing stays consistent between renders.
        fig.add_trace(
            go.Scatter(
                x=[],
                y=[],
                mode="markers",
                hoverinfo="skip",
                showlegend=False,
            )
        )
        return fig

    xs = [v["x"] for v in vehicles]
    ys = [v["y"] for v in vehicles]
    speeds = [v["speed"] for v in vehicles]
    angles = [v.get("angle", 0.0) for v in vehicles]

    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers",
            marker={
                "size": 14,
                "symbol": "arrow",
                "angle": angles,
                "angleref": "up",
                "color": speeds,
                "colorscale": _SPEED_COLOURSCALE,
                "cmin": 0.0,
                "cmax": _SPEED_MAX_MPS,
                "line": {"color": "#0a0a0a", "width": 1},
                "standoff": 0,
            },
            hoverinfo="skip",
            showlegend=False,
        )
    )
    return fig


# Vertical spacing (in SUMO metres) between bulbs of a single traffic head.
# With axes set ``scaleanchor=y`` and the typical 440m frame, ~3m maps to
# ~7 px of separation — enough that the bulbs read as a stack at default zoom.
_BULB_DY = 3.0
_HOUSING_SIZE_PX = 28


def _signal_head_traces(
    fig: go.Figure,
    x: float,
    y: float,
    active: str | None,
) -> None:
    """Draw a single three-bulb traffic-light icon centred at (x, y).

    The head is rendered as a black rectangular housing with three small
    coloured-bulb markers stacked vertically inside it. Pixel sizes are
    fixed (independent of axis zoom); the inter-bulb spacing is in metres
    so the bulbs sit cleanly inside the housing on the default frame.
    """
    # Housing: a black rounded square behind the bulbs.
    fig.add_trace(
        go.Scatter(
            x=[x],
            y=[y],
            mode="markers",
            marker={
                "size": _HOUSING_SIZE_PX,
                "color": _SIGNAL_HOUSING,
                "symbol": "square",
                "line": {"color": "#222222", "width": 1},
            },
            hoverinfo="skip",
            showlegend=False,
        )
    )
    # Three bulbs stacked vertically inside the housing.
    bulb_xs: list[float] = []
    bulb_ys: list[float] = []
    bulb_colours: list[str] = []
    for dy, bulb_key, bright in (
        (_BULB_DY, "r", _BULB_RED),
        (0.0, "y", _BULB_YELLOW),
        (-_BULB_DY, "g", _BULB_GREEN),
    ):
        bulb_xs.append(x)
        bulb_ys.append(y + dy)
        bulb_colours.append(bright if active == bulb_key else _BULB_DIM)

    fig.add_trace(
        go.Scatter(
            x=bulb_xs,
            y=bulb_ys,
            mode="markers",
            marker={
                "size": 9,
                "color": bulb_colours,
                "symbol": "circle",
                "line": {"color": "#000000", "width": 0.5},
            },
            hoverinfo="skip",
            showlegend=False,
        )
    )


def draw_signal(
    fig: go.Figure,
    signal_state: str,
    controlled_lanes: list[str],
    stop_positions: dict[str, tuple[float, float]],
) -> go.Figure:
    """Plot a full traffic-light icon at each unique controlled stop line.

    ``signal_state`` is the raw RYG character string from
    ``traci.trafficlight.getRedYellowGreenState`` — one char per controlled
    signal index, parallel to ``controlled_lanes``. For lanes controlled by
    multiple indices (turn lanes) the first occurrence wins.
    """
    if not signal_state or not controlled_lanes:
        return fig

    seen: dict[str, str] = {}
    for idx, lane in enumerate(controlled_lanes):
        if lane in seen or idx >= len(signal_state):
            continue
        seen[lane] = signal_state[idx]

    for lane, char in seen.items():
        pos = stop_positions.get(lane)
        if pos is None:
            continue
        _signal_head_traces(fig, pos[0], pos[1], _active_bulb(char))

    return fig


def add_phase_badge(
    fig: go.Figure,
    *,
    policy_label: str,
    phase_text: str,
) -> go.Figure:
    """Stamp a top-left badge on the pane showing the policy + current phase."""
    fig.add_annotation(
        xref="paper",
        yref="paper",
        x=0.02,
        y=0.98,
        xanchor="left",
        yanchor="top",
        text=f"<b>{policy_label}</b><br>{phase_text}",
        showarrow=False,
        align="left",
        bgcolor="rgba(10,10,10,0.75)",
        bordercolor="#444",
        borderwidth=1,
        borderpad=6,
        font={"color": _LANE_LINE, "size": 12, "family": "Inter, system-ui"},
    )
    return fig


# ── Geometry helpers ────────────────────────────────────────────────────────


def derive_bounds(
    stop_positions: dict[str, tuple[float, float]],
    *,
    fallback: tuple[float, float, float, float] = (-220.0, -220.0, 220.0, 220.0),
) -> tuple[float, float, float, float]:
    """Compute square axis bounds from controlled-lane stop-line positions."""
    if not stop_positions:
        return fallback
    xs = [p[0] for p in stop_positions.values()]
    ys = [p[1] for p in stop_positions.values()]
    margin = 120.0
    x_min, x_max = min(xs) - margin, max(xs) + margin
    y_min, y_max = min(ys) - margin, max(ys) + margin
    # Force a square frame so the intersection always sits centred.
    width = x_max - x_min
    height = y_max - y_min
    side = max(width, height)
    cx = (x_min + x_max) / 2.0
    cy = (y_min + y_max) / 2.0
    half = side / 2.0
    return (cx - half, cy - half, cx + half, cy + half)


def interpolate_vehicles(
    prev: list[dict[str, Any]],
    curr: list[dict[str, Any]],
    alpha: float,
) -> list[dict[str, Any]]:
    """Linear-interpolate vehicle positions between two TraCI ticks.

    ``alpha`` is in ``[0, 1]``: 0 means the ``prev`` state, 1 means ``curr``.
    Vehicles that appear/disappear between ticks are taken as-is from the
    side they exist in. Heading is interpolated along the shorter arc.
    """
    if alpha <= 0.0:
        return prev
    if alpha >= 1.0:
        return curr

    prev_by_id = {v["id"]: v for v in prev}
    curr_by_id = {v["id"]: v for v in curr}

    out: list[dict[str, Any]] = []
    for vid, c in curr_by_id.items():
        p = prev_by_id.get(vid)
        if p is None:
            out.append(c)
            continue
        x = p["x"] + (c["x"] - p["x"]) * alpha
        y = p["y"] + (c["y"] - p["y"]) * alpha
        speed = p["speed"] + (c["speed"] - p["speed"]) * alpha
        # Shortest-arc heading interpolation in degrees.
        dh = ((c.get("angle", 0.0) - p.get("angle", 0.0) + 540.0) % 360.0) - 180.0
        angle = (p.get("angle", 0.0) + dh * alpha) % 360.0
        out.append(
            {"id": vid, "x": x, "y": y, "speed": speed, "angle": angle}
        )
    # Vehicles that have disappeared by ``curr`` — drop them; vehicles that
    # appear only in ``prev`` are similarly dropped (they're gone now).
    return out


def heading_to_unit_vector(angle_deg: float) -> tuple[float, float]:
    """Convert a SUMO heading (deg clockwise from north) to a unit (dx, dy)."""
    rad = math.radians(angle_deg)
    return math.sin(rad), math.cos(rad)
