"""Signal capacity, delay and queue formulas against hand calculations.

Every expected value is worked out by hand in the comment above it, not taken from the code."""
import math

import pytest

from tia import params as P
from tia import signal as S


# ---------------------------------------------------------------- Webster timing
def test_webster_optimum_cycle_hand():
    # C0 = (1.5 L + 5) / (1 - Y) = (1.5*10 + 5) / (1 - 0.6) = 20 / 0.4 = 50 s
    assert S.webster_optimum_cycle(10.0, 0.6) == pytest.approx(50.0)
    # L = 15, Y = 0.75: (22.5 + 5) / 0.25 = 110 s
    assert S.webster_optimum_cycle(15.0, 0.75) == pytest.approx(110.0)


def test_webster_cycle_is_infinite_at_or_above_saturation():
    assert math.isinf(S.webster_optimum_cycle(15.0, 1.0))
    assert math.isinf(S.webster_optimum_cycle(15.0, 1.2))


def test_choose_cycle_rounds_up_and_respects_lta_range():
    # 110 s exactly -> 110 (no rounding up past an exact multiple)
    assert S.choose_cycle(15.0, 0.75) == 110.0
    # (22.5+5)/(1-0.70) = 91.67 -> rounded up to 100
    assert S.choose_cycle(15.0, 0.70) == 100.0
    # (22.5+5)/0.4 = 68.75 -> 70 -> held at the LTA minimum of 90
    assert S.choose_cycle(15.0, 0.60) == 90.0
    # (22.5+5)/0.15 = 183 -> held at the LTA maximum of 150; Y >= 1 also gives 150
    assert S.choose_cycle(15.0, 0.85) == 150.0
    assert S.choose_cycle(15.0, 1.05) == 150.0
    assert (P.CYCLE_MIN_S, P.CYCLE_MAX_S) == (90.0, 150.0)


def test_green_splits_proportional_to_flow_ratio():
    # C = 100, L = 10, y = 0.30 and 0.15: g = 90 * 0.30/0.45 = 60 and 90 * 0.15/0.45 = 30
    g = S.green_splits(100.0, 10.0, [0.30, 0.15], [7.0, 7.0])
    assert g == pytest.approx([60.0, 30.0])


def test_green_splits_minimum_green_then_share_the_rest():
    # y = 0.40, 0.02, 0.18; L = 15, C = 90 -> 75 s to share. Proportional: 0.02/0.60*75 = 2.5 s < 10 s minimum,
    # so phase 2 gets 10 s and the other 65 s split 0.40:0.18 -> 44.83 and 20.17
    g = S.green_splits(90.0, 15.0, [0.40, 0.02, 0.18], [7.0, 10.0, 7.0])
    assert g == pytest.approx([65 * 0.40 / 0.58, 10.0, 65 * 0.18 / 0.58])
    assert sum(g) == pytest.approx(75.0)


def test_green_splits_reject_impossible_minimums():
    with pytest.raises(ValueError):
        S.green_splits(90.0, 15.0, [0.3, 0.3], [40.0, 40.0])


def test_critical_degree_of_saturation_hand():
    # X_c = Y C / (C - L) = 0.6 * 100 / 85 = 0.70588
    assert S.critical_xc(0.6, 100.0, 15.0) == pytest.approx(0.6 * 100 / 85)


# ---------------------------------------------------------------- capacity
def test_capacity_and_degree_of_saturation_hand():
    # c = s g / C = 1800 * 30 / 90 = 600 pcu/h; x = 450 / 600 = 0.75
    assert S.capacity(1800.0, 30.0, 90.0) == pytest.approx(600.0)
    assert S.degree_of_saturation(450.0, 1800.0, 30.0, 90.0) == pytest.approx(0.75)


def test_turn_factors_hcm_mirrored_for_left_hand_traffic():
    assert S.turn_factor({"T": ("through", 500.0)}) == 1.0
    assert S.turn_factor({"L": ("left", 100.0)}) == pytest.approx(0.85)
    assert S.turn_factor({"R": ("right", 100.0)}) == pytest.approx(0.95)
    # shared lane with 30% left turners: 1 - 0.15 * 0.30 = 0.955
    assert S.turn_factor({"L": ("left", 300.0), "T": ("through", 700.0)}) == pytest.approx(0.955)
    # an empty shared group must not divide by zero
    assert S.turn_factor({"L": ("left", 0.0), "T": ("through", 0.0)}) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        S.turn_factor({"L": ("left", 1.0), "R": ("right", 1.0)})


