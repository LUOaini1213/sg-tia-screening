"""End-to-end checks on the committed inputs: data integrity, internal consistency, and the reported numbers."""
import csv
import hashlib
import json

import pytest

from tests.conftest import ROOT
from tia import tripgen as T


def test_inputs_match_manifest():
    rows = list(csv.DictReader(open(ROOT / "data" / "inputs" / "manifest.csv", encoding="utf-8")))
    local = [r for r in rows if not r["file"].startswith("raw:")]
    on_disk = {p.name for p in (ROOT / "data" / "inputs").iterdir() if p.name != "manifest.csv"}
    assert {r["file"] for r in local} == on_disk
    for r in local:
        data = (ROOT / "data" / "inputs" / r["file"]).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == r["sha256"], r["file"]
        assert len(data) == int(r["bytes"]), r["file"]


def test_census_condo_figures_as_published(results):
    # Census 2020, condominiums and other apartments: 132,681 'car only' of 337,427 employed residents
    ms = results["trip_generation"]["mode_shares"]
    assert ms[T.CAR] == pytest.approx(132681 / 337427)
    # the published mode rows add up to 337,426, one short of the published total (rounding in the source)
    assert sum(ms.values()) == pytest.approx(1.0, abs=1e-5)
    # 220,102 households; employed persons (5+ as 5) = 78,351 + 2*97,019 + 3*17,616 + 4*5,915 + 5*1,359
    emp = (78351 + 2 * 97019 + 3 * 17616 + 4 * 5915 + 5 * 1359) / 220102
    assert results["trip_generation"]["employed_per_household"] == pytest.approx(emp)


def test_site_parameters_and_tia_trigger(results):
    tg = results["trip_generation"]
    assert tg["units"] == 930 and tg["tia_required_by_units"]
    assert tg["gfa_per_unit_m2"] == pytest.approx(79240 / 930)
    site = results["inputs"]["site"]
    # the MP2025 parcel union should be close to URA's quoted site area
    assert 0.85 < site["parcel_union_area_m2"] / site["ura_site_area_m2"] < 1.05


def test_adopted_trip_generation_reproduces_hand_chain(results):
    tg = results["trip_generation"]
    ms = tg["mode_shares"]
    emp = 930 * tg["employed_per_household"]
    pcu_day = emp * (ms[T.CAR] * 1.0 + ms[T.TAXI] * 1.0 + ms[T.MOTORCYCLE] * 0.7 + ms[T.LORRY] * 1.5)
    assert tg["adopted"]["pcu"]["AM"]["out"] == pytest.approx(pcu_day * tg["am_profile"]["share"])
    assert tg["adopted"]["pcu"]["PM"]["in"] == pytest.approx(pcu_day * tg["pm_profile"]["share"])
    # peak hours land where commuting peaks are expected
    assert tg["am_profile"]["hour"] in (7, 8) and tg["pm_profile"]["hour"] in (17, 18, 19)
    # committed developments: 555 + 505 units at the same per-unit rate
    assert tg["committed_units"] == 1060
    assert tg["committed_pcu"]["AM"]["out"] == pytest.approx(tg["adopted"]["pcu"]["AM"]["out"] * 1060 / 930)


def test_distribution_shares_sum_to_one(results):
    s = results["distribution"]["shares"]
    assert set(s) == {"S", "W", "E", "SE"}
    assert sum(s.values()) == pytest.approx(1.0)
    assert all(v > 0 for v in s.values())


def test_all_development_traffic_passes_j1(results):
    for peak in ("AM", "PM"):
        dev = results["volumes"][peak]["components"]["development"]["J1"]
        pcu = results["trip_generation"]["adopted"]["pcu"][peak]
        assert dev["CG_L"] + dev["CG_R"] == pytest.approx(pcu["out"])
        assert dev["NB_L"] + dev["SB_R"] == pytest.approx(pcu["in"])


def test_scenarios_only_add_traffic(results):
    for peak in ("AM", "PM"):
        v = results["volumes"][peak]
        for jid in v["existing"]:
            for mv, q in v["future_dev"][jid].items():
                assert q >= v["future_base"][jid].get(mv, 0.0) - 1e-9
                assert v["future_base"][jid].get(mv, 0.0) >= v["existing"][jid].get(mv, 0.0) - 1e-9


