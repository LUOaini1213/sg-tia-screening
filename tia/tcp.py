"""Temporary traffic control plan for a single-lane closure, from the tables of
LTA, "Code of Practice for Traffic Control at Work Zone", July 2019 Edition (COP).

Chainage runs in the direction of travel along the affected carriageway. Speeds are km/h, lengths metres.
"""
from __future__ import annotations

import math

# COP Table 3-1, longitudinal safety buffer (m). ">= 80" is stored under 80.
LONGITUDINAL_BUFFER = {80: 60, 70: 30, 60: 20, 50: 10, 40: 10}
# COP Table 3-2, lateral safety buffer, minimum width (desirable, absolute) in m
LATERAL_BUFFER = {80: (1.2, 0.6), 70: (0.9, 0.6), 60: (0.5, 0.3), 50: (0.5, 0.3), 40: (0.5, 0.3)}
# COP Table 3-3, recommended taper length (m)
TAPER = {"merging": {90: 200, 80: 150, 70: 120, 60: 80, 50: 40, 40: 20},
         "shifting": {90: 100, 80: 80, 70: 60, 60: 40, 50: 20, 40: 10}}
# COP Table 3-6, minimum distance of the temporary signs upstream of the start of the taper (1st, 2nd, 3rd sign).
# "90/80 km/h" is stored under 80 and 90, "40 km/h and below" under 40.
SIGN_DISTANCE = {90: (480, 360, 240), 80: (480, 360, 240), 70: (400, 300, 200), 60: (320, 240, 160),
                 50: (240, 180, 120), 40: (120, 90, 60)}
# COP Appendix II Table 18, row e (end taper, m). COP 3-5.10 separately asks for 1:10 or at least 30 m on
# expressways, major arterials and distributors, and 1:1 on other roads; Table 18 is the longer of the two for a
# 50 km/h access road and is used here.
END_TAPER = {90: 100, 80: 75, 70: 60, 60: 40, 50: 20, 40: 10}
# COP Table 3-7: End of Work Zone sign 30 m after the end taper
END_SIGN_AFTER = 30
# COP 4-19.2 / 4-20.2: delineation at 6 m centres on minor roads, 10 m on major roads and expressways
DEVICE_SPACING = {"minor": 6.0, "major": 10.0}
# COP definitions: peak hours, Monday to Saturday
PEAK_HOURS = "6.00am to 9.30am and 5.00pm to 8.00pm, Monday to Saturday"

SIGNS = [
    ("S1", "CAUTION sign with amber rotating lamp", "COP Table 3-4, 1st sign: alerts road users to the work zone"),
    ("S2", "WORKS AHEAD sign with the organisation's logo", "COP Table 3-4, 2nd sign: nature of the work ahead"),
    ("S3", "Lane status sign: left lane closed, merge right", "COP Table 3-5, 3rd sign: the action to be taken"),
    ("LSM1", "Lateral shift marker (chevron) with rotating lamp at the start of the taper",
     "COP Fig. 3.1 transition area; COP 4-4.2: at least two markers in view"),
    ("LSM2", "Lateral shift marker with flashing lamp at the end of the taper", "COP Appendix II, generic layout"),
    ("INFO", "Project information signboard: type of works, completion date, contact",
     "COP Fig. 3.1 buffer space; Appendix II"),
    ("END", "END OF WORK ZONE sign", "COP Table 3-7: 30 m after the end taper, for long-term works"),
]


def _lookup(table: dict, speed: int) -> object:
    if speed not in table:
        raise KeyError(f"no COP value tabulated for {speed} km/h")
    return table[speed]


