"""Trip distribution: where the development's car trips go, and through which gateway.

Weights are Census 2020 counts of employed residents of the site's planning region who travel to work by car or
taxi/private-hire car, by planning area of workplace. Each workplace is sent to the gateway whose bearing sector
contains the bearing from the site to the centroid of that planning area. This stands in for the surveyed
distribution or shortest-time assignment that LTA asks for (TIA Guidelines s5.3).
"""
from __future__ import annotations

import math


def bearing(x0: float, y0: float, x1: float, y1: float) -> float:
    """Bearing from (x0, y0) to (x1, y1) in degrees clockwise from grid north, in [0, 360)."""
    return math.degrees(math.atan2(x1 - x0, y1 - y0)) % 360.0


def in_sector(b: float, start: float, end: float) -> bool:
    """True if bearing b lies in [start, end), going clockwise; the sector may wrap through north."""
    b, start, end = b % 360.0, start % 360.0, end % 360.0
    if start <= end:
        return start <= b < end
    return b >= start or b < end


def gateway_of(b: float, gateways: dict) -> str:
    hits = [g for g, s in gateways.items() if in_sector(b, s["bearing_from"], s["bearing_to"])]
    if len(hits) != 1:
        raise ValueError(f"bearing {b:.1f} falls in {len(hits)} sectors; sectors must tile the circle")
    return hits[0]


def gateway_shares(workplaces: list[dict], centroids: list[dict], origin: tuple[float, float],
                   gateways: dict) -> dict:
    """Share of car/taxi commuters by gateway. Workplaces with no matching planning-area centroid are left out
    and reported."""
    xy = {c["planning_area"].upper(): (float(c["x"]), float(c["y"])) for c in centroids}
    totals = {g: 0.0 for g in gateways}
    rows, unmatched = [], []
    for w in workplaces:
        name = w["workplace_planning_area"].strip()
        n = float(w["car_or_taxi_commuters"])
        if name.upper() not in xy:
            unmatched.append({"workplace": name, "commuters": n})
            continue
        b = bearing(origin[0], origin[1], *xy[name.upper()])
        g = gateway_of(b, gateways)
        totals[g] += n
        rows.append({"workplace": name, "commuters": n, "bearing_deg": b, "gateway": g})
    matched = sum(totals.values())
    return {"shares": {g: v / matched for g, v in totals.items()}, "matched_commuters": matched,
            "unmatched": unmatched, "rows": rows}