def test_scenarios_are_sums_of_their_components(results):
    a = results["inputs"]["study"]["assessment"]
    g = 1.005 ** (a["opening_year"] - a["base_year"])
    for peak in ("AM", "PM"):
        v = results["volumes"][peak]
        c = v["components"]
        assert v["growth_factor"] == pytest.approx(g)
        for jid in v["future_dev"]:
            for mv in v["future_dev"][jid]:
                bg = c["synthetic_background"].get(jid, {}).get(mv, 0.0)
                bus = c["bus_pcu"].get(jid, {}).get(mv, 0.0)
                com = c["committed"].get(jid, {}).get(mv, 0.0)
                dev = c["development"].get(jid, {}).get(mv, 0.0)
                assert v["existing"][jid].get(mv, 0.0) == pytest.approx(bg + bus)
                assert v["future_base"][jid].get(mv, 0.0) == pytest.approx(bg * g + bus + com)
                assert v["future_dev"][jid][mv] == pytest.approx(bg * g + bus + com + dev)


def test_reoptimised_timing_is_no_worse_than_keeping_base_timing(results):
    for peak in ("AM", "PM"):
        for jid, sc in results["junctions"][peak].items():
            assert sc["future_dev_opt"]["max_x"] <= sc["future_dev_fixed"]["max_x"] + 1e-9


def test_cycles_within_lta_range(results):
    for peak in ("AM", "PM"):
        for sc in results["junctions"][peak].values():
            for r in sc.values():
                assert 90.0 <= r["cycle"] <= 150.0


def test_criteria_rows_consistent(results):
    crit = results["criteria"]
    assert len(crit) == 2 * 3 * 2
    for c in crit:
        r = results["junctions"][c["peak"]][c["junction"]]
        assert c["delay_increase_s"] == pytest.approx(r[c["scenario"]]["delay"] - r["future_base"]["delay"])
        assert c["clears_within_3_cycles"] == (c["max_cycles_to_clear"] <= 3.0)


def test_headroom_is_lower_with_the_development(results):
    for r in results["scale_sensitivity"]["headroom"]:
        assert r["future_dev"] <= r["future_base"] + 1e-9


def test_ptal_bounds_ordered(results):
    p = results["ptal"]
    assert p["straight_line"]["access_index"] >= p["with_detour_factor"]["access_index"]


def test_ptal_sensitivity_bands(results):
    # one rail line, exit 565 m away, and 12 bus services at 363 m (straight line); the bands flip at 20.0 and 2.5
    s = {(r["walk_detour_factor"], r["rail_trains_per_hour"]): r["ptal"] for r in results["ptal_sensitivity"]}
    assert s == {(1.0, 20): "5", (1.1, 20): "4", (1.3, 20): "1b", (1.5, 20): "0", (1.0, 15): "4", (1.3, 15): "1a"}


def test_chuan_lane_case_removes_only_the_southern_trips(results):
    share_s = results["distribution"]["shares"]["S"]
    rows = {(r["case"].split()[0], r["peak"]): r for r in results["chuan_lane"]}
    for peak in ("AM", "PM"):
        pcu = results["trip_generation"]["adopted"]["pcu"][peak]
        total = pcu["out"] + pcu["in"]
        assert rows["all", peak]["development_pcu_h"] == pytest.approx(total)
        assert rows["southern", peak]["development_pcu_h"] == pytest.approx(total * (1 - share_s))
        base = results["junctions"][peak]["J1"]
        assert rows["all", peak]["max_x_future_dev_opt"] == pytest.approx(base["future_dev_opt"]["max_x"])
        assert rows["southern", peak]["max_x_future_dev_opt"] < rows["all", peak]["max_x_future_dev_opt"]


def test_tcp_fits_the_route(results):
    t = results["tcp"]
    st = t["layout"]["stations"]
    assert st["S1"] >= 0.0 and st["END"] <= t["stop_line_chainage_m"]
    assert all(c["ok"] for c in t["checks"])
    # Chuan Lane joins between the second and the third sign, as REPORT.md section 8 says
    assert st["S2"] < t["chuan_lane_chainage_m"] < st["S3"]


def _close(a, b, path="summary"):
    if isinstance(a, dict):
        assert isinstance(b, dict) and set(a) == set(b), path
        for k in a:
            _close(a[k], b[k], f"{path}.{k}")
    elif isinstance(a, list):
        assert isinstance(b, list) and len(a) == len(b), path
        for i, (x, y) in enumerate(zip(a, b)):
            _close(x, y, f"{path}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        assert a == pytest.approx(b, rel=1e-6, abs=1e-4), path
    else:
        assert a == b, path


def test_committed_results_are_current(results):
    """results/summary.json must match a fresh run (catches forgetting to rerun scripts/run_all.py). Compared
    with a small tolerance so that last-digit differences between platforms do not fail it."""
    from tia import report
    fresh = report._round(report.summarise(results))
    saved = json.loads((ROOT / "results" / "summary.json").read_text(encoding="utf-8"))
    _close(fresh, saved)