def test_saturation_flow_scales_with_lanes():
    assert S.saturation_flow(3, 2000.0, 0.95) == pytest.approx(5700.0)


def test_pedestrian_minimum_green_hcm():
    # G_p = 3.2 + L / 1.2 ; 6 m crossing -> 3.2 + 5 = 8.2 s
    assert S.ped_min_green(6.0) == pytest.approx(8.2)
    # 4 lanes x 3.2 m + 2 m median = 14.8 m; 3 lanes = 9.6 m (no median below 4 lanes)
    assert S.crossing_length(4, 3.2, 2.0) == pytest.approx(14.8)
    assert S.crossing_length(3, 3.2, 2.0) == pytest.approx(9.6)


# ---------------------------------------------------------------- delay
def test_webster_delay_hand():
    # C = 60, g = 30 (lam = 0.5), q = 360 veh/h = 0.1 veh/s, s = 1800 -> x = 360 / 900 = 0.4
    # uniform  = 60 * 0.25 / (2 * (1 - 0.2))            = 9.375
    # random   = 0.16 / (2 * 0.1 * 0.6)                 = 1.3333
    # correct. = 0.65 * (60 / 0.01)^(1/3) * 0.4^4.5     = 0.65 * 18.1712 * 0.016191 = 0.19123
    # total    = 10.5171 s
    assert S.webster_delay(60.0, 30.0, 360.0, 1800.0) == pytest.approx(10.5171, abs=1e-3)


def test_webster_delay_refuses_oversaturation():
    with pytest.raises(ValueError):
        S.webster_delay(60.0, 30.0, 950.0, 1800.0)


def test_hcm_delay_undersaturated_hand():
    # C = 90, g = 40, s = 1800, v = 640: c = 800, X = 0.8, g/C = 0.4444
    # d1 = 0.5 * 90 * 0.5556^2 / (1 - 0.8 * 0.4444) = 13.889 / 0.6444 = 21.552
    # d2 = 900 * 0.25 * [-0.2 + sqrt(0.04 + 8*0.5*1*0.8 / (800*0.25))] = 225 * (-0.2 + sqrt(0.056)) = 8.2447
    d1, d2 = S.hcm_delay(90.0, 40.0, 640.0, 1800.0)
    assert d1 == pytest.approx(21.5517, abs=1e-3)
    assert d2 == pytest.approx(8.2447, abs=1e-3)


def test_hcm_delay_oversaturated_hand():
    # v = 960 -> X = 1.2. d1 uses min(1, X) = 1: 0.5 * 90 * 0.30864 / (1 - 0.4444) = 25.000
    # d2 = 225 * [0.2 + sqrt(0.04 + 4*1.2/200)] = 225 * (0.2 + sqrt(0.064)) = 101.921
    d1, d2 = S.hcm_delay(90.0, 40.0, 960.0, 1800.0)
    assert d1 == pytest.approx(25.0, abs=1e-6)
    assert d2 == pytest.approx(101.921, abs=1e-3)


def test_webster_and_hcm_uniform_terms_agree():
    # Both share the uniform term C (1-lam)^2 / (2 (1 - lam x)) for x < 1
    lam, x = 30 / 60, 360 / 900
    uniform = 60 * (1 - lam) ** 2 / (2 * (1 - lam * x))
    assert S.hcm_delay(60.0, 30.0, 360.0, 1800.0)[0] == pytest.approx(uniform)


# ---------------------------------------------------------------- queues
def test_akcelik_overflow_queue_hand():
    # s = 1800 (0.5 veh/s), g = 40, C = 90 -> Q = 800; v = 900 -> x = 1.125
    # x0 = 0.67 + 0.5 * 40 / 600 = 0.70333; QT = 200; z = 0.125
    # N0 = 200/4 * [0.125 + sqrt(0.015625 + 12 * 0.421667 / 200)] = 50 * (0.125 + 0.20230) = 16.365
    assert S.overflow_queue(900.0, 1800.0, 40.0, 90.0) == pytest.approx(16.365, abs=1e-2)


def test_overflow_queue_zero_below_threshold():
    # x = 400 / 800 = 0.5 < x0 = 0.703
    assert S.overflow_queue(400.0, 1800.0, 40.0, 90.0) == 0.0


