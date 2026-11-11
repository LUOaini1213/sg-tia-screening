"""Mutation test of the test suite.

Each mutant is one deliberate bug: a single exact-string replacement in the source. For every mutant the
files the tests need are copied to a scratch directory, the bug is applied, and the full pytest suite runs.
A mutant is *killed* when the suite fails. The unmodified suite runs first and must pass.

tests/test_pipeline.py::test_committed_results_are_current compares a fresh run with the committed
results/summary.json, so it fails on almost any change. To show that the suite catches the bugs through the
hand-calculated checks and not only through that snapshot, each mutant is also scored with the snapshot test
ignored ("killed without the snapshot").

    python mutation/run_mutants.py [--workers 4]

Writes results/mutation_report.json. Run scripts/run_all.py afterwards to put the result in README.md.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
COPY = ["tia", "tests", "config", "data/inputs", "results/summary.json", "pytest.ini"]
SNAPSHOT = "test_committed_results_are_current"

# (id, file, original snippet, mutated snippet, what the bug means)
MUTANTS = [
    ("M01", "tia/signal.py", "return (1.5 * lost_time + 5.0) / (1.0 - y_sum)",
     "return (1.5 * lost_time + 5.0) / (1.0 + y_sum)", "Webster optimum cycle: 1 + Y instead of 1 - Y"),
    ("M02", "tia/signal.py", "c = math.ceil(c0 / step - 1e-9) * step", "c = math.floor(c0 / step + 1e-9) * step",
     "cycle rounded down instead of up"),
    ("M03", "tia/signal.py", "return min(max(c, cmin), cmax)", "return max(c, cmin)",
     "cycle no longer capped at LTA's 150 s"),
    ("M04", "tia/signal.py", "g[i] = rest * (y_crit[i] / y_free) if y_free > 0 else rest / len(free)",
     "g[i] = rest / len(free)", "greens split equally instead of by flow ratio"),
    ("M05", "tia/signal.py", "return y_sum * cycle / (cycle - lost_time)", "return y_sum * cycle / cycle",
     "critical X_c ignores lost time"),
    ("M06", "tia/signal.py", "return sat_flow * green / cycle", "return sat_flow * cycle / green",
     "capacity uses C/g instead of g/C"),
    ("M07", "tia/signal.py", "uniform = cycle * (1.0 - lam) ** 2 / (2.0 * (1.0 - lam * x))",
     "uniform = cycle * (1.0 - lam) / (2.0 * (1.0 - lam * x))", "Webster uniform delay: (1-lam) not squared"),
    ("M08", "tia/signal.py", "correction = 0.65 * (cycle / q ** 2) ** (1.0 / 3.0) * x ** (2.0 + 5.0 * lam)",
     "correction = 0.65 * (cycle / q ** 2) ** (1.0 / 3.0) * x ** (2.0 + 5.0)",
     "Webster correction term: exponent 2 + 5 instead of 2 + 5 lam"),
    ("M09", "tia/signal.py", "d1 = 0.5 * cycle * (1.0 - lam) ** 2 / (1.0 - min(1.0, x) * lam)",
     "d1 = 0.5 * cycle * (1.0 - lam) ** 2 / (1.0 - x * lam)", "HCM uniform delay without the min(1, X) cap"),
    ("M10", "tia/signal.py", "8.0 * k * i_up * x / (cap * period_h)", "4.0 * k * i_up * x / (cap * period_h)",
     "HCM incremental delay: 4 k I X instead of 8 k I X"),
    ("M11", "tia/signal.py", "x0 = 0.67 + (sat_flow / 3600.0) * green / 600.0",
     "x0 = 0.67 + sat_flow * green / 600.0", "Akcelik x0 with s in pcu/h instead of pcu/s"),
    ("M12", "tia/signal.py", "return qt / 4.0 * (z + math.sqrt(z * z + 12.0 * (x - x0) / qt))",
     "return qt / 2.0 * (z + math.sqrt(z * z + 12.0 * (x - x0) / qt))", "overflow queue QT/2 instead of QT/4"),
    ("M13", "tia/signal.py", "return 1.0 - P.F_LEFT_SHARED_SLOPE * p_left", "return 1.0 - P.F_LEFT_SHARED_SLOPE",
     "shared-lane factor ignores the share of turners"),
    ("M14", "tia/signal.py", "q = sum(v for _, v in turns.values()) / peak_flow_factor",
     "q = sum(v for _, v in turns.values()) * peak_flow_factor", "peak flow factor multiplied instead of divided"),
    ("M15", "tia/signal.py", "return P.PED_START_S + crossing_m / P.PED_SPEED_M_S",
     "return P.PED_START_S + crossing_m * P.PED_SPEED_M_S", "pedestrian green: L x S_p instead of L / S_p"),
    ("M16", "tia/signal.py", "y_crit = [max(g[\"y\"] for g in groups if g[\"phase\"] == ph) for ph in phases]",
     "y_crit = [min(g[\"y\"] for g in groups if g[\"phase\"] == ph) for ph in phases]",
     "critical flow ratio takes the smallest group of a phase"),
    ("M17", "tia/tripgen.py", "    am_out = daily_pcu * phi_am", "    am_out = daily_pcu",
     "AM peak-hour share not applied"),
    ("M18", "tia/tripgen.py", "veh_per_commuter = {CAR: 1.0 / car_occupancy,", "veh_per_commuter = {CAR: car_occupancy,",
     "car occupancy multiplied instead of divided"),
    ("M19", "tia/tripgen.py", "pcu_factor = {CAR: P.PCU[\"car\"], TAXI: P.PCU[\"taxi\"], MOTORCYCLE: P.PCU[\"motorcycle\"],",
     "pcu_factor = {CAR: P.PCU[\"car\"], TAXI: P.PCU[\"taxi\"], MOTORCYCLE: P.PCU[\"car\"],",
     "motorcycles counted as 1 pcu instead of 0.7"),
    ("M20", "tia/tripgen.py", "    total = sum(by_hour[h] for h in range(window[0], window[1] + 1))",
     "    total = sum(by_hour[h] for h in range(window[0], window[1]))", "peak-hour window drops its last hour"),
    ("M21", "tia/distribution.py", "return math.degrees(math.atan2(x1 - x0, y1 - y0)) % 360.0",
     "return math.degrees(math.atan2(y1 - y0, x1 - x0)) % 360.0", "bearing measured from east, anticlockwise"),
    ("M22", "tia/distribution.py", "return b >= start or b < end", "return b >= start and b < end",
     "sector through north never matches"),
    ("M23", "tia/network.py", "return 60.0 / mean if mean > 0 else 0.0", "return 60.0 * mean if mean > 0 else 0.0",
     "bus headway turned into frequency the wrong way"),
    ("M24", "tia/network.py", "fj[rest[0]] = total * (1.0 - sum(named.values()))", "fj[rest[0]] = total",
     "'rest' movement takes the whole approach (flow not conserved)"),
    ("M25", "tia/network.py", "    return (1.0 + rate) ** years", "    return 1.0 + rate * years",
     "growth compounded linearly"),
    ("M26", "tia/pipeline.py", "future_dev = network.combine((future_base, 1.0), (dev, 1.0))",
     "future_dev = network.combine((future_base, 1.0), (dev, 0.5))", "only half the development traffic loaded"),
    ("M27", "tia/ptal.py", "return 0.5 * 60.0 / per_hour", "return 60.0 / per_hour",
     "PTAL waiting time is the full headway"),
    ("M28", "tia/ptal.py", "r[\"weight\"] = 1.0 if i == 0 else 0.5", "r[\"weight\"] = 1.0",
     "PTAL gives every service at a stop full weight"),
    ("M29", "tia/ptal.py", "MODAL_PREFERENCE_MIN = {\"bus\": 1.5, \"rail\": 0.83}",
     "MODAL_PREFERENCE_MIN = {\"bus\": 0.83, \"rail\": 1.5}", "PTAL modal preference values swapped"),
    ("M30", "tia/tcp.py", "50: (240, 180, 120)", "50: (240, 180, 60)", "COP 3rd-sign distance at 50 km/h wrong"),
    ("M31", "tia/tcp.py", "taper_start = work_start - buffer - taper", "taper_start = work_start - taper",
     "longitudinal safety buffer left out of the layout"),
    ("M32", "tia/tcp.py", "TAPER = {\"merging\": {90: 200, 80: 150, 70: 120, 60: 80, 50: 40, 40: 20},",
     "TAPER = {\"merging\": {90: 200, 80: 150, 70: 120, 60: 80, 50: 20, 40: 20},",
     "merging taper at 50 km/h uses the shifting-taper length"),
]


def copy_repo(dst: Path) -> None:
    for rel in COPY:
        src = REPO / rel
        if src.is_dir():
            shutil.copytree(src, dst / rel, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        else:
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst / rel)


def run_pytest(cwd: Path) -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "-rfE", "-p", "no:cacheprovider"],
                       cwd=cwd, capture_output=True, text=True, timeout=900)
    return p.returncode, p.stdout + p.stderr


def run_mutant(m) -> dict:
    mid, rel, old, new, desc = m
    with tempfile.TemporaryDirectory(prefix=f"mut_{mid}_") as tmp:
        tmp = Path(tmp)
        copy_repo(tmp)
        path = tmp / rel
        src = path.read_text(encoding="utf-8")
        n = src.count(old)
        if n != 1:
            return {"id": mid, "file": rel, "desc": desc, "killed": None, "error": f"snippet found {n} times"}
        path.write_text(src.replace(old, new), encoding="utf-8")
        t0 = time.time()
        code, out = run_pytest(tmp)
        failed = sorted(set(re.findall(r"(?:FAILED|ERROR) (tests/\S+?)(?: - |\s|$)", out)))
        others = [f for f in failed if SNAPSHOT not in f]
        return {"id": mid, "file": rel, "desc": desc, "killed": code != 0,
                "killed_without_snapshot": bool(others) or (code != 0 and not failed),
                "failing_tests": len(failed), "example_failure": (others or failed or [None])[0],
                "seconds": round(time.time() - t0, 1)}


def main(workers: int) -> None:
    with tempfile.TemporaryDirectory(prefix="mut_base_") as tmp:
        copy_repo(Path(tmp))
        code, out = run_pytest(Path(tmp))
        if code != 0:
            print(out)
            sys.exit("the unmodified suite fails; fix it before mutation testing")
        m = re.search(r"(\d+) passed", out)
        baseline = int(m.group(1)) if m else None
    with ThreadPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(run_mutant, MUTANTS))
    bad = [r for r in res if r["killed"] is None]
    if bad:
        sys.exit(f"mutant snippets not found exactly once: {bad}")
    killed = sum(r["killed"] for r in res)
    killed_ns = sum(r["killed_without_snapshot"] for r in res)
    report = {"baseline_tests": baseline, "total": len(res), "killed": killed, "survived": len(res) - killed,
              "killed_without_snapshot": killed_ns, "mutants": res}
    (REPO / "results" / "mutation_report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    for r in res:
        tag = "killed  " if r["killed_without_snapshot"] else ("snapshot" if r["killed"] else "SURVIVED")
        print(f"{r['id']} {tag} {r['desc']}  [{r['failing_tests']} failing, e.g. {r['example_failure']}]")
    print(f"\n{killed}/{len(res)} killed by the full suite, {killed_ns}/{len(res)} without the snapshot test; "
          f"baseline {baseline} tests passed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    main(ap.parse_args().workers)
