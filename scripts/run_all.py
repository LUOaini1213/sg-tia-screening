"""Run the assessment, write results/, the figures, REPORT.md and README.md.

    python scripts/run_all.py

Reads only config/ and data/inputs/ (committed), so it runs offline. README.md is rendered from
docs/README.template.md; the test count and mutation result come from results/mutation_report.json, which
mutation/run_mutants.py writes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tia import figures, pipeline, report  # noqa: E402


def main() -> None:
    R = pipeline.run()
    summary = report.write_results(R)
    names = figures.all_figures(R, ROOT / "results" / "figures")
    (ROOT / "REPORT.md").write_text(report.render_report(R), encoding="utf-8", newline="\n")
    mpath = ROOT / "results" / "mutation_report.json"
    mutation = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else None
    n_tests = mutation.get("baseline_tests") if mutation else None
    template = (ROOT / "docs" / "README.template.md").read_text(encoding="utf-8")
    (ROOT / "README.md").write_text(report.render_readme(R, summary, template, mutation, n_tests), encoding="utf-8", newline="\n")
    tg = R["trip_generation"]["adopted"]["pcu"]
    print(f"trips AM {tg['AM']['out']:.0f} out / {tg['AM']['in']:.0f} in, PM {tg['PM']['out']:.0f} out / "
          f"{tg['PM']['in']:.0f} in (pcu/h)")
    for k, v in summary["junctions"].items():
        print(f"{k}: future base x {v['future_base']['max_x']:.3f} -> with development {v['future_dev_opt']['max_x']:.3f}")
    print("figures:", ", ".join(names))


if __name__ == "__main__":
    main()
