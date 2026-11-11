"""Signalised-junction capacity: saturation flow, Webster timing, degree of saturation, delay and queue.

A transparent critical-movement method, not SIDRA. Every lane group is served by exactly one phase and all
right turns are protected, so there is no opposed-turn or overlap modelling.

References
  Webster, F.V. (1958). Traffic Signal Settings. Road Research Technical Paper No. 39, HMSO.
  TRB (2000). Highway Capacity Manual 2000, Chapter 16.
  Akcelik, R. (1981). Traffic Signals: Capacity and Timing Analysis. ARRB Research Report ARR 123.
  LTA (2019). Transport Impact Assessment Guidelines for Developments, section 5.4.
"""
from __future__ import annotations

import math

from . import params as P


# ---------------------------------------------------------------- saturation flow
def turn_factor(turns: dict[str, tuple[str, float]]) -> float:
    """Saturation-flow adjustment for a lane group.

    turns maps movement id -> (turn type, flow). An exclusive left-turn group gets 0.85, an exclusive protected
    right-turn group 0.95, a through group 1.0. A group that mixes left turns with through traffic gets
    1 - 0.15 P_left, where P_left is the left-turning share of the group's flow (HCM 2000 Exhibit 16-7, mirrored
    for left-hand traffic).
    """
    kinds = {t for t, _ in turns.values()}
    if kinds == {"through"}:
        return 1.0
    if kinds == {"left"}:
        return P.F_LEFT_EXCLUSIVE
    if kinds == {"right"}:
        return P.F_RIGHT_PROTECTED
    if kinds == {"left", "through"}:
        total = sum(q for _, q in turns.values())
        p_left = sum(q for t, q in turns.values() if t == "left") / total if total > 0 else 0.0
        return 1.0 - P.F_LEFT_SHARED_SLOPE * p_left
    raise ValueError(f"unsupported lane-group mix: {sorted(kinds)}")


def saturation_flow(lanes: int, base_per_lane: float, f_turn: float) -> float:
    """s = N * s0 * f (pcu/h). Flows are already in pcu, so there is no heavy-vehicle factor."""
    return lanes * base_per_lane * f_turn


# ---------------------------------------------------------------- timing
def webster_optimum_cycle(lost_time: float, y_sum: float) -> float:
    """Webster (1958): C0 = (1.5 L + 5) / (1 - Y). Infinite when Y >= 1."""
    if y_sum >= 1.0:
        return math.inf
    return (1.5 * lost_time + 5.0) / (1.0 - y_sum)


def choose_cycle(lost_time: float, y_sum: float, cmin: float = P.CYCLE_MIN_S, cmax: float = P.CYCLE_MAX_S,
                 step: float = P.CYCLE_STEP_S) -> float:
    """Webster's optimum, rounded up to the step and held inside the LTA guide range of 90 to 150 s."""
    c0 = webster_optimum_cycle(lost_time, y_sum)
    if math.isinf(c0):
        return cmax
    c = math.ceil(c0 / step - 1e-9) * step
    return min(max(c, cmin), cmax)


def ped_min_green(crossing_m: float) -> float:
    """HCM 2000 Eq. 16-2 without the pedestrian-volume term: G_p = 3.2 + L / S_p."""
    return P.PED_START_S + crossing_m / P.PED_SPEED_M_S


def green_splits(cycle: float, lost_time: float, y_crit: list[float], g_min: list[float]) -> list[float]:
    """Effective greens that equalise the degree of saturation of the critical lane groups (Webster):
    g_i = (C - L) y_i / Y. A phase whose share falls below its minimum green is fixed at the minimum and the
    remaining green is shared among the other phases in proportion to their y_i."""
    n = len(y_crit)
    avail = cycle - lost_time
    if sum(g_min) > avail + 1e-9:
        raise ValueError("minimum greens do not fit in the cycle")
    fixed: dict[int, float] = {}
    while True:
        free = [i for i in range(n) if i not in fixed]
        rest = avail - sum(fixed.values())
        y_free = sum(y_crit[i] for i in free)
        g = dict(fixed)
        for i in free:
            g[i] = rest * (y_crit[i] / y_free) if y_free > 0 else rest / len(free)
        short = [i for i in free if g[i] < g_min[i] - 1e-9]
        if not short:
            return [g[i] for i in range(n)]
        for i in short:
            fixed[i] = g_min[i]


