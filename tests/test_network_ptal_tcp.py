"""Network loading, PTAL steps and COP layout distances."""
import pytest

from tia import network as N
from tia import ptal as PT
from tia import tcp as TCP


# ---------------------------------------------------------------- network
@pytest.mark.parametrize("freq,per_hour", [("9-11", 6.0), ("08-15", 60 / 11.5), ("12-12", 5.0), ("-", 0.0),
                                           ("", 0.0)])
def test_headway_parsing(freq, per_hour):
    assert N.headway_to_buses_per_hour(freq) == pytest.approx(per_hour)


def test_growth_factor():
    # 0.5% a year for 6 years: 1.005^6 = 1.030378
    assert N.growth_factor(0.005, 6) == pytest.approx(1.030378, abs=1e-6)


def test_synthetic_baseline_conserves_flow(baseline):
    for peak in ("AM", "PM"):
        f = N.synthetic_baseline(baseline, peak)
        ext = {k: v[peak] for k, v in baseline["external_inflows"].items()}
        # each approach splits its whole inflow
        assert f["J1"]["NB_L"] + f["J1"]["NB_T"] == pytest.approx(ext["LC_S_NB"])
        assert f["J3"]["EB_T"] + f["J3"]["EB_R"] == pytest.approx(ext["AMK_EB"])
        # what leaves one junction arrives at the next
        assert f["J2"]["NB_T"] + f["J2"]["NB_R"] == pytest.approx(f["J1"]["NB_T"] + f["J1"]["CG_L"])
        assert f["J1"]["SB_T"] + f["J1"]["SB_R"] == pytest.approx(f["J2"]["SB_T"] + f["J2"]["WB_L"])
        assert f["J3"]["NB_L"] + f["J3"]["NB_R"] == pytest.approx(f["J2"]["NB_T"] + f["J2"]["WB_R"])
        # turn proportion applied as stated
        assert f["J2"]["NB_R"] == pytest.approx((f["J1"]["NB_T"] + f["J1"]["CG_L"])
                                                * baseline["turn_proportions"]["J2"]["NB"]["NB_R"][peak])


def test_synthetic_baseline_scales_linearly(baseline):
    a = N.synthetic_baseline(baseline, "AM")
    b = N.synthetic_baseline(baseline, "AM", scale=1.3)
    for j in a:
        for mv in a[j]:
            assert b[j][mv] == pytest.approx(1.3 * a[j][mv])


def test_assign_puts_every_trip_on_its_path():
    paths = {"S": {"out": [["J1", "CG_R"]], "in": [["J1", "NB_L"]]},
             "W": {"out": [["J1", "CG_L"], ["J2", "NB_T"]], "in": [["J2", "SB_T"], ["J1", "SB_R"]]}}
    f = N.assign(paths, {"S": 0.6, "W": 0.4}, 100.0, 50.0)
    assert f["J1"] == {"CG_R": pytest.approx(60), "NB_L": pytest.approx(30), "CG_L": pytest.approx(40),
                       "SB_R": pytest.approx(20)}
    assert f["J2"] == {"NB_T": pytest.approx(40), "SB_T": pytest.approx(20)}
    # everything leaving the site passes the first junction exactly once
    assert f["J1"]["CG_R"] + f["J1"]["CG_L"] == pytest.approx(100.0)


def test_combine_and_bus_pcu():
    a = {"J1": {"X": 10.0}}
    b = {"J1": {"X": 2.0, "Y": 4.0}, "J2": {"Z": 1.0}}
    assert N.combine((a, 1.0), (b, 2.0)) == {"J1": {"X": 14.0, "Y": 8.0}, "J2": {"Z": 2.0}}
    assert N.bus_pcu({"J1": {"X": 4.0}}) == {"J1": {"X": 10.0}}        # 2.5 pcu per large bus (LTA Table 5.1)


def test_bus_flows_sum_services():
    junctions = [{"id": "J1", "bus_services": {"NB_T": ["1/1", "2/1"]}}]
    services = [{"service": "1", "direction": "1", "am_peak_freq_min": "10-10", "pm_peak_freq_min": "-"},
                {"service": "2", "direction": "1", "am_peak_freq_min": "5-7", "pm_peak_freq_min": "12-12"}]
    assert N.bus_flows(junctions, services, "AM")["J1"]["NB_T"] == pytest.approx(6 + 10)
    assert N.bus_flows(junctions, services, "PM")["J1"]["NB_T"] == pytest.approx(5)
    with pytest.raises(KeyError):
        N.bus_flows([{"id": "J1", "bus_services": {"X": ["9/9"]}}], services, "AM")


# ---------------------------------------------------------------- PTAL (LTA Annex H)
def test_ptal_waiting_and_edf_hand():
    # Annex H example: 12 buses an hour -> interval 5 min, SWT 2.5 min
    assert PT.scheduled_waiting_time(12.0) == pytest.approx(2.5)
    # bus, 5 min walk, 12/h: AWT = 2.5 + 1.5 = 4; TAT = 9; EDF = 0.5 * 60 / 9 = 3.333
    assert PT.equivalent_doorstep_frequency(5.0, 12.0, "bus") == pytest.approx(30 / 9)
    # rail, 8 min walk, 20/h: SWT 1.5 + 0.83 = 2.33; TAT 10.33; EDF = 30 / 10.33 = 2.9032
    assert PT.equivalent_doorstep_frequency(8.0, 20.0, "rail") == pytest.approx(30 / 10.33)


