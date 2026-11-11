"""Trip generation and distribution arithmetic."""
import pytest

from tia import distribution as D
from tia import tripgen as T


def test_employed_per_household_hand():
    # 10 households: 2 with none, 3 with one, 4 with two, 1 with five or more -> (0 + 3 + 8 + 5) / 10 = 1.6
    row = {"Total": "10", "NoEmployedPerson": "2", "1EmployedPerson": "3", "2EmployedPersons": "4",
           "3EmployedPersons": "0", "4EmployedPersons": "0", "5orMoreEmployedPersons": "1"}
    assert T.employed_per_household(row) == pytest.approx(1.6)


def test_mode_shares_use_the_total_row_as_base():
    rows = [{"mode": "Total", "employed_residents": "200"}, {"mode": "Car Only", "employed_residents": "80"},
            {"mode": "Public Bus Only", "employed_residents": "50"}]
    s = T.mode_shares(rows)
    assert s == {"Car Only": pytest.approx(0.4), "Public Bus Only": pytest.approx(0.25)}


def test_peak_hour_share_hand():
    prof = [{"hour": h, "tap_in": v} for h, v in enumerate([0] * 5 + [10, 30, 50, 40, 20, 10, 10] + [99] * 12)]
    # window 05-11 sums 10+30+50+40+20+10+10 = 170; busiest in 06-09 is 07:00 with 50 -> 0.2941
    r = T.peak_hour_share(prof, "tap_in", (5, 11), (6, 9))
    assert r["hour"] == 7
    assert r["share"] == pytest.approx(50 / 170)


def test_first_principles_hand():
    # 100 units x 1.0 x 1.5 = 150 employed. Car 40% = 60, taxi 10% = 15, motorcycle 10% = 15, lorry 0.
    # car occupancy 1.25 -> 48 cars. pcu = 48 + 15 + 15 * 0.7 = 73.5 a day.
    # AM out = 73.5 * 0.25 = 18.375; AM in = 18.375 * 0.5 = 9.1875
    # PM in = 73.5 * 0.2 = 14.7; PM out = 14.7 * 0.6 = 8.82
    shares = {T.CAR: 0.4, T.TAXI: 0.1, T.MOTORCYCLE: 0.1, T.LORRY: 0.0, "Public Bus Only": 0.4}
    r = T.first_principles(100, 1.0, 1.5, shares, 0.25, 0.20, 1.25, 0.5, 0.6)
    assert r["commuter_pcu"] == pytest.approx(73.5)
    assert r["pcu"]["AM"] == {"out": pytest.approx(18.375), "in": pytest.approx(9.1875)}
    assert r["pcu"]["PM"] == {"out": pytest.approx(8.82), "in": pytest.approx(14.7)}
    assert r["pt_persons_am_peak"] == pytest.approx(150 * 0.4 * 0.25)
    assert r["rate_per_unit"]["am_gen"] == pytest.approx(0.18375)


def test_lorry_counts_at_light_goods_pcu():
    # one lorry commuter a day at pcu 1.5 (LTA Table 5.1, LGV), whole day in the peak hour
    r = T.first_principles(1, 1.0, 1.0, {T.CAR: 0.0, T.TAXI: 0.0, T.MOTORCYCLE: 0.0, T.LORRY: 1.0}, 1.0, 1.0, 1.0,
                           0.0, 0.0)
    assert r["pcu"]["AM"]["out"] == pytest.approx(1.5)


def test_from_rates_and_scaling():
    rates = {"am_gen": 0.1, "am_att": 0.05, "pm_gen": 0.04, "pm_att": 0.06}
    r = T.from_rates(200, rates)
    assert r == {"AM": {"out": pytest.approx(20), "in": pytest.approx(10)},
                 "PM": {"out": pytest.approx(8), "in": pytest.approx(12)}}
    assert T.scale_by_units(r, 200, 500)["PM"]["in"] == pytest.approx(30)


@pytest.mark.parametrize("dx,dy,b", [(0, 1, 0.0), (1, 0, 90.0), (0, -1, 180.0), (-1, 0, 270.0), (1, 1, 45.0),
                                     (-1, 1, 315.0)])
def test_bearing_is_clockwise_from_north(dx, dy, b):
    assert D.bearing(10.0, 20.0, 10.0 + dx, 20.0 + dy) == pytest.approx(b)


def test_sector_wraps_through_north():
    assert D.in_sector(350.0, 265.0, 15.0)
    assert D.in_sector(10.0, 265.0, 15.0)
    assert not D.in_sector(15.0, 265.0, 15.0)     # end is exclusive
    assert D.in_sector(135.0, 135.0, 265.0)       # start is inclusive
    assert not D.in_sector(100.0, 135.0, 265.0)


def test_configured_gateway_sectors_tile_the_circle(study):
    gws = study["distribution"]["gateways"]
    for b in range(360):
        assert sum(D.in_sector(b + 0.5, g["bearing_from"], g["bearing_to"]) for g in gws.values()) == 1


def test_gateway_shares_hand():
    gws = {"N": {"bearing_from": 315, "bearing_to": 45}, "E": {"bearing_from": 45, "bearing_to": 135},
           "S": {"bearing_from": 135, "bearing_to": 225}, "W": {"bearing_from": 225, "bearing_to": 315}}
    cents = [{"planning_area": "A", "x": "0", "y": "100"}, {"planning_area": "B", "x": "100", "y": "0"},
             {"planning_area": "C", "x": "0", "y": "-50"}]
    work = [{"workplace_planning_area": "A", "car_or_taxi_commuters": "30"},
            {"workplace_planning_area": "B", "car_or_taxi_commuters": "10"},
            {"workplace_planning_area": "C", "car_or_taxi_commuters": "60"},
            {"workplace_planning_area": "Nowhere", "car_or_taxi_commuters": "500"}]
    r = D.gateway_shares(work, cents, (0.0, 0.0), gws)
    assert r["shares"] == {"N": pytest.approx(0.3), "E": pytest.approx(0.1), "S": pytest.approx(0.6),
                           "W": pytest.approx(0.0)}
    assert r["unmatched"] == [{"workplace": "Nowhere", "commuters": 500.0}]