def critical_xc(y_sum: float, cycle: float, lost_time: float) -> float:
    """Critical degree of saturation of the junction, X_c = Y C / (C - L) (HCM 2000 Eq. 16-8)."""
    return y_sum * cycle / (cycle - lost_time)


# ---------------------------------------------------------------- performance
def capacity(sat_flow: float, green: float, cycle: float) -> float:
    """c = s g / C (pcu/h)."""
    return sat_flow * green / cycle


def degree_of_saturation(flow: float, sat_flow: float, green: float, cycle: float) -> float:
    """x = q / c = q C / (s g)."""
    return flow / capacity(sat_flow, green, cycle)


def webster_delay(cycle: float, green: float, flow: float, sat_flow: float) -> float:
    """Webster's (1958) average delay per vehicle in seconds, for x < 1:

        d = C (1 - lam)^2 / (2 (1 - lam x)) + x^2 / (2 q (1 - x)) - 0.65 (C / q^2)^(1/3) x^(2 + 5 lam)

    with lam = g / C and q in vehicles per second.
    """
    lam = green / cycle
    x = degree_of_saturation(flow, sat_flow, green, cycle)
    if x >= 1.0:
        raise ValueError("Webster's delay formula is only valid for x < 1")
    q = flow / 3600.0
    uniform = cycle * (1.0 - lam) ** 2 / (2.0 * (1.0 - lam * x))
    random = x ** 2 / (2.0 * q * (1.0 - x))
    correction = 0.65 * (cycle / q ** 2) ** (1.0 / 3.0) * x ** (2.0 + 5.0 * lam)
    return uniform + random - correction


def hcm_delay(cycle: float, green: float, flow: float, sat_flow: float, period_h: float = P.ANALYSIS_PERIOD_H,
              k: float = P.HCM_K_PRETIMED, i_up: float = P.HCM_I_ISOLATED) -> tuple[float, float]:
    """HCM 2000 control delay components (s/veh), valid above capacity as well:

        d1 = 0.5 C (1 - g/C)^2 / (1 - min(1, X) g/C)                       (Eq. 16-11)
        d2 = 900 T [ (X - 1) + sqrt( (X - 1)^2 + 8 k I X / (c T) ) ]       (Eq. 16-12)

    Progression factor 1 and no initial queue, so control delay = d1 + d2.
    """
    lam = green / cycle
    cap = capacity(sat_flow, green, cycle)
    x = flow / cap
    d1 = 0.5 * cycle * (1.0 - lam) ** 2 / (1.0 - min(1.0, x) * lam)
    d2 = 900.0 * period_h * ((x - 1.0) + math.sqrt((x - 1.0) ** 2 + 8.0 * k * i_up * x / (cap * period_h)))
    return d1, d2


def overflow_queue(flow: float, sat_flow: float, green: float, cycle: float,
                   period_h: float = P.ANALYSIS_PERIOD_H) -> float:
    """Akcelik's average overflow queue (pcu) left at the end of green:

        N0 = (Q T / 4) [ z + sqrt( z^2 + 12 (x - x0) / (Q T) ) ]  for x > x0, else 0
        z = x - 1,  x0 = 0.67 + s g / 600   (s in pcu/s, g in s),  Q = capacity in pcu/h

    Written from the commonly reproduced form of ARR 123; not checked against the original report.
    """
    cap = capacity(sat_flow, green, cycle)
    x = flow / cap
    x0 = 0.67 + (sat_flow / 3600.0) * green / 600.0
    if x <= x0:
        return 0.0
    z = x - 1.0
    qt = cap * period_h
    return qt / 4.0 * (z + math.sqrt(z * z + 12.0 * (x - x0) / qt))


def queue_at_start_of_green(flow: float, sat_flow: float, green: float, cycle: float) -> float:
    """Overflow queue plus the arrivals during the effective red, in pcu. A screening figure; it is not SIDRA's
    95th-percentile back of queue."""
    return overflow_queue(flow, sat_flow, green, cycle) + flow / 3600.0 * (cycle - green)


def cycles_to_clear(flow: float, sat_flow: float, green: float, cycle: float) -> float:
    """Queue at the start of green divided by what one green can discharge. A vehicle joining the back of that
    queue needs about this many cycles. Used as a proxy for LTA's 'clear the junction within three cycles'."""
    return queue_at_start_of_green(flow, sat_flow, green, cycle) / (sat_flow / 3600.0 * green)


def level_of_service(delay: float) -> str:
    for bound, grade in P.LOS_BOUNDS:
        if delay <= bound:
            return grade
    return "F"


