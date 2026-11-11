"""Trip generation for a private residential development.

LTA asks for trip rates surveyed at similar developments agreed with LTA (TIA Guidelines s5.3) and does not
publish a rate table. The same section allows an estimate "from first principles" where no comparable site
exists. This module does that from public Singapore statistics, and sets it against published overseas rates.

First-principles chain (AM peak, leaving home):
    households        = units x occupancy
    employed persons  = households x employed persons per condominium household        (Census 2020)
    commuters by mode = employed persons x mode share of condominium residents           (Census 2020)
    peak-hour persons = commuters x share of the morning's departures in the peak hour   (DataMall bus tap-ins)
    vehicles          = car persons / car occupancy, one vehicle per taxi, motorcycle or lorry commuter
The PM peak uses the same commuters returning, with the PM peak-hour share from bus tap-outs.
The counter-peak direction (arrivals in the AM, departures in the PM) is the peak direction times the
attraction/generation ratio of a published rate table.
"""
from __future__ import annotations

from . import params as P

CAR = "Car Only"
TAXI = "Taxi/Private Hire Car Only"
MOTORCYCLE = "Motorcycle/Scooter Only"
LORRY = "Lorry/Pickup Only"
NO_TRANSPORT = "No Transport Required"
PT_MODES = ["Public Bus Only", "Rail (MRT/LRT) Only", "Rail (MRT/LRT) & Public Bus Only",
            "Combination of Rail (MRT/LRT) and/or Public Bus, with Other Modes"]


def employed_per_household(row: dict) -> float:
    """Mean number of employed persons per household from the Census table of households by number of employed
    persons. The open class '5 or more' is counted as 5, which slightly understates the mean."""
    counts = {0: "NoEmployedPerson", 1: "1EmployedPerson", 2: "2EmployedPersons", 3: "3EmployedPersons",
              4: "4EmployedPersons", 5: "5orMoreEmployedPersons"}
    total = float(row["Total"])
    return sum(n * float(row[col]) for n, col in counts.items()) / total


def mode_shares(rows: list[dict]) -> dict[str, float]:
    """Share of each usual mode of transport to work among employed residents (the 'Total' row is the base)."""
    total = next(float(r["employed_residents"]) for r in rows if r["mode"] == "Total")
    return {r["mode"]: float(r["employed_residents"]) / total for r in rows if r["mode"] != "Total"}


def peak_hour_share(profile: list[dict], column: str, window: tuple[int, int], search: tuple[int, int]) -> dict:
    """Largest hourly count within `search` (inclusive clock hours) as a share of the total over `window`."""
    by_hour = {int(r["hour"]): float(r[column]) for r in profile}
    total = sum(by_hour[h] for h in range(window[0], window[1] + 1))
    hour = max(range(search[0], search[1] + 1), key=lambda h: by_hour[h])
    return {"hour": hour, "share": by_hour[hour] / total, "peak_count": by_hour[hour], "window_count": total}


def first_principles(units: int, occupancy: float, emp_per_hh: float, shares: dict[str, float], phi_am: float,
                     phi_pm: float, car_occupancy: float, am_att_per_gen: float, pm_gen_per_att: float) -> dict:
    """Peak-hour person and vehicle trips. Returns pcu/h by direction and the intermediate steps."""
    employed = units * occupancy * emp_per_hh
    commuters = {m: employed * s for m, s in shares.items()}
    veh_per_commuter = {CAR: 1.0 / car_occupancy, TAXI: 1.0, MOTORCYCLE: 1.0, LORRY: 1.0}
    pcu_factor = {CAR: P.PCU["car"], TAXI: P.PCU["taxi"], MOTORCYCLE: P.PCU["motorcycle"], LORRY: P.PCU["lgv"]}
    daily_veh = {m: commuters.get(m, 0.0) * veh_per_commuter[m] for m in veh_per_commuter}
    daily_pcu = sum(daily_veh[m] * pcu_factor[m] for m in daily_veh)
    am_out = daily_pcu * phi_am
    pm_in = daily_pcu * phi_pm
    am_in = am_out * am_att_per_gen
    pm_out = pm_in * pm_gen_per_att
    pt_commuters = sum(commuters.get(m, 0.0) for m in PT_MODES)
    return {
        "units": units, "employed_residents": employed, "commuters_by_mode": commuters,
        "commuter_vehicles_by_mode": daily_veh, "commuter_pcu": daily_pcu,
        "pt_commuters": pt_commuters, "pt_persons_am_peak": pt_commuters * phi_am,
        "pt_persons_pm_peak": pt_commuters * phi_pm,
        "pcu": {"AM": {"out": am_out, "in": am_in}, "PM": {"out": pm_out, "in": pm_in}},
        "rate_per_unit": {"am_gen": am_out / units, "am_att": am_in / units,
                          "pm_gen": pm_out / units, "pm_att": pm_in / units},
    }


def from_rates(units: int, rates: dict[str, float]) -> dict:
    """Trips from a published rate table in pcu/hr/flat (generation = leaving, attraction = arriving)."""
    return {"AM": {"out": units * rates["am_gen"], "in": units * rates["am_att"]},
            "PM": {"out": units * rates["pm_gen"], "in": units * rates["pm_att"]}}


def scale_by_units(pcu: dict, units_from: int, units_to: int) -> dict:
    """The same per-unit rates applied to another number of units."""
    k = units_to / units_from
    return {pk: {d: v * k for d, v in dirs.items()} for pk, dirs in pcu.items()}
