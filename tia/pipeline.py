"""Run the whole assessment from config/ and data/inputs/ and return one results dictionary."""
from __future__ import annotations

import copy
import csv
import json
import math
from pathlib import Path

from . import distribution, network, ptal, signal, tcp, tripgen
from . import params as P

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data" / "inputs"
CONFIG = ROOT / "config"

SCENARIOS = {
    "existing": "Existing {base}: synthetic background + scheduled buses, timings optimised",
    "future_base": "Future base {open}: background growth + committed developments, timings optimised",
    "future_dev_fixed": "Future {open} with development, future-base timings kept",
    "future_dev_opt": "Future {open} with development, cycle and splits re-optimised",
}


def read_csv(name: str) -> list[dict]:
    with open(INPUTS / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load() -> dict:
    site = read_json(INPUTS / "site.geojson")["features"][0]["properties"]
    return {
        "study": read_json(CONFIG / "study.json"),
        "junctions": read_json(CONFIG / "junctions.json"),
        "baseline": read_json(CONFIG / "baseline_synthetic.json"),
        "site": site,
        "context": read_json(INPUTS / "site_context.json"),
        "condo_mode": read_csv("census_condo_mode.csv"),
        "condo_households": read_csv("census_condo_households.csv")[0],
        "workplaces": read_csv("census_workplace_car.csv"),
        "centroids": read_csv("workplace_pa_centroids.csv"),
        "bus_profile": read_csv("bus_hourly_profile.csv"),
        "bus_services": read_csv("bus_services.csv"),
        "bus_stops": read_csv("bus_stops.csv"),
        "mrt_exits": read_csv("mrt_exits.csv"),
        "signals": read_csv("osm_signals.csv"),
        "speedbands": read_csv("speedbands_summary.csv"),
        "roads": read_json(INPUTS / "osm_roads.geojson")["features"],
    }


# ---------------------------------------------------------------- trip generation
def trip_generation(d: dict) -> dict:
    tg = d["study"]["trip_generation"]
    units = d["study"]["site"]["estimated_units"]
    shares = tripgen.mode_shares(d["condo_mode"])
    emp = tripgen.employed_per_household(d["condo_households"])
    am = tripgen.peak_hour_share(d["bus_profile"], "tap_in", tuple(tg["am_window_hours"]),
                                 tuple(tg["am_peak_search_hours"]))
    pm = tripgen.peak_hour_share(d["bus_profile"], "tap_out", tuple(tg["pm_window_hours"]),
                                 tuple(tg["pm_peak_search_hours"]))
    ref = tg["benchmarks"]["TPDM R(B) 100 m2 mean"]
    am_ratio = ref["am_att"] / ref["am_gen"]
    pm_ratio = ref["pm_gen"] / ref["pm_att"]
    fp = tripgen.first_principles(units, tg["occupancy"], emp, shares, am["share"], pm["share"],
                                  tg["car_occupancy_commute"], am_ratio, pm_ratio)
    bench = {name: tripgen.from_rates(units, r) for name, r in tg["benchmarks"].items()}
    committed_units = sum(c["units"] for c in d["study"]["committed_developments"])
    return {
        "units": units, "gfa_per_unit_m2": d["study"]["site"]["max_gfa_m2"] / units,
        "employed_per_household": emp, "mode_shares": shares, "am_profile": am, "pm_profile": pm,
        "am_att_per_gen": am_ratio, "pm_gen_per_att": pm_ratio,
        "adopted": fp, "benchmarks": bench, "benchmark_rates": tg["benchmarks"],
        "committed_units": committed_units,
        "committed_pcu": tripgen.scale_by_units(fp["pcu"], units, committed_units),
        "tia_required_by_units": units >= P.TIA_THRESHOLD_CONDO_UNITS,
        "exceeds_200_pcu": max(fp["pcu"]["AM"]["out"], fp["pcu"]["AM"]["in"], fp["pcu"]["PM"]["out"],
                               fp["pcu"]["PM"]["in"]) > P.TIA_THRESHOLD_PCU_PER_HR,
    }


def trip_distribution(d: dict) -> dict:
    origin = tuple(d["site"]["centroid_svy21"])
    return distribution.gateway_shares(d["workplaces"], d["centroids"], origin,
                                       d["study"]["distribution"]["gateways"])


# ---------------------------------------------------------------- junction scenarios
def scenario_volumes(d: dict, peak: str, shares: dict, site_pcu: dict, committed_pcu: dict,
                     scale: float = 1.0) -> dict:
    """Movement volumes (pcu/h) of every scenario and of every component."""
    a = d["study"]["assessment"]
    paths = {k: v for k, v in d["junctions"]["paths"].items() if not k.startswith("_")}
    bg = network.synthetic_baseline(d["baseline"], peak, scale)
    buses = network.bus_flows(d["junctions"]["junctions"], d["bus_services"], peak)
    bus_pcu = network.bus_pcu(buses)
    growth = network.growth_factor(a["background_growth_per_year"], a["opening_year"] - a["base_year"])
    committed = network.assign(paths, shares, committed_pcu[peak]["out"], committed_pcu[peak]["in"])
    dev = network.assign(paths, shares, site_pcu[peak]["out"], site_pcu[peak]["in"])
    existing = network.combine((bg, 1.0), (bus_pcu, 1.0))
    future_base = network.combine((bg, growth), (bus_pcu, 1.0), (committed, 1.0))
    future_dev = network.combine((future_base, 1.0), (dev, 1.0))
    return {"components": {"synthetic_background": bg, "buses_per_hour": buses, "bus_pcu": bus_pcu,
                           "committed": committed, "development": dev},
            "growth_factor": growth,
            "existing": existing, "future_base": future_base, "future_dev": future_dev}


def analyse_scenarios(d: dict, vols: dict) -> dict:
    """The four scenarios at every junction."""
    defaults = d["junctions"]["defaults"]
    out = {}
    for j in d["junctions"]["junctions"]:
        jid = j["id"]
        ex = signal.analyse_junction(j, vols["existing"][jid], defaults)
        fb = signal.analyse_junction(j, vols["future_base"][jid], defaults)
        fd_fixed = signal.analyse_junction(j, vols["future_dev"][jid], defaults, timing=fb["timing"])
        fd_opt = signal.analyse_junction(j, vols["future_dev"][jid], defaults)
        out[jid] = {"existing": ex, "future_base": fb, "future_dev_fixed": fd_fixed, "future_dev_opt": fd_opt}
    return out


def lta_criteria(results: dict) -> list[dict]:
    """LTA TIA Guidelines s5.4 junction evaluation criteria, through the screening proxies of this study."""
    rows = []
    for peak, per_j in results.items():
        for jid, sc in per_j.items():
            fb = sc["future_base"]
            for name in ("future_dev_fixed", "future_dev_opt"):
                fd = sc[name]
                rows.append({
                    "peak": peak, "junction": jid, "scenario": name,
                    "max_cycles_to_clear": fd["max_cycles_to_clear"],
                    "clears_within_3_cycles": fd["max_cycles_to_clear"] <= P.LTA_MAX_CYCLES_TO_CLEAR,
                    "delay_increase_s": fd["delay"] - fb["delay"],
                    "delay_increase_cycles": (fd["delay"] - fb["delay"]) / fd["cycle"],
                    "delay_increase_under_1_cycle":
                        (fd["delay"] - fb["delay"]) < P.LTA_MAX_DELAY_INCREASE_CYCLES * fd["cycle"],
                })
    return rows


def scale_sensitivity(d: dict, shares: dict, site_pcu: dict, committed_pcu: dict) -> dict:
    """How the result depends on the unknown background level. The synthetic background is multiplied by a
    factor and the future scenarios are repeated at the longest cycle in the LTA guide range (150 s) with
    optimised splits, which is the most capacity the assumed layout can give. The headroom of a junction is the
    largest factor that keeps every lane group at or below the practical degree of saturation."""
    sens = d["study"]["sensitivity"]
    defaults = d["junctions"]["defaults"]
    grid = sens["scale_grid"]
    n = int(round((grid["to"] - grid["from"]) / grid["step"]))
    scales = [round(grid["from"] + i * grid["step"], 4) for i in range(n + 1)]
    sweep_rows, headroom = [], {}
    for peak in d["study"]["assessment"]["peaks"]:
        closed = set()
        for sc in scales:
            vols = scenario_volumes(d, peak, shares, site_pcu, committed_pcu, scale=sc)
            for j in d["junctions"]["junctions"]:
                for name, key in (("future_base", "future_base"), ("future_dev", "future_dev")):
                    r = signal.analyse_junction(j, vols[key][j["id"]], defaults, cycle=P.CYCLE_MAX_S)
                    k = (peak, j["id"], name)
                    if k not in closed:
                        if r["max_x"] <= sens["practical_x"]:
                            headroom[k] = sc
                        else:
                            closed.add(k)
                    sweep_rows.append({"peak": peak, "junction": j["id"], "scenario": name, "scale": sc,
                                       "cycle": r["cycle"], "xc": r["xc"], "max_x": r["max_x"],
                                       "delay": r["delay"], "los": r["los"]})
    table = []
    for peak in d["study"]["assessment"]["peaks"]:
        for j in d["junctions"]["junctions"]:
            table.append({"peak": peak, "junction": j["id"],
                          "future_base": headroom.get((peak, j["id"], "future_base")),
                          "future_dev": headroom.get((peak, j["id"], "future_dev"))})
    return {"practical_x": sens["practical_x"], "cycle": P.CYCLE_MAX_S, "grid": grid, "sweep": sweep_rows,
            "headroom": table, "table_scales": d["baseline"]["scale_sweep"]}


def rate_sensitivity(d: dict, shares: dict, tg: dict) -> list[dict]:
    """Repeat the with-development scenario with the published benchmark rates instead of the adopted ones.
    The committed developments use the same rates per unit."""
    defaults = d["junctions"]["defaults"]
    cases = {"Adopted (first principles)": tg["adopted"]["pcu"]}
    cases.update(tg["benchmarks"])
    rows = []
    for case, pcu in cases.items():
        committed = tripgen.scale_by_units(pcu, tg["units"], tg["committed_units"])
        for peak in d["study"]["assessment"]["peaks"]:
            vols = scenario_volumes(d, peak, shares, pcu, committed)
            for j in d["junctions"]["junctions"]:
                fb = signal.analyse_junction(j, vols["future_base"][j["id"]], defaults)
                fd = signal.analyse_junction(j, vols["future_dev"][j["id"]], defaults)
                rows.append({"case": case, "peak": peak, "junction": j["id"],
                             "site_out": pcu[peak]["out"], "site_in": pcu[peak]["in"],
                             "max_x_future_base": fb["max_x"], "max_x_future_dev_opt": fd["max_x"],
                             "delay_future_base": fb["delay"], "delay_future_dev_opt": fd["delay"]})
    return rows


def chuan_lane_sensitivity(d: dict, shares: dict, site_pcu: dict, committed_pcu: dict) -> list[dict]:
    """J1 with all southern-gateway traffic of the three Chuan Grove sites moved to Chuan Lane, the public road
    in the OSM extract that joins Chuan Grove to Lorong Chuan south of J1. The main analysis sends every trip
    through J1. The unsignalised Chuan Lane / Lorong Chuan junction itself is not analysed."""
    alt = copy.deepcopy(d)
    alt["junctions"]["paths"]["S"] = {
        way: [[jid, mv] for jid, mv in path if jid != "J1"] for way, path in d["junctions"]["paths"]["S"].items()}
    rows = []
    for case, dd in (("all trips through J1 (adopted)", d), ("southern trips by Chuan Lane", alt)):
        for peak in d["study"]["assessment"]["peaks"]:
            vols = scenario_volumes(dd, peak, shares, site_pcu, committed_pcu)
            res = analyse_scenarios(dd, vols)["J1"]
            rows.append({"case": case, "peak": peak, "junction": "J1",
                         "development_pcu_h": sum(vols["components"]["development"]["J1"].values()),
                         "max_x_future_base": res["future_base"]["max_x"],
                         "max_x_future_dev_fixed": res["future_dev_fixed"]["max_x"],
                         "max_x_future_dev_opt": res["future_dev_opt"]["max_x"]})
    return rows


# ---------------------------------------------------------------- PTAL
def ptal_assessment(d: dict) -> dict:
    cfg = d["study"]["ptal"]
    cx, cy = d["site"]["centroid_svy21"]
    stops = {s["code"]: math.hypot(float(s["x"]) - cx, float(s["y"]) - cy) for s in d["bus_stops"]}
    exits = sorted(((math.hypot(float(e["x"]) - cx, float(e["y"]) - cy), e) for e in d["mrt_exits"]),
                   key=lambda t: t[0])
    out = {}
    for label, detour in (("with_detour_factor", cfg["walk_detour_factor"]), ("straight_line", 1.0)):
        services = []
        for s in d["bus_services"]:
            per_hour = network.headway_to_buses_per_hour(s["am_peak_freq_min"])
            for code in filter(None, s["stops_within_1200m"].split(";")):
                services.append({"service": s["service"], "mode": "bus", "sap": code,
                                 "walk_m": stops[code] * detour, "per_hour": per_hour})
        seen = set()
        for dist, e in exits:
            if e["station"] in seen:
                continue
            seen.add(e["station"])
            services.append({"service": f"rail at {e['station'].title()}", "mode": "rail",
                             "sap": e["station"], "walk_m": dist * detour,
                             "per_hour": cfg["rail_trains_per_hour"], "exit": e["exit"]})
        res = ptal.access_index(services, cfg["walk_speed_m_per_min"])
        res["detour_factor"] = detour
        out[label] = res
    out["nearest_bus_stop_crow_fly_m"] = min(stops.values())
    out["nearest_mrt_exit_crow_fly_m"] = exits[0][0]
    out["nearest_mrt_exit"] = f"{exits[0][1]['station'].title()} {exits[0][1]['exit']}"
    return out


def ptal_sensitivity(d: dict) -> list[dict]:
    """The PTAL under other values of its two assumed inputs, rail frequency and walking detour factor."""
    base = d["study"]["ptal"]
    rows = []
    for tph, detour in ((base["rail_trains_per_hour"], 1.0), (base["rail_trains_per_hour"], 1.1),
                        (base["rail_trains_per_hour"], 1.3), (base["rail_trains_per_hour"], 1.5),
                        (15, 1.0), (15, 1.3)):
        alt = {**d, "study": {**d["study"], "ptal": {**base, "rail_trains_per_hour": tph,
                                                     "walk_detour_factor": detour}}}
        r = ptal_assessment(alt)["with_detour_factor"]
        rows.append({"walk_detour_factor": detour, "rail_trains_per_hour": tph,
                     "access_index": r["access_index"], "ptal": r["ptal"]})
    return rows


# ---------------------------------------------------------------- TCP
def tcp_route(d: dict) -> list[tuple[float, float]]:
    """The approach route as one polyline in SVY21: the listed OSM ways joined end to end."""
    by_id = {f["properties"]["osm_way_id"]: f["properties"]["svy21"] for f in d["roads"]}
    pts: list[tuple[float, float]] = []
    for wid in d["study"]["tcp"]["route_osm_way_ids"]:
        seg = [tuple(p) for p in by_id[wid]]
        if pts and math.dist(pts[-1], seg[0]) > 1.0:
            raise ValueError(f"OSM way {wid} does not continue the TCP route")
        pts.extend(seg if not pts else seg[1:])
    return pts


def tcp_plan(d: dict, results: dict, vols: dict) -> dict:
    cfg = d["study"]["tcp"]
    by_id = {f["properties"]["osm_way_id"]: f["properties"]["svy21"] for f in d["roads"]}
    route = tcp_route(d)
    total = tcp.polyline_length(route)
    carriageway = tcp.polyline_length([tuple(p) for p in by_id[cfg["closed_carriageway_osm_way_id"]]])
    offset = total - carriageway
    work_start = offset + cfg["work_area_start_on_carriageway_m"]
    lay = tcp.layout(cfg["design_speed_kmh"], work_start, cfg["work_area_length_m"], cfg["road_class"])
    demand, queue = {}, {}
    for peak in d["study"]["assessment"]["peaks"]:
        v = vols[peak]["future_base"]["J1"]
        demand[peak] = v.get("CG_L", 0.0) + v.get("CG_R", 0.0)
        groups = {g["id"]: g for g in results[peak]["J1"]["future_base"]["lane_groups"]}
        queue[peak] = max(groups["CG_L"]["queue_m_per_lane"], groups["CG_R"]["queue_m_per_lane"])
    chk = tcp.checks(lay, total, total, demand, cfg["work_zone_lane_capacity_pcu_per_h"], queue)
    pts = {k: tcp.point_at(route, s) for k, s in lay["stations"].items()}
    # where Chuan Lane joins the affected carriageway: the shared OSM vertex
    lane_vertices = {tuple(p) for p in by_id[cfg["side_road_osm_way_id"]]}
    join = max(i for i, p in enumerate(route) if p in lane_vertices)
    return {"layout": lay, "route_length_m": total, "carriageway_start_chainage_m": offset,
            "stop_line_chainage_m": total, "chuan_lane_chainage_m": tcp.polyline_length(route[:join + 1]),
            "demand_pcu_h": demand, "queue_m": queue, "checks": chk,
            "station_points": {k: {"x": p[0], "y": p[1], "heading_rad": p[2]} for k, p in pts.items()},
            "signs": [{"id": s, "sign": n, "basis": b} for s, n, b in tcp.SIGNS],
            "peak_hours": tcp.PEAK_HOURS}


# ---------------------------------------------------------------- existing conditions
def speedband_summary(d: dict) -> list[dict]:
    """Observed DataMall speed bands near each junction in the 08:00 and 18:00 hours (weekdays)."""
    rows = []
    keys = sorted({(r["junction"], r["road"]) for r in d["speedbands"]})
    for jid, road in keys:
        row = {"junction": jid, "road": road.title()}
        for label, hour in (("am", 8), ("pm", 18)):
            sel = [r for r in d["speedbands"] if r["junction"] == jid and r["road"] == road
                   and int(r["hour"]) == hour]
            n = sum(int(r["n_samples"]) for r in sel)
            if n:
                row[f"{label}_n"] = n
                row[f"{label}_days"] = max(int(r["n_days"]) for r in sel)
                row[f"{label}_min"] = sum(float(r["mean_band_min_kmh"]) * int(r["n_samples"]) for r in sel) / n
                row[f"{label}_max"] = sum(float(r["mean_band_max_kmh"]) * int(r["n_samples"]) for r in sel) / n
                row[f"{label}_slow_share"] = sum(float(r["share_band_1_or_2"]) * int(r["n_samples"])
                                                 for r in sel) / n
        rows.append(row)
    return rows


# ---------------------------------------------------------------- everything
def run() -> dict:
    d = load()
    tg = trip_generation(d)
    dist = trip_distribution(d)
    shares = dist["shares"]
    site_pcu, committed_pcu = tg["adopted"]["pcu"], tg["committed_pcu"]
    vols, results = {}, {}
    for peak in d["study"]["assessment"]["peaks"]:
        vols[peak] = scenario_volumes(d, peak, shares, site_pcu, committed_pcu)
        results[peak] = analyse_scenarios(d, vols[peak])
    return {
        "inputs": d, "trip_generation": tg, "distribution": dist, "volumes": vols, "junctions": results,
        "criteria": lta_criteria(results),
        "scale_sensitivity": scale_sensitivity(d, shares, site_pcu, committed_pcu),
        "rate_sensitivity": rate_sensitivity(d, shares, tg),
        "chuan_lane": chuan_lane_sensitivity(d, shares, site_pcu, committed_pcu),
        "ptal": ptal_assessment(d),
        "ptal_sensitivity": ptal_sensitivity(d),
        "tcp": tcp_plan(d, results, vols),
        "speedbands": speedband_summary(d),
    }