# ---------------------------------------------------------------- junction
def crossing_length(lanes: int, lane_width: float, median: float) -> float:
    return lanes * lane_width + (median if lanes >= 4 else 0.0)


def analyse_junction(jcfg: dict, volumes: dict[str, float], defaults: dict, timing: dict | None = None,
                     cycle: float | None = None, peak_flow_factor: float = P.PEAK_FLOW_FACTOR) -> dict:
    """Analyse one junction.

    jcfg     one entry of config/junctions.json
    volumes  movement id -> hourly volume in pcu/h
    timing   None to optimise (Webster cycle and splits), or {"cycle": C, "greens": {phase id: effective green}}
             to evaluate a fixed plan
    cycle    with timing=None, fix the cycle time and optimise the splits only

    Design flow rate = hourly volume / peak flow factor (LTA guide value 0.95).
    """
    phases = [p["id"] for p in jcfg["phases"]]
    lost = defaults["lost_time_per_phase_s"] * len(phases)
    groups = []
    for lg in jcfg["lane_groups"]:
        turns = {m: (t, volumes.get(m, 0.0)) for m, t in lg["movements"].items()}
        q = sum(v for _, v in turns.values()) / peak_flow_factor
        base = (defaults["sat_flow_arterial_pcu_per_h_lane"] if lg["class"] == "arterial"
                else defaults["sat_flow_minor_pcu_per_h_lane"])
        f = turn_factor(turns)
        s = saturation_flow(lg["lanes"], base, f)
        groups.append({"id": lg["id"], "desc": lg.get("desc", ""), "phase": lg["phase"], "lanes": lg["lanes"],
                       "volume": sum(v for _, v in turns.values()), "flow": q, "f_turn": f, "sat_flow": s,
                       "y": q / s, "upstream_link_m": lg.get("upstream_link_m")})
    y_crit = [max(g["y"] for g in groups if g["phase"] == ph) for ph in phases]
    y_sum = sum(y_crit)
    g_min = []
    for p in jcfg["phases"]:
        ped = (ped_min_green(crossing_length(p["ped_crossing_lanes"], defaults["lane_width_m"], defaults["median_m"]))
               if p.get("ped_crossing_lanes") else 0.0)
        g_min.append(max(P.MIN_GREEN_VEHICLE_S, ped))
    if timing is None:
        if cycle is None:
            cycle = choose_cycle(lost, y_sum)
        greens = green_splits(cycle, lost, y_crit, g_min)
    else:
        cycle = timing["cycle"]
        greens = [timing["greens"][ph] for ph in phases]
    green_of = dict(zip(phases, greens))
    tot_flow = tot_delay = 0.0
    for g in groups:
        gr = green_of[g["phase"]]
        d1, d2 = hcm_delay(cycle, gr, g["flow"], g["sat_flow"])
        q_sog = queue_at_start_of_green(g["flow"], g["sat_flow"], gr, cycle)
        g.update({
            "green": gr, "capacity": capacity(g["sat_flow"], gr, cycle),
            "x": degree_of_saturation(g["flow"], g["sat_flow"], gr, cycle),
            "delay": d1 + d2, "d1": d1, "d2": d2, "los": level_of_service(d1 + d2),
            "queue_pcu": q_sog, "queue_m_per_lane": q_sog / g["lanes"] * P.QUEUE_SPACE_M_PER_PCU,
            "cycles_to_clear": cycles_to_clear(g["flow"], g["sat_flow"], gr, cycle),
        })
        g["spillback"] = bool(g["upstream_link_m"] and g["queue_m_per_lane"] > g["upstream_link_m"])
        tot_flow += g["flow"]
        tot_delay += g["flow"] * g["delay"]
    delay = tot_delay / tot_flow if tot_flow > 0 else 0.0
    worst = max(groups, key=lambda g: g["x"])
    return {
        "id": jcfg["id"], "name": jcfg["name"], "cycle": cycle, "lost_time": lost,
        "phases": phases, "greens": green_of, "g_min": dict(zip(phases, g_min)), "y_crit": dict(zip(phases, y_crit)),
        "y_sum": y_sum, "xc": critical_xc(y_sum, cycle, lost), "delay": delay, "los": level_of_service(delay),
        "max_x": worst["x"], "max_x_group": worst["id"],
        "max_cycles_to_clear": max(g["cycles_to_clear"] for g in groups),
        "lane_groups": groups,
        "timing": {"cycle": cycle, "greens": green_of},
    }