def test_queue_and_cycles_to_clear_hand():
    # v = 400, C = 90, g = 40: red = 50 s, arrivals in red = 400/3600 * 50 = 5.556 pcu, no overflow
    # one green discharges 1800/3600 * 40 = 20 pcu -> 0.2778 cycles
    assert S.queue_at_start_of_green(400.0, 1800.0, 40.0, 90.0) == pytest.approx(5.5556, abs=1e-3)
    assert S.cycles_to_clear(400.0, 1800.0, 40.0, 90.0) == pytest.approx(0.27778, abs=1e-4)
    # oversaturated: (16.365 + 900/3600*50) / 20 = (16.365 + 12.5) / 20 = 1.443
    assert S.cycles_to_clear(900.0, 1800.0, 40.0, 90.0) == pytest.approx(1.443, abs=1e-2)


@pytest.mark.parametrize("delay,los", [(0.0, "A"), (10.0, "A"), (10.01, "B"), (35.0, "C"), (55.01, "E"),
                                       (80.0, "E"), (80.01, "F")])
def test_level_of_service_bounds(delay, los):
    assert S.level_of_service(delay) == los


# ---------------------------------------------------------------- whole junction
TOY = {
    "id": "T", "name": "toy",
    "phases": [{"id": "A", "ped_crossing_lanes": 0}, {"id": "B", "ped_crossing_lanes": 0}],
    "lane_groups": [
        {"id": "N", "lanes": 2, "phase": "A", "class": "arterial", "movements": {"N_T": "through"}},
        {"id": "S", "lanes": 2, "phase": "A", "class": "arterial", "movements": {"S_T": "through"}},
        {"id": "E", "lanes": 1, "phase": "B", "class": "minor", "movements": {"E_L": "left"}},
    ],
}
DEFAULTS = {"lost_time_per_phase_s": 5, "lane_width_m": 3.2, "median_m": 2.0,
            "sat_flow_arterial_pcu_per_h_lane": 2000, "sat_flow_minor_pcu_per_h_lane": 1800}


def test_analyse_junction_hand():
    # Flow rates after PHF 0.95: N 1520/0.95 = 1600, S 950/0.95 = 1000, E 306/0.95 = 322.1
    # s: N, S = 4000; E = 1800 * 0.85 = 1530.  y: N 0.40, S 0.25, E 0.21053
    # Y = 0.40 + 0.21053 = 0.61053; L = 10; C0 = 20 / 0.38947 = 51.4 -> 60 -> 90 (LTA minimum)
    # greens: 80 * 0.40/0.61053 = 52.414, 80 * 0.21053/0.61053 = 27.586; x_N = x_E = 0.61053 * 90 / 80 = 0.68685
    r = S.analyse_junction(TOY, {"N_T": 1520.0, "S_T": 950.0, "E_L": 306.0}, DEFAULTS)
    assert r["y_sum"] == pytest.approx(0.40 + 306 / 0.95 / 1530, abs=1e-6)
    assert r["cycle"] == 90.0
    assert r["greens"]["A"] == pytest.approx(80 * 0.40 / r["y_sum"])
    g = {x["id"]: x for x in r["lane_groups"]}
    assert g["N"]["x"] == pytest.approx(r["y_sum"] * 90 / 80)
    assert g["E"]["x"] == pytest.approx(g["N"]["x"])          # Webster equalises the critical groups
    assert g["S"]["x"] == pytest.approx(0.25 * 90 / r["greens"]["A"])
    assert r["xc"] == pytest.approx(r["max_x"])                # with equal critical x, X_c equals the max x
    # junction delay is the flow-weighted mean of the lane-group delays
    num = sum(x["flow"] * x["delay"] for x in r["lane_groups"])
    assert r["delay"] == pytest.approx(num / sum(x["flow"] for x in r["lane_groups"]))


def test_analyse_junction_fixed_timing_is_respected():
    vols = {"N_T": 1520.0, "S_T": 950.0, "E_L": 306.0}
    base = S.analyse_junction(TOY, vols, DEFAULTS)
    more = S.analyse_junction(TOY, {**vols, "E_L": 450.0}, DEFAULTS, timing=base["timing"])
    assert more["greens"] == base["greens"] and more["cycle"] == base["cycle"]
    e = {x["id"]: x for x in more["lane_groups"]}["E"]
    assert e["x"] == pytest.approx(450 / 0.95 / 1530 * 90 / base["greens"]["B"])


def test_more_traffic_never_lowers_saturation_or_delay():
    vols = {"N_T": 1200.0, "S_T": 900.0, "E_L": 250.0}
    a = S.analyse_junction(TOY, vols, DEFAULTS)
    b = S.analyse_junction(TOY, {k: v * 1.2 for k, v in vols.items()}, DEFAULTS, timing=a["timing"])
    assert b["max_x"] > a["max_x"] and b["delay"] > a["delay"]