def test_ptal_weights_dominant_service_per_stop():
    svc = [{"service": "a", "mode": "bus", "sap": "S1", "walk_m": 400.0, "per_hour": 12.0},   # walk 5 min
           {"service": "b", "mode": "bus", "sap": "S1", "walk_m": 400.0, "per_hour": 6.0},
           {"service": "a", "mode": "bus", "sap": "S2", "walk_m": 100.0, "per_hour": 12.0}]   # same service, nearer
    r = PT.access_index(svc)
    # 'a' counted once at the nearer stop S2: walk 1.25 min, TAT 5.25, EDF 5.714, weight 1 (only service at S2)
    # 'b' at S1: SWT 5 + 1.5 = 6.5, TAT 11.5, EDF 2.609, weight 1 (dominant at S1 once 'a' moved to S2)
    assert r["access_index"] == pytest.approx(30 / 5.25 + 30 / 11.5)
    svc2 = [{"service": "a", "mode": "bus", "sap": "S1", "walk_m": 160.0, "per_hour": 12.0},
            {"service": "b", "mode": "bus", "sap": "S1", "walk_m": 160.0, "per_hour": 6.0}]
    # both at S1, walk 2 min: EDF a = 30/6 = 5, EDF b = 30/8.5 = 3.529 at half weight
    assert PT.access_index(svc2)["access_index"] == pytest.approx(5 + 0.5 * 30 / 8.5)


def test_ptal_walk_limits():
    svc = [{"service": "far bus", "mode": "bus", "sap": "S", "walk_m": 401.0, "per_hour": 30.0},
           {"service": "rail", "mode": "rail", "sap": "M", "walk_m": 799.0, "per_hour": 20.0}]
    r = PT.access_index(svc)
    assert [s["service"] for s in r["services"]] == ["rail"]


@pytest.mark.parametrize("ai,band", [(0.0, "0"), (0.01, "1a"), (2.5, "1a"), (2.51, "1b"), (10.0, "2"),
                                     (25.01, "6"), (70.0, "8"), (70.01, "9")])
def test_ptal_bands(ai, band):
    assert PT.band(ai) == band


# ---------------------------------------------------------------- COP layout
def test_cop_tables_50_and_60_kmh():
    lay = TCP.layout(50, work_start=500.0, work_length=30.0)
    assert (lay["taper_m"], lay["longitudinal_buffer_m"], lay["end_taper_m"]) == (40, 10, 20)
    assert lay["sign_distance_before_taper_m"] == {"S1": 240, "S2": 180, "S3": 120}
    assert lay["lateral_buffer_m"] == {"desirable": 0.5, "absolute": 0.3}
    lay60 = TCP.layout(60, work_start=500.0, work_length=30.0)
    assert (lay60["taper_m"], lay60["longitudinal_buffer_m"]) == (80, 20)
    assert lay60["sign_distance_before_taper_m"]["S1"] == 320


def test_layout_stations_in_order_and_hand_positions():
    lay = TCP.layout(50, work_start=500.0, work_length=30.0)
    st = lay["stations"]
    # taper starts 10 m buffer + 40 m taper before the work area: 450; signs at 450 - 240/180/120
    assert st["LSM1"] == pytest.approx(450.0)
    assert (st["S1"], st["S2"], st["S3"]) == (pytest.approx(210.0), pytest.approx(270.0), pytest.approx(330.0))
    assert st["end_taper_end"] == pytest.approx(550.0) and st["END"] == pytest.approx(580.0)
    order = ["S1", "S2", "S3", "LSM1", "LSM2", "work_start", "work_end", "end_taper_end", "END"]
    assert all(st[a] < st[b] for a, b in zip(order, order[1:]))
    assert lay["zone_lengths_m"]["total"] == pytest.approx(240 + 40 + 10 + 30 + 20 + 30)
    # 6 m spacing on a minor road: 40 m taper -> cones at 0, 6, ..., 36 = 7
    assert lay["devices"]["taper_cones"] == 7


def test_layout_rejects_untabulated_speed():
    with pytest.raises(KeyError):
        TCP.layout(55, 100.0, 10.0)


def test_checks_flag_problems():
    lay = TCP.layout(50, work_start=200.0, work_length=30.0)        # S1 would sit at -90 m
    c = {x["check"]: x["ok"] for x in TCP.checks(lay, 400.0, 400.0, {"AM": 1700.0}, 1600.0, {"AM": 200.0})}
    assert c["First warning sign lies on the approach route"] is False
    assert c["One open lane carries the demand (AM peak)"] is False
    assert c["Queue from the downstream signal stays clear of the work zone (AM peak)"] is False


def test_point_at_polyline():
    line = [(0.0, 0.0), (100.0, 0.0), (100.0, 50.0)]
    assert TCP.polyline_length(line) == pytest.approx(150.0)
    x, y, h = TCP.point_at(line, 120.0)
    assert (x, y) == (pytest.approx(100.0), pytest.approx(20.0))
