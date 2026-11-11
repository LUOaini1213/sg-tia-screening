"""Public Transport Accessibility Level, following LTA TIA Guidelines (2019) Annex H, steps 1 to 7.

Annex H wants walk times over a walking network. This module takes walk distances as given; the pipeline
supplies straight-line distance times a detour factor, which makes the result indicative only.
"""
from __future__ import annotations

MAX_WALK_M = {"bus": 400.0, "rail": 800.0}          # Annex H step 1
MODAL_PREFERENCE_MIN = {"bus": 1.5, "rail": 0.83}   # Annex H step 3
WALK_SPEED_M_PER_MIN = 80.0                         # Annex H step 1: 400 m = 5 min, 800 m = 10 min
# Annex H step 7 table: (upper bound of the access index, PTAL)
BANDS = [(0.0, "0"), (2.5, "1a"), (5.0, "1b"), (10.0, "2"), (15.0, "3"), (20.0, "4"), (25.0, "5"), (40.0, "6"),
         (55.0, "7"), (70.0, "8")]


def scheduled_waiting_time(per_hour: float) -> float:
    """Step 2: SWT = 0.5 x (60 / frequency), minutes."""
    return 0.5 * 60.0 / per_hour


def equivalent_doorstep_frequency(walk_min: float, per_hour: float, mode: str) -> float:
    """Steps 3 to 5: AWT = SWT + modal preference; TAT = WT + AWT; EDF = 0.5 x (60 / TAT)."""
    awt = scheduled_waiting_time(per_hour) + MODAL_PREFERENCE_MIN[mode]
    return 0.5 * 60.0 / (walk_min + awt)


def band(access_index: float) -> str:
    for upper, name in BANDS:
        if access_index <= upper:
            return name
    return "9"


def access_index(services: list[dict], walk_speed: float = WALK_SPEED_M_PER_MIN) -> dict:
    """Step 6. services: dicts with service, mode ('bus' or 'rail'), sap (stop or station id), walk_m, per_hour.
    Each service is counted once, at the service access point with the shortest walk. Within each access point
    the service with the highest EDF has weight 1 and the others 0.5."""
    best: dict[str, dict] = {}
    for s in services:
        if s["per_hour"] <= 0 or s["walk_m"] > MAX_WALK_M[s["mode"]]:
            continue
        if s["service"] not in best or s["walk_m"] < best[s["service"]]["walk_m"]:
            best[s["service"]] = s
    rows = []
    for s in best.values():
        edf = equivalent_doorstep_frequency(s["walk_m"] / walk_speed, s["per_hour"], s["mode"])
        rows.append({**s, "edf": edf})
    by_sap: dict[str, list[dict]] = {}
    for r in rows:
        by_sap.setdefault(r["sap"], []).append(r)
    total = 0.0
    for lst in by_sap.values():
        lst.sort(key=lambda r: -r["edf"])
        for i, r in enumerate(lst):
            r["weight"] = 1.0 if i == 0 else 0.5
            r["ai"] = r["edf"] * r["weight"]
            total += r["ai"]
    return {"access_index": total, "ptal": band(total), "services": sorted(rows, key=lambda r: -r["ai"])}