def layout(speed: int, work_start: float, work_length: float, road_class: str = "minor") -> dict:
    """Stations of a single-lane closure with a merging taper.

    work_start   chainage of the upstream end of the work area
    Order along the road: S1, S2, S3, taper start (LSM1), taper end (LSM2), longitudinal buffer, work area,
    end taper, End of Work Zone sign.
    """
    taper = _lookup(TAPER["merging"], speed)
    buffer = _lookup(LONGITUDINAL_BUFFER, speed)
    d1, d2, d3 = _lookup(SIGN_DISTANCE, speed)
    end_taper = _lookup(END_TAPER, speed)
    taper_start = work_start - buffer - taper
    work_end = work_start + work_length
    spacing = DEVICE_SPACING[road_class]
    stations = {
        "S1": taper_start - d1, "S2": taper_start - d2, "S3": taper_start - d3,
        "LSM1": taper_start, "LSM2": taper_start + taper,
        "buffer_start": taper_start + taper, "work_start": work_start, "INFO": work_start,
        "work_end": work_end, "end_taper_end": work_end + end_taper,
        "END": work_end + end_taper + END_SIGN_AFTER,
    }
    return {
        "speed_kmh": speed, "taper_m": taper, "longitudinal_buffer_m": buffer, "end_taper_m": end_taper,
        "lateral_buffer_m": {"desirable": _lookup(LATERAL_BUFFER, speed)[0],
                             "absolute": _lookup(LATERAL_BUFFER, speed)[1]},
        "sign_distance_before_taper_m": {"S1": d1, "S2": d2, "S3": d3},
        "stations": stations,
        "zone_lengths_m": {
            "advance_warning": d1, "transition": taper, "buffer": buffer, "work_area": work_length,
            "termination": end_taper + END_SIGN_AFTER,
            "total": stations["END"] - stations["S1"],
        },
        "device_spacing_m": spacing,
        "devices": {
            "taper_cones": math.floor(taper / spacing) + 1,
            "longitudinal_delineators": math.floor((buffer + work_length) / spacing) + 1,
            "end_taper_cones": math.floor(end_taper / spacing) + 1,
            "rotating_lamps": 2, "flashing_lamps": 1,
        },
    }


def checks(lay: dict, route_length: float, stop_line_chainage: float, demand_pcu_h: dict[str, float],
           open_lane_capacity: float, downstream_queue_m: dict[str, float]) -> list[dict]:
    """Screening checks of the layout against the road it sits on."""
    st = lay["stations"]
    out = [{
        "check": "First warning sign lies on the approach route",
        "value": f"S1 at chainage {st['S1']:.0f} m (route starts at 0 m)",
        "ok": st["S1"] >= 0.0,
    }, {
        "check": "Layout ends before the downstream stop line",
        "value": f"END sign at {st['END']:.0f} m, stop line at {stop_line_chainage:.0f} m",
        "ok": st["END"] <= stop_line_chainage,
    }]
    clear = stop_line_chainage - st["end_taper_end"]
    for peak, q in downstream_queue_m.items():
        out.append({
            "check": f"Queue from the downstream signal stays clear of the work zone ({peak} peak)",
            "value": f"queue {q:.0f} m per lane, {clear:.0f} m between the end taper and the stop line",
            "ok": q <= clear,
        })
    for peak, q in demand_pcu_h.items():
        out.append({
            "check": f"One open lane carries the demand ({peak} peak)",
            "value": f"{q:.0f} pcu/h against {open_lane_capacity:.0f} pcu/h, v/c {q / open_lane_capacity:.2f}",
            "ok": q <= open_lane_capacity,
        })
    return out


def point_at(polyline: list[tuple[float, float]], chainage: float) -> tuple[float, float, float]:
    """Point and heading (radians, mathematical angle) at a chainage along a polyline in metres."""
    remaining = max(chainage, 0.0)
    for (x0, y0), (x1, y1) in zip(polyline, polyline[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        if remaining <= seg and seg > 0:
            t = remaining / seg
            return x0 + t * (x1 - x0), y0 + t * (y1 - y0), math.atan2(y1 - y0, x1 - x0)
        remaining -= seg
    (x0, y0), (x1, y1) = polyline[-2], polyline[-1]
    return x1, y1, math.atan2(y1 - y0, x1 - x0)


def polyline_length(polyline: list[tuple[float, float]]) -> float:
    return sum(math.hypot(x1 - x0, y1 - y0) for (x0, y0), (x1, y1) in zip(polyline, polyline[1:]))
