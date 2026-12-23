"""Write results/ (CSV and JSON) and render REPORT.md and README.md from the results dictionary."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from . import params as P

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
SCEN_LABEL = {"existing": "Existing 2026", "future_base": "Future base 2032",
              "future_dev_fixed": "With development, base timings", "future_dev_opt": "With development, re-optimised"}
GATEWAY_ORDER = ["S", "W", "E", "SE"]


def f0(x):
    return f"{x:,.0f}"


def f1(x):
    return f"{x:,.1f}"


def f2(x):
    return f"{x:.2f}"


def pct(x):
    return f"{100 * x:.0f}%"


def _csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})


def _round(o):
    if isinstance(o, float):
        return round(o, 4)
    if isinstance(o, dict):
        return {str(k): _round(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_round(v) for v in o]
    return o


def _json(path: Path, obj) -> None:
    path.write_text(json.dumps(_round(obj), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def table(header: list[str], rows: list[list], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(header) - 1)
    sep = ["---:" if a == "r" else "---" for a in align]
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join(sep) + " |"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


# ------------------------------------------------------------------ results files
def write_results(R: dict) -> dict:
    tg, dist = R["trip_generation"], R["distribution"]
    lg_rows, vol_rows = [], []
    for peak, per_j in R["junctions"].items():
        for jid, sc in per_j.items():
            for name, r in sc.items():
                for g in r["lane_groups"]:
                    lg_rows.append({"peak": peak, "junction": jid, "scenario": name, "cycle_s": r["cycle"],
                                    "lane_group": g["id"], "phase": g["phase"], "lanes": g["lanes"],
                                    "volume_pcu_h": g["volume"], "flow_rate_pcu_h": g["flow"],
                                    "sat_flow_pcu_h": g["sat_flow"], "eff_green_s": g["green"],
                                    "capacity_pcu_h": g["capacity"], "x": g["x"], "delay_s": g["delay"],
                                    "los": g["los"], "queue_m_per_lane": g["queue_m_per_lane"],
                                    "cycles_to_clear": g["cycles_to_clear"],
                                    "spills_upstream": g["spillback"]})
        vols = R["volumes"][peak]
        comps = vols["components"]
        for j in R["inputs"]["junctions"]["junctions"]:
            jid = j["id"]
            mvs = sorted(set(vols["future_dev"][jid]) | set(comps["synthetic_background"].get(jid, {})))
            for mv in mvs:
                vol_rows.append({
                    "peak": peak, "junction": jid, "movement": mv,
                    "synthetic_background_2026": comps["synthetic_background"].get(jid, {}).get(mv, 0.0),
                    "buses_per_hour": comps["buses_per_hour"].get(jid, {}).get(mv, 0.0),
                    "bus_pcu": comps["bus_pcu"].get(jid, {}).get(mv, 0.0),
                    "committed_developments": comps["committed"].get(jid, {}).get(mv, 0.0),
                    "development": comps["development"].get(jid, {}).get(mv, 0.0),
                    "existing_total": vols["existing"][jid].get(mv, 0.0),
                    "future_base_total": vols["future_base"][jid].get(mv, 0.0),
                    "future_dev_total": vols["future_dev"][jid].get(mv, 0.0),
                    "signalised": mv not in j.get("slip_movements", []),
                })
    _csv(RESULTS / "junction_lane_groups.csv", lg_rows)
    _csv(RESULTS / "movement_volumes.csv", vol_rows)
    _csv(RESULTS / "lta_criteria.csv", R["criteria"])
    _csv(RESULTS / "background_scale_headroom.csv", R["scale_sensitivity"]["headroom"])
    _csv(RESULTS / "background_scale_sweep.csv", R["scale_sensitivity"]["sweep"])
    _csv(RESULTS / "trip_rate_sensitivity.csv", R["rate_sensitivity"])
    _csv(RESULTS / "chuan_lane_sensitivity.csv", R["chuan_lane"])
    _csv(RESULTS / "ptal_sensitivity.csv", R["ptal_sensitivity"])
    _csv(RESULTS / "distribution_by_workplace.csv",
         sorted(dist["rows"], key=lambda r: -r["commuters"]))
    _csv(RESULTS / "speedbands_near_junctions.csv", R["speedbands"])
    _json(RESULTS / "trip_generation.json", {
        "units": tg["units"], "gfa_per_unit_m2": tg["gfa_per_unit_m2"],
        "employed_per_household": tg["employed_per_household"], "mode_shares": tg["mode_shares"],
        "am_peak_hour": tg["am_profile"], "pm_peak_hour": tg["pm_profile"],
        "am_att_per_gen": tg["am_att_per_gen"], "pm_gen_per_att": tg["pm_gen_per_att"],
        "adopted": {k: v for k, v in tg["adopted"].items()},
        "benchmarks_pcu_h": tg["benchmarks"], "committed_units": tg["committed_units"],
        "committed_pcu_h": tg["committed_pcu"],
        "tia_required_by_units": tg["tia_required_by_units"],
    })
    _json(RESULTS / "distribution.json", {"shares": dist["shares"], "matched_commuters": dist["matched_commuters"],
                                         "unmatched": dist["unmatched"]})
    _json(RESULTS / "ptal.json", R["ptal"])
    tcp_out = {k: v for k, v in R["tcp"].items() if k != "station_points"}
    _json(RESULTS / "tcp.json", tcp_out)
    summary = summarise(R)
    _json(RESULTS / "summary.json", summary)
    return summary


def summarise(R: dict) -> dict:
    tg = R["trip_generation"]
    out = {
        "site_units": tg["units"],
        "trips_pcu_h": tg["adopted"]["pcu"],
        "committed_units": tg["committed_units"],
        "gateway_shares": R["distribution"]["shares"],
        "junctions": {},
        "criteria_all_pass_reoptimised": all(r["clears_within_3_cycles"] and r["delay_increase_under_1_cycle"]
                                             for r in R["criteria"] if r["scenario"] == "future_dev_opt"),
        "criteria_all_pass_base_timings": all(r["clears_within_3_cycles"] and r["delay_increase_under_1_cycle"]
                                              for r in R["criteria"] if r["scenario"] == "future_dev_fixed"),
        "headroom": R["scale_sensitivity"]["headroom"],
        "ptal": {k: {"access_index": v["access_index"], "ptal": v["ptal"]} for k, v in R["ptal"].items()
                 if isinstance(v, dict) and "ptal" in v},
        "chuan_lane": R["chuan_lane"],
        "ptal_sensitivity": R["ptal_sensitivity"],
        "tcp_checks_ok": all(c["ok"] for c in R["tcp"]["checks"]),
    }
    for peak, per_j in R["junctions"].items():
        for jid, sc in per_j.items():
            out["junctions"][f"{peak}_{jid}"] = {
                name: {"cycle": r["cycle"], "max_x": r["max_x"], "max_x_group": r["max_x_group"],
                       "delay": r["delay"], "los": r["los"], "max_cycles_to_clear": r["max_cycles_to_clear"]}
                for name, r in sc.items()}
    return out


# ------------------------------------------------------------------ REPORT.md
def render_report(R: dict) -> str:
    d, tg, dist = R["inputs"], R["trip_generation"], R["distribution"]
    st, site, ctx = d["study"], d["site"], d["context"]
    a = st["assessment"]
    fp = tg["adopted"]
    pcu = fp["pcu"]
    jn = {j["id"]: j for j in d["junctions"]["junctions"]}
    gws = st["distribution"]["gateways"]
    L = []
    add = L.append

    add("# Chuan Grove GLS site: screening-level Transport Impact Assessment\n")
    add("> **Screening study, not an LTA submission.** This is a personal learning project by a transport student. "
        "It follows the structure of LTA's *Transport Impact Assessment Guidelines for Developments* (2019 Edition) "
        "and its January 2020 Addendum, but it has not been scoped with, reviewed by or submitted to LTA, and it "
        "is not endorsed by a TIA consultancy director as the Addendum requires. **The background traffic volumes "
        "are synthetic**: no turning counts were surveyed. Conclusions are stated only as strongly as these inputs "
        "allow.\n")
    add("*Generated by `scripts/run_all.py` from `config/` and `data/inputs/`. Every number below is in "
        "[`results/`](results/).*\n")

    # 1 Summary
    add("## 1. Summary\n")
    hr = {(r["peak"], r["junction"]): r for r in R["scale_sensitivity"]["headroom"]}
    j1pm = R["junctions"]["PM"]["J1"]
    sbr_fixed = next(g for g in j1pm["future_dev_fixed"]["lane_groups"] if g["id"] == "SB_R")
    sbr_opt = next(g for g in j1pm["future_dev_opt"]["lane_groups"] if g["id"] == "SB_R")
    j3am = R["junctions"]["AM"]["J3"]
    cl = {r["peak"]: r for r in R["chuan_lane"] if r["case"].startswith("southern")}
    crit_fixed_ok = all(r["clears_within_3_cycles"] and r["delay_increase_under_1_cycle"]
                        for r in R["criteria"] if r["scenario"] == "future_dev_fixed")
    pts = {(r["walk_detour_factor"], r["rail_trains_per_hour"]): r for r in R["ptal_sensitivity"]}
    tph = st["ptal"]["rail_trains_per_hour"]
    add(f"- **Development.** URA's Chuan Grove site (2H2026 GLS Reserve List): {f0(st['site']['site_area_m2'])} m2, "
        f"maximum GFA {f0(st['site']['max_gfa_m2'])} m2, about {tg['units']} homes. At 700 or more condominium units "
        f"LTA's Annex A requires a TIA; three junctions put it in the Addendum's Type 1 class (five or fewer).")
    add(f"- **Trips.** Estimated from first principles with Census 2020 and DataMall data: "
        f"**{f0(pcu['AM']['out'])} pcu/h out and {f0(pcu['AM']['in'])} in during the AM peak hour, "
        f"{f0(pcu['PM']['out'])} out and {f0(pcu['PM']['in'])} in during the PM peak hour**. Hong Kong's published "
        f"rates give {f0(tg['benchmarks']['TPDM R(A) 80 m2 mean']['AM']['out'])} to "
        f"{f0(tg['benchmarks']['TPDM R(B) 100 m2 upper']['AM']['out'])} pcu/h out in the AM peak depending on the "
        f"parking class, so the adopted figure sits near the top of that range.")
    add(f"- **Distribution.** {pct(dist['shares']['S'])} of car trips use Lorong Chuan south towards Braddell "
        f"Road and the CTE, {pct(dist['shares']['W'])} Ang Mo Kio Avenue 1 west, {pct(dist['shares']['E'])} "
        f"Lorong Chuan east and {pct(dist['shares']['SE'])} Serangoon Avenue 3. All site traffic is assumed to pass junction J1; "
        f"Chuan Lane, a second public road from Chuan Grove to Lorong Chuan south of J1, is not used (Section 6.3).")
    add(f"- **Junctions (with synthetic background).** With signal timings re-optimised, every lane group stays at "
        f"or below a degree of saturation of {f2(max(r['future_dev_opt']['max_x'] for pk in R['junctions'].values() for r in pk.values()))}, "
        f"and both LTA criteria are met at all three junctions in both peaks (delay increase at most "
        f"{f1(max(c['delay_increase_s'] for c in R['criteria'] if c['scenario'] == 'future_dev_opt'))} s against a "
        f"limit of one cycle). If the future-base timings are kept, the right turn from Lorong Chuan into "
        f"Chuan Grove (J1, PM peak) reaches x = {f2(sbr_fixed['x'])}; giving it "
        f"{f1(sbr_opt['green'] - sbr_fixed['green'])} s more green brings it to {f2(sbr_opt['x'])}. "
        f"Both LTA criteria, as this study tests them, are {'also met' if crit_fixed_ok else 'not all met'} with the "
        f"base timings, so a pass here does not show spare capacity.")
    add(f"- **What drives the answer is the background, not the site.** J3 (Ang Mo Kio Avenue 1) is at "
        f"x = {f2(j3am['future_base']['max_x'])} in the AM future base before any site traffic, and the development "
        f"adds {f2(j3am['future_dev_opt']['max_x'] - j3am['future_base']['max_x'])}. At the longest cycle in LTA's "
        f"range (150 s), J3 with the development stays at or below 0.90 only while the "
        f"synthetic background is no more than {pct(hr[('AM', 'J3')]['future_dev'] - 1)} higher than assumed. A real classified count at J3 is the first "
        f"thing this study would need.")
    p_lo, p_hi = R["ptal"]["with_detour_factor"], R["ptal"]["straight_line"]
    add(f"- **Public transport.** The LTA PTAL comes out between **{p_lo['ptal']}** and **{p_hi['ptal']}** depending "
        f"on how walking distance is measured (and both values sit close to a band edge, Section 9): the Ang Mo Kio Avenue 1 bus stops are "
        f"{f0(R['ptal']['nearest_bus_stop_crow_fly_m'])} m from the site centre in a straight line, right at the "
        f"400 m limit. A direct pedestrian link towards those stops would be the most useful Walk Cycle Plan measure.")
    add(f"- **Construction.** A kerbside lane closure on Chuan Grove laid out to the LTA Code of Practice for "
        f"Traffic Control at Work Zone needs {f0(R['tcp']['layout']['zone_lengths_m']['total'])} m from the first "
        f"warning sign to the End of Work Zone sign at 50 km/h, and fits between the cul-de-sac and the J1 stop "
        f"line (Section 8).\n")

    # 2 Site
    add("## 2. Proposed development and site\n")
    add(table(["Item", "Value", "Source"], [
        ["Site", "Chuan Grove, Serangoon planning area, North-East Region", "URA pr26-75 Annex A; MP2019 planning areas"],
        ["Programme", "2H2026 GLS Reserve List (launched for tender only on successful application)", "URA pr26-75"],
        ["Site area", f"{f1(st['site']['site_area_m2'])} m2 (subject to cadastral survey)", "URA pr26-75 Annex A"],
        ["Zoning / GPR", f"Residential; MP2025 parcels at the URA site point carry GPR {st['site']['mp2025_gpr']}",
         "URA Annex A; MP2025 Land Use"],
        ["Maximum GFA", f"{f0(st['site']['max_gfa_m2'])} m2", "URA pr26-75 Annex A"],
        ["Estimated units", f"{tg['units']} (\"the actual number ... may vary\")", "URA pr26-75 Annex A"],
        ["GFA per unit", f"{f1(tg['gfa_per_unit_m2'])} m2", "derived"],
        ["Site polygon used", f"MP2025 parcels {', '.join(str(o) for o in site['mp2025_objectids'])}: "
                              f"{f0(site['parcel_union_area_m2'])} m2 ({pct(site['parcel_union_area_m2'] / site['ura_site_area_m2'])} of URA's area)",
         "MP2025 Land Use; see note"],
        ["Assumed access", "Chuan Grove only, to Lorong Chuan at J1", "assumption"],
        ["Opening year / base year", f"{a['opening_year']} (assumed) / {a['base_year']}", "assumption"],
    ], "lll"))
    add("\nThe site polygon is the union of the Master Plan 2025 residential parcels with GPR 2.5 within 150 m of "
        "the point encoded in URA's site-location-plan link. URA does not publish the lot boundary, so the polygon "
        "is for drawing only; no result depends on its exact shape except the PTAL distances.\n")
    add("**Committed developments.** Two earlier GLS sites on Chuan Grove were sold in 2025: about 555 units "
        "(launched in URA pr24-57) and about 505 units (launched in URA pr25-23). Their traffic is included in the "
        "future base at the same per-unit rates as the site and is assumed to use Chuan Grove and J1 as well "
        "(Section 6.3 tests Chuan Lane). "
        "Other developments in the area (for example the Chuan Park condominium east of Lorong Chuan) are only in "
        "the background growth.\n")
    add("![Site, study junctions and public transport](results/figures/site_context.png)\n")

    # 3 Existing
    add("## 3. Study area and existing conditions\n")
    add(f"Three signalised junctions on the route from the site to the arterial network are assessed; LTA's "
        f"guidelines leave the study area to the scoping meeting (s2.6), and this choice has not been agreed with "
        f"anyone. Lane counts come from OpenStreetMap tags (way ids in `config/junctions.json`); lane use and "
        f"phasing are **assumed** because LTA does not publish signal plans.\n")
    rows = []
    for j in d["junctions"]["junctions"]:
        groups = ", ".join(f"{g['id']} ({g['lanes']})" for g in j["lane_groups"])
        rows.append([f"{j['id']} {j['name']}", groups, f"{len(j['phases'])}",
                     j.get("not_modelled", "").split(" (OSM")[0] or "none"])
    add(table(["Junction", "Signalised lane groups (lanes)", "Phases", "Not modelled"], rows, "llrl"))
    add("\n**Observed speeds (real data, not volumes).** LTA DataMall speed bands sampled about every 20 minutes "
        "on links within 250 m of each junction. AM figures come from one weekday (Monday 28 September 2026, a day "
        "LTA's survey practice would exclude); PM figures from four weekdays.\n")
    rows = []
    for r in R["speedbands"]:
        rows.append([r["junction"], r["road"],
                     f"{f0(r['am_min'])}-{f0(r['am_max'])}" if "am_n" in r else "-",
                     pct(r["am_slow_share"]) if "am_n" in r else "-",
                     f"{f0(r['pm_min'])}-{f0(r['pm_max'])}" if "pm_n" in r else "-",
                     pct(r["pm_slow_share"]) if "pm_n" in r else "-"])
    add(table(["Junction", "Road", "08:00 band (km/h)", "08:00 share of samples under 20 km/h",
               "18:00 band (km/h)", "18:00 share under 20 km/h"], rows, "llrrrr"))
    add("\nSerangoon Avenue 3 near J2 is slow in both peaks; Lorong Chuan and Ang Mo Kio Avenue 1 mostly run at "
        "30 to 45 km/h. Speed bands mix signal delay, bus stops and kerbside activity, so they **cannot validate "
        "the synthetic volumes**; they only say where a survey should look first.\n")
    add("**Background traffic (synthetic).** `config/baseline_synthetic.json` holds made-up inflows on five "
        "entry links and made-up turning proportions; movement volumes are built from them so that what leaves one "
        "junction arrives at the next. Scheduled buses are added from real DataMall AM/PM peak headways of the "
        "services that use each movement, at 2.5 pcu per bus (LTA Table 5.1). Background growth is "
        f"{100 * a['background_growth_per_year']:.1f}% a year (the top of LTA's 0 to 0.5% range), i.e. a factor of "
        f"{R['volumes']['AM']['growth_factor']:.3f} to {a['opening_year']}.\n")
    bus = R["volumes"]["AM"]["components"]["buses_per_hour"]
    rows = [[jid, mv, f1(v), f1(R["volumes"]["PM"]["components"]["buses_per_hour"][jid][mv])]
            for jid in bus for mv, v in sorted(bus[jid].items())]
    add("<details><summary>Scheduled buses per hour by movement (DataMall, real)</summary>\n")
    add(table(["Junction", "Movement", "AM peak buses/h", "PM peak buses/h"], rows))
    add("\n</details>\n")

    # 4 Trip generation
    add("## 4. Trip generation\n")
    add("LTA wants trip rates from surveys of similar developments agreed at scoping, no older than two years "
        "(s5.3), and does not publish a rate table. With no survey, this study uses the route s5.3 allows when no "
        "comparable site is available, an estimate from first principles, and compares it with the only "
        "high-density residential rate table found in a public government manual: Hong Kong Transport "
        "Department's TPDM Volume 1 Chapter 3 Annex D.\n")
    ms = tg["mode_shares"]
    car_share = ms["Car Only"]
    add(table(["Step", "Value", "Source"], [
        ["Homes", f"{tg['units']}, full occupation", "URA; LTA Table 2.1 (opening year at full occupation)"],
        ["Employed persons per condominium household", f"{tg['employed_per_household']:.3f}",
         "Census 2020, households by number of employed persons ('5 or more' counted as 5). The mode-to-work table "
         "has 337,427 employed residents for 220,102 households (1.533); the higher figure is kept"],
        ["Employed residents", f0(fp["employed_residents"]), "product"],
        ["Usual mode to work, condominium residents: car only", pct(car_share), "Census 2020, mode by dwelling type"],
        ["... taxi / private-hire car only", f"{100 * ms['Taxi/Private Hire Car Only']:.1f}%", "same"],
        ["... motorcycle; lorry/pickup", f"{100 * ms['Motorcycle/Scooter Only']:.1f}%; {100 * ms['Lorry/Pickup Only']:.1f}%", "same"],
        ["... public transport (any rail or bus)", f"{100 * sum(ms[m] for m in ('Public Bus Only', 'Rail (MRT/LRT) Only', 'Rail (MRT/LRT) & Public Bus Only', 'Combination of Rail (MRT/LRT) and/or Public Bus, with Other Modes')):.0f}%", "same"],
        ["Car occupancy of car commuters", f"{st['trip_generation']['car_occupancy_commute']:.1f}",
         "assumption (every car commuter = one car; conservative)"],
        ["Commuter vehicles per day, in pcu", f1(fp["commuter_pcu"]), "LTA Table 5.1 pcu factors"],
        [f"Share of morning departures in the peak hour ({tg['am_profile']['hour']:02d}:00)",
         f"{tg['am_profile']['share']:.3f}", "DataMall bus tap-ins, 6 stops near the site, Aug 2026 weekdays, 05:00-11:59"],
        [f"Share of evening returns in the peak hour ({tg['pm_profile']['hour']:02d}:00)",
         f"{tg['pm_profile']['share']:.3f}", "DataMall bus tap-outs, same stops, 15:00-22:59"],
        ["AM arrivals per AM departure; PM departures per PM arrival",
         f"{tg['am_att_per_gen']:.3f}; {tg['pm_gen_per_att']:.3f}", "HK TPDM R(B) 100 m2 mean rates (ratio only)"],
    ], "lrl"))
    add("\n")
    rows = [["**Adopted (first principles)**", f"**{f0(pcu['AM']['out'])}**", f"**{f0(pcu['AM']['in'])}**",
             f"**{f0(pcu['PM']['out'])}**", f"**{f0(pcu['PM']['in'])}**",
             f"{fp['rate_per_unit']['am_gen']:.3f}"]]
    for name, v in tg["benchmarks"].items():
        rows.append([f"HK TPDM {name.replace('TPDM ', '')}", f0(v["AM"]["out"]), f0(v["AM"]["in"]),
                     f0(v["PM"]["out"]), f0(v["PM"]["in"]), f"{tg['benchmark_rates'][name]['am_gen']:.4f}"])
    add(table(["Estimate (pcu/h)", "AM out", "AM in", "PM out", "PM in", "AM out per unit"], rows))
    add("\n![Trip generation](results/figures/trip_generation.png)\n")
    add(f"The adopted AM departure figure is within 2% of the TPDM R(B) 100 m2 mean. That is partly coincidence: "
        f"the first-principles chain counts only commuters (no school runs, visitors, deliveries or the empty "
        f"inbound leg of a taxi), and counts every car commuter as a separate car, which pushes the other way. "
        f"TPDM's R(A) rows assume 4 to 8 flats per parking space, far fewer than a Singapore condominium provides, "
        f"so they are treated as a lower bound. Section 6 repeats the junction analysis with every row of the "
        f"table. Public transport: about {f0(fp['pt_persons_am_peak'])} residents would board rail or bus in the "
        f"AM peak hour.\n")
    add(f"The 200 pcu/h threshold that LTA's Annex A note applies to mixed-use developments is "
        f"{'exceeded' if tg['exceeds_200_pcu'] else 'not exceeded'} in either direction; the TIA requirement here "
        f"comes from the unit count.\n")

    # 5 Distribution
    add("## 5. Trip distribution and assignment\n")
    add("There is no survey of a similar development to copy (LTA s5.3), so the distribution uses Census 2020 "
        f"counts of employed residents of the {ctx['region'].title()} who travel to work by car or taxi, by "
        f"planning area of workplace ({f0(dist['matched_commuters'])} commuters). Each workplace planning area is "
        "assigned to the exit whose bearing sector contains it; the sectors are an assumption standing in for a "
        "shortest-path assignment.\n")
    rows = []
    for g in GATEWAY_ORDER:
        s = gws[g]
        top = sorted((r for r in dist["rows"] if r["gateway"] == g), key=lambda r: -r["commuters"])[:3]
        rows.append([s["label"], f"{s['bearing_from']}-{s['bearing_to']} deg", pct(dist["shares"][g]),
                     ", ".join(r["workplace"] for r in top),
                     f"{f0(pcu['AM']['out'] * dist['shares'][g])} / {f0(pcu['AM']['in'] * dist['shares'][g])}",
                     f"{f0(pcu['PM']['out'] * dist['shares'][g])} / {f0(pcu['PM']['in'] * dist['shares'][g])}"])
    add(table(["Gateway", "Bearing sector", "Share", "Largest workplaces", "AM out / in", "PM out / in"], rows,
              "llrlrr"))
    unmatched = sum(u["commuters"] for u in dist["unmatched"])
    add(f"\n{f0(unmatched)} car/taxi commuters with no fixed workplace or a workplace outside the planning areas "
        "are left out of the shares. Turning paths through J1 to J3 for each gateway are listed in "
        "`config/junctions.json` (`paths`).\n")
    add("![Assignment](results/figures/assignment.png)\n")

    # 6 Assessment
    add("## 6. Junction assessment\n")
    add("**Method.** A critical-movement analysis written for this study, not SIDRA (which LTA uses and expects; "
        "Guidelines s5.4). Each lane group runs in one phase and right turns are fully protected. Following LTA's "
        f"guide values: saturation flow {f0(P.SAT_FLOW_ARTERIAL)} pcu/h/lane on arterial roads "
        f"({f0(d['junctions']['defaults']['sat_flow_minor_pcu_per_h_lane'])} assumed on Chuan Grove and Serangoon "
        f"Avenue 3), peak flow factor {P.PEAK_FLOW_FACTOR}, cycle between {f0(P.CYCLE_MIN_S)} and "
        f"{f0(P.CYCLE_MAX_S)} s. Turn adjustments are HCM 2000's (0.85 near-side, 0.95 protected far-side, "
        f"mirrored for left-hand traffic). Cycle = Webster's optimum rounded up to 10 s and held in LTA's range; "
        f"greens equalise the critical degrees of saturation, with pedestrian minimum greens (HCM 2000 Eq. 16-2). "
        f"Delay = HCM 2000 uniform + incremental delay (T = 0.25 h). Queue = arrivals during red plus Akcelik's "
        f"overflow queue, at {P.QUEUE_SPACE_M_PER_PCU} m per pcu. Lost time "
        f"{d['junctions']['defaults']['lost_time_per_phase_s']} s per phase (assumed).\n")
    add("**LTA criteria (s5.4), as this study reads them.** (1) Every movement clears within three cycles: "
        "tested as the queue at the start of green divided by what one green discharges. This is a proxy; LTA "
        "does not define the calculation. (2) The development does not add one cycle or more to the junction's "
        "average delay: tested as the change in flow-weighted delay against the cycle length.\n")
    rows = []
    for peak in ("AM", "PM"):
        for jid in ("J1", "J2", "J3"):
            for name in ("existing", "future_base", "future_dev_fixed", "future_dev_opt"):
                r = R["junctions"][peak][jid][name]
                rows.append([peak, jid, SCEN_LABEL[name], f0(r["cycle"]), f2(r["xc"]),
                             f"{f2(r['max_x'])} ({r['max_x_group']})", f1(r["delay"]), r["los"],
                             f2(r["max_cycles_to_clear"])])
    add(table(["Peak", "Junction", "Scenario", "Cycle (s)", "Critical X_c", "Highest x (lane group)",
               "Delay (s/pcu)", "LOS", "Cycles to clear"], rows, "lllrrrrlr"))
    add("\n![Degree of saturation](results/figures/junction_saturation.png)\n")
    rows = []
    for c in R["criteria"]:
        rows.append([c["peak"], c["junction"], SCEN_LABEL[c["scenario"]], f2(c["max_cycles_to_clear"]),
                     "yes" if c["clears_within_3_cycles"] else "**no**", f1(c["delay_increase_s"]),
                     f2(c["delay_increase_cycles"]), "yes" if c["delay_increase_under_1_cycle"] else "**no**"])
    add(table(["Peak", "Junction", "Scenario", "Cycles to clear", "Within 3", "Delay increase (s)",
               "In cycles", "Under 1 cycle"], rows, "lllrlrrl"))
    spills = [f"{pk} {jid} {g['id']} ({SCEN_LABEL[name]})" for pk, per_j in R["junctions"].items()
              for jid, sc in per_j.items() for name, r in sc.items() for g in r["lane_groups"] if g["spillback"]]
    longest = max(((g["queue_m_per_lane"], g["upstream_link_m"], pk, jid, g["id"]) for pk, per_j in
                   R["junctions"].items() for jid, sc in per_j.items() for r in sc.values()
                   for g in r["lane_groups"] if g["upstream_link_m"]), key=lambda t: t[0] / t[1])
    if spills:
        add("\nQueues reach the upstream junction in: " + "; ".join(spills) + ".\n")
    else:
        add(f"\nNo modelled queue on a link between two study junctions reaches the upstream junction in any scenario; "
            f"the closest is {longest[2]} {longest[3]} {longest[4]}, {f0(longest[0])} m per lane on a "
            f"{f0(longest[1])} m link.\n")
    add("Lane-group detail (volumes, saturation flows, greens, delays, queues) is in "
        "[`results/junction_lane_groups.csv`](results/junction_lane_groups.csv) and movement volumes by component "
        "in [`results/movement_volumes.csv`](results/movement_volumes.csv).\n")

    add("### 6.1 Sensitivity to the synthetic background\n")
    add(f"Because the background volumes are invented, the most useful output is how much more background the "
        f"junctions could take. The table gives the largest multiplier on the synthetic background for which every "
        f"lane group stays at or below x = {R['scale_sensitivity']['practical_x']:.2f}, at the longest cycle in "
        f"LTA's range ({f0(R['scale_sensitivity']['cycle'])} s) with optimised splits. A multiplier below 1 means "
        f"the synthetic level itself is already beyond that.\n")
    rows = [[r["peak"], r["junction"], f2(r["future_base"]), f2(r["future_dev"]),
             f2(r["future_base"] - r["future_dev"])] for r in R["scale_sensitivity"]["headroom"]]
    add(table(["Peak", "Junction", "Without development", "With development", "Headroom used by the site"], rows))
    add("\n![Background sensitivity](results/figures/scale_sensitivity.png)\n")
    add("These multipliers also depend on the synthetic volumes: the last column is roughly the site's traffic "
        "divided by the assumed background, so half the background would double it. As modelled, the development "
        "uses about "
        f"{f2(min(r['future_base'] - r['future_dev'] for r in R['scale_sensitivity']['headroom'] if r['junction'] != 'J1'))}"
        f" to {f2(max(r['future_base'] - r['future_dev'] for r in R['scale_sensitivity']['headroom'] if r['junction'] != 'J1'))} "
        "of headroom at J2 and J3, and more at J1, where its traffic is a large share of the side road. "
        "Whether the corridor actually has the headroom is something only a count can settle.\n")

    add("### 6.2 Sensitivity to the trip rate\n")
    rows = []
    for case in dict.fromkeys(r["case"] for r in R["rate_sensitivity"]):
        sel = [r for r in R["rate_sensitivity"] if r["case"] == case]
        worst = max(sel, key=lambda r: r["max_x_future_dev_opt"])
        rows.append([case, f0(sel[0]["site_out"]) + " / " + f0(sel[0]["site_in"]),
                     f2(max(r["max_x_future_dev_opt"] for r in sel if r["junction"] == "J1")),
                     f2(max(r["max_x_future_dev_opt"] for r in sel if r["junction"] == "J3")),
                     f"{worst['peak']} {worst['junction']} {f2(worst['max_x_future_dev_opt'])}"])
    add(table(["Trip rates (site and committed sites)", "Site AM out / in (pcu/h)", "J1 highest x",
               "J3 highest x", "Worst case"], rows))
    add("\nRe-optimised timings in every row. Changing the trip rate moves J1 by about 0.1 and J3 by about 0.01; "
        "the trip-rate choice matters much less than the background level.\n")

    add("### 6.3 Sensitivity to the route: Chuan Lane\n")
    add("The analysis above sends every trip of the three Chuan Grove sites through J1. That is an assumption, and a "
        "heavy one: the OpenStreetMap extract shows a second public road, Chuan Lane (two-way, e.g. OSM way "
        "1393690257), from Chuan Grove close to the site to an unsignalised junction with Lorong Chuan south of J1. "
        f"The southern gateway ({pct(dist['shares']['S'])} of trips) could use it. The table repeats J1 with all "
        "southern-gateway traffic of the three sites on Chuan Lane.\n")
    add(table(["Peak", "Route assumption", "Site traffic through J1 (pcu/h)", "Future base x",
               "With development, base timings", "With development, re-optimised"],
              [[r["peak"], r["case"], f0(r["development_pcu_h"]), f2(r["max_x_future_base"]),
                f2(r["max_x_future_dev_fixed"]), f2(r["max_x_future_dev_opt"])]
               for r in sorted(R["chuan_lane"], key=lambda r: r["peak"])], "llrrrr"))
    add(f"\nThe right turn from Lorong Chuan into Chuan Grove serves the other three gateways, so in the PM peak it "
        f"still reaches x = {f2(cl['PM']['max_x_future_dev_fixed'])} with the base timings. That assumes none of those "
        f"drivers divert: OSM also tags a right-turn lane from southbound Lorong Chuan into Chuan Lane (way 630845901), so "
        f"some could, and this is not tested. The re-optimised J1 is less loaded than reported above. The Chuan Lane / Lorong Chuan junction, which would then carry up to "
        f"{f0((pcu['AM']['out'] + pcu['AM']['in']) * dist['shares']['S'])} pcu/h from this site in the AM peak plus the "
        f"traffic of the two committed sites, is not analysed; a real TIA would have to include it.\n")

    # 7 Mitigation
    add("## 7. Mitigation and recommendations\n")
    add("Within the limits of this screening study:\n")
    add(f"1. **Retime J1** when the site and the two committed Chuan Grove sites are occupied: the right turn from "
        f"Lorong Chuan into Chuan Grove needs a longer protected phase (about {f0(sbr_opt['green'])} s effective "
        f"green instead of {f0(sbr_fixed['green'])} s in the PM peak). Check the right-turn pocket length on site; "
        f"the modelled queue is {f0(sbr_opt['queue_m_per_lane'])} m.")
    add("2. **Count before concluding anything about J3.** It is close to capacity in this model for reasons that "
        "have nothing to do with the site; if a survey confirms that, the issue belongs to the corridor, not to "
        "this development.")
    add("3. **Pedestrian link to Ang Mo Kio Avenue 1.** The bus stops there and Lorong Chuan MRT Exit B are just "
        "inside or just outside LTA's PTAL walking limits, so a direct, sheltered pedestrian route from the north "
        "of the site would raise the PTAL and the public-transport share more than any road measure. This is the "
        "kind of non-PT improvement the 2020 Addendum (s2.2) asks for.")
    add("4. **Pick-up/drop-off.** Not assessed. With three developments totalling about 2,000 homes off one short road, "
        "the Addendum's PUDO analysis (s2.4) would be required.")
    add("5. **What a real TIA would add:** a scoping meeting with LTA, classified turning counts in 15-minute "
        "intervals on a Tuesday to Thursday, observed signal timings, SIDRA models calibrated to observed queues, "
        "a trip-rate survey at a comparable condominium, a network walking-distance PTAL, the site access "
        "junction, and the Walk Cycle Plan.\n")

    # 8 TCP
    t = R["tcp"]
    lay = t["layout"]
    stn = lay["stations"]
    add("## 8. Construction phase: temporary traffic control plan\n")
    add(f"**Scenario (assumed).** {st['tcp']['work'].removeprefix('assumption: ').capitalize()}. The works close the kerbside lane of {st['tcp']['road']}, "
        f"{st['tcp']['work_area_start_on_carriageway_m']} m after the start of the two-lane section, for "
        f"{st['tcp']['work_area_length_m']} m. Design speed {lay['speed_kmh']} km/h ({st['tcp']['design_speed_note'].removeprefix('assumption: ')}).\n")
    add("**Layout** from LTA's *Code of Practice for Traffic Control at Work Zone* (July 2019 Edition):\n")
    add(table(["Element", "Value", "COP reference"], [
        ["1st sign (CAUTION) before the taper", f"{lay['sign_distance_before_taper_m']['S1']} m", "Table 3-6"],
        ["2nd sign (WORKS AHEAD) before the taper", f"{lay['sign_distance_before_taper_m']['S2']} m", "Table 3-6"],
        ["3rd sign (lane status) before the taper", f"{lay['sign_distance_before_taper_m']['S3']} m", "Table 3-6"],
        ["Merging taper", f"{lay['taper_m']} m", "Table 3-3"],
        ["Longitudinal safety buffer", f"{lay['longitudinal_buffer_m']} m", "Table 3-1"],
        ["Lateral safety buffer", f"{lay['lateral_buffer_m']['desirable']} m desirable, "
                                  f"{lay['lateral_buffer_m']['absolute']} m absolute", "Table 3-2"],
        ["End taper", f"{lay['end_taper_m']} m", "Appendix II Table 18 (e)"],
        ["End of Work Zone sign after the end taper", "30 m", "Table 3-7"],
        ["Cone / delineator spacing", f"{lay['device_spacing_m']:.0f} m centres (minor road)", "4-19.2, 4-20.2"],
        ["Total length, first sign to End sign", f"{f0(lay['zone_lengths_m']['total'])} m", "derived"],
        ["Devices (taper / along work area / end taper)",
         f"{lay['devices']['taper_cones']} / {lay['devices']['longitudinal_delineators']} / {lay['devices']['end_taper_cones']} cones",
         "derived"],
    ], "lll"))
    add("\n![TCP layout](results/figures/tcp_layout.png)\n")
    add("![TCP on the map](results/figures/tcp_plan.png)\n")
    add("**Signage sequence in the direction of travel:**\n")
    for s in t["signs"]:
        ch = stn.get(s["id"], stn.get("LSM2" if s["id"] == "LSM2" else s["id"]))
        add(f"1. **{s['id']}** at chainage {f0(ch)} m: {s['sign']}. *{s['basis']}.*")
    add("\n**Screening checks:**\n")
    add(table(["Check", "Result", "OK"], [[c["check"], c["value"], "yes" if c["ok"] else "**no**"]
                                          for c in t["checks"]], "lll"))
    add(f"\nOne open lane carries the peak demand comfortably (COP Condition I), so the COP's rule that lane closure "
        f"is not allowed in peak hours where demand exceeds capacity (Condition II) does not bite. Working outside "
        f"the peak hours ({t['peak_hours']}, COP definitions) would still be the sensible default, because school "
        f"and residential traffic on Chuan Grove is peaky.\n")
    add(f"**Not covered by the layout: Chuan Lane.** It joins this carriageway at chainage "
        f"{f0(t['chuan_lane_chainage_m'])} m, after S1 and S2, so drivers from Chuan Lane would see only S3 before "
        f"the taper. A real plan needs warning signs on that approach as well.\n")
    add("**Checklist (from COP chapters 2 and 3):**\n")
    for item in [
        "Appoint a competent person in charge and a full-time qualified supervisor before work starts (2-7.1, 3-8.1).",
        "Confirm the work duration class: short-term works are removed and the lane reopened at the end of each "
        "workday (3-9.1(2)); long-term works need a detailed TCP approved by LTA.",
        "Inspect on site where the CAUTION, WORKS AHEAD and lane-status signs and the first lateral shift marker "
        "can be seen; adjust spacing for sight distance and the Chuan Grove bends (3-5.8(3)).",
        "Set out the zones on the ground before placing devices, then place them following a safe system "
        "(3-8.1(1)(c), (2)(a)).",
        "Use one type of traffic cone on site, at least 700 mm tall with retro-reflective bands (4-8).",
        "Keep the taper and the safety buffers clear of plant, materials, vehicles and workers (3-5.2(3), 3-5.5(2)).",
        "Provide a safe pedestrian route with barricades if the footpath beside the closed lane is affected, and "
        "advance information signs to a safe crossing (2-9.1).",
        "Check that floodlights for any night work do not dazzle drivers (2-8.1(7), 3-9.1(1)(d)).",
        "Inspect and record displaced or damaged devices daily; drive through the layout to check it (3-9.1).",
        "At the end of each workday remove temporary signs safely and reopen the lane (3-9.1(2)).",
        "Appendix III (truck-mounted attenuators) covers roads with a posted speed of 70 km/h or more; Chuan Grove is "
        "below that, but a shadow vehicle may still be deployed where needed (3-9.1(b)).",
        "Where LTA approval is needed, prepare the drawings listed in Table 3-8 at the scales given there.",
    ]:
        add(f"- [ ] {item}")
    add("\nThis is an indicative layout produced for a study. Real temporary traffic control plans are prepared by "
        "the contractor's competent person and, where required, approved by LTA.\n")

    # 9 PTAL
    add("## 9. Public transport accessibility (PTAL)\n")
    add("LTA's Annex H method (Transport for London's PTAL, adapted), steps 1 to 7, at the site centroid, with "
        "DataMall AM peak bus headways and an assumed Circle Line frequency of "
        f"{st['ptal']['rail_trains_per_hour']} trains per hour (assumption, not a dataset). Annex H wants walking "
        "distances over the walking network; this study has none, so the result is shown for two crude assumptions; they "
        "are not bounds.\n")
    rows = []
    for key, label in (("straight_line", "Straight-line distance"), ("with_detour_factor",
                                                                     f"Straight line x {st['ptal']['walk_detour_factor']}")):
        p = R["ptal"][key]
        bus_n = sum(1 for s in p["services"] if s["mode"] == "bus")
        rail_n = sum(1 for s in p["services"] if s["mode"] == "rail")
        rows.append([label, f1(p["access_index"]), f"**{p['ptal']}**", bus_n, rail_n])
    add(table(["Walking distance", "Access index", "PTAL", "Bus services within 400 m", "Rail stations within 800 m"],
              rows, "lrrrr"))
    hi15, lo15, far = pts[(1.0, 15)], pts[(1.3, 15)], pts[(1.5, tph)]
    add(f"\nBoth values sit just above a band edge ({p_hi['access_index']:.2f} against 20.00, "
        f"{p_lo['access_index']:.2f} against 2.50), so they also depend on the assumed rail frequency: with 15 trains "
        f"per hour instead of {tph} they become {hi15['ptal']} and {lo15['ptal']}. With a detour factor of 1.5 "
        f"nothing is within the walking limits and the PTAL is {far['ptal']} "
        f"([`results/ptal_sensitivity.csv`](results/ptal_sensitivity.csv)).\n")
    add(f"Nearest bus stop {f0(R['ptal']['nearest_bus_stop_crow_fly_m'])} m and nearest MRT exit "
        f"({R['ptal']['nearest_mrt_exit'].replace('Mrt', 'MRT')}) {f0(R['ptal']['nearest_mrt_exit_crow_fly_m'])} m from the site centroid "
        f"in a straight line. The answer flips between two very different PTAL bands on the walking distance, "
        f"which is itself the finding: pedestrian access on the north side of the site decides it.\n")

    # 10 Limits
    add("## 10. What is real, what is assumed, what is synthetic\n")
    add(table(["Input", "Status"], [
        ["Site area, GFA, unit count, zoning", "Real: URA press release annex"],
        ["Site polygon", "Real data, derived: MP2025 parcels at URA's site point; not the cadastral lot"],
        ["Road geometry, lane counts, signal locations", "Real: OpenStreetMap (community data, not checked on site)"],
        ["Lane use, phasing, lost time, minimum greens", "**Assumed**"],
        ["Background turning volumes", "**Synthetic** (`config/baseline_synthetic.json`)"],
        ["Scheduled buses on each movement", "Real: DataMall routes and peak headways; movement mapping by the author"],
        ["Mode shares, employed persons, workplace distribution", "Real: Census 2020 (data.gov.sg)"],
        ["Peak-hour shares", "Real proxy: DataMall bus passenger volumes; applied to car trips by assumption"],
        ["Trip-rate benchmarks", "Real: HK TPDM Annex D (another city's rates)"],
        ["Committed developments' units", "Real: URA press releases; their trip rates and access are assumed"],
        ["Speed bands", "Real: DataMall samples; AM from one Monday only"],
        ["Rail frequency for PTAL, walking detour factor", "**Assumed**"],
        ["Opening year, growth rate", "**Assumed** (growth at the top of LTA's typical range)"],
        ["All site trips through J1, none by Chuan Lane", "**Assumed**; Section 6.3 tests the alternative"],
        ["TCP works location and extent", "**Assumed**; layout distances from the LTA COP"],
    ], "ll"))
    add("\nNot covered: SIDRA or micro-simulation, the site access junction, PUDO, the Walk Cycle Plan, "
        "public-transport capacity, parking provision, weekend peaks, road safety review, and the network-level "
        "queue interaction that a Type 2 TIA would model.\n")
    return "\n".join(L) + "\n"


def render_readme(R: dict, summary: dict, template: str, mutation: dict | None, n_tests: int | None) -> str:
    tg = R["trip_generation"]
    pcu = tg["adopted"]["pcu"]
    jx = summary["junctions"]
    hr = {(r["peak"], r["junction"]): r for r in R["scale_sensitivity"]["headroom"]}

    cl_pm = next(r for r in R["chuan_lane"] if r["peak"] == "PM" and r["case"].startswith("southern"))
    pts = {(r["walk_detour_factor"], r["rail_trains_per_hour"]): r["ptal"] for r in R["ptal_sensitivity"]}

    def xs(peak, jid):
        return (f"{f2(jx[f'{peak}_{jid}']['future_base']['max_x'])} -> "
                f"{f2(jx[f'{peak}_{jid}']['future_dev_opt']['max_x'])}")
    vals = {
        "UNITS": str(tg["units"]),
        "AM_OUT": f0(pcu["AM"]["out"]), "AM_IN": f0(pcu["AM"]["in"]),
        "PM_OUT": f0(pcu["PM"]["out"]), "PM_IN": f0(pcu["PM"]["in"]),
        "TPDM_LO": f0(tg["benchmarks"]["TPDM R(A) 80 m2 mean"]["AM"]["out"]),
        "TPDM_HI": f0(tg["benchmarks"]["TPDM R(B) 100 m2 upper"]["AM"]["out"]),
        "SHARE_S": pct(R["distribution"]["shares"]["S"]),
        "X_AM_J1": xs("AM", "J1"), "X_AM_J2": xs("AM", "J2"), "X_AM_J3": xs("AM", "J3"),
        "X_PM_J1": xs("PM", "J1"), "X_PM_J2": xs("PM", "J2"), "X_PM_J3": xs("PM", "J3"),
        "J1_PM_FIXED": f2(jx["PM_J1"]["future_dev_fixed"]["max_x"]),
        "CRIT_OPT": "met at all three junctions in both peaks" if summary["criteria_all_pass_reoptimised"]
        else "NOT met everywhere",
        "X_MAX": f2(max(v["future_dev_opt"]["max_x"] for v in jx.values())),
        "CRIT_FIXED": "also met" if summary["criteria_all_pass_base_timings"] else "not all met",
        "CL_PM_FIXED": f2(cl_pm["max_x_future_dev_fixed"]), "CL_PM_OPT": f2(cl_pm["max_x_future_dev_opt"]),
        "PTAL_LO15": pts[(1.3, 15)], "PTAL_HI15": pts[(1.0, 15)],
        "HR_J3_AM": f2(hr[("AM", "J3")]["future_base"]), "HR_J3_AM_DEV": f2(hr[("AM", "J3")]["future_dev"]),
        "PTAL_LO": summary["ptal"]["with_detour_factor"]["ptal"], "PTAL_HI": summary["ptal"]["straight_line"]["ptal"],
        "TCP_LEN": f0(R["tcp"]["layout"]["zone_lengths_m"]["total"]),
        "N_TESTS": str(n_tests) if n_tests is not None else "(run pytest)",
    }
    if mutation:
        vals["MUT_KILLED"] = str(mutation["killed"])
        vals["MUT_TOTAL"] = str(mutation["total"])
        vals["MUT_KILLED_NS"] = str(mutation.get("killed_without_snapshot", "?"))
        vals["MUT_TABLE"] = table(["Mutant", "File", "Deliberate bug", "Result"],
                                  [[m["id"], f"`{m['file']}`", m["desc"],
                                    ("killed" if m["killed"] else "**survived**")
                                    + (f" (`{m['example_failure'].split('::')[-1]}`)" if m.get("example_failure") else "")]
                                   for m in mutation["mutants"]], "llll")
    else:
        vals["MUT_KILLED"], vals["MUT_TOTAL"], vals["MUT_TABLE"] = "?", "?", "(run `python mutation/run_mutants.py`)"
        vals["MUT_KILLED_NS"] = "?"
    out = template
    for k, v in vals.items():
        out = out.replace("{{" + k + "}}", v)
    if "{{" in out:
        raise ValueError("unfilled README placeholder: " + out[out.index("{{"):out.index("{{") + 30])
    return out
