"""Movement volumes at the study junctions: synthetic background, scheduled buses, development traffic."""
from __future__ import annotations

from . import params as P

Flows = dict[str, dict[str, float]]   # junction id -> movement id -> pcu/h


def headway_to_buses_per_hour(freq: str) -> float:
    """DataMall gives a headway range in minutes such as '9-11'. Buses per hour = 60 / mean headway.
    '-' (no service in that period) gives 0."""
    freq = (freq or "").strip()
    if freq in ("", "-"):
        return 0.0
    parts = [float(p) for p in freq.split("-") if p.strip()]
    mean = sum(parts) / len(parts)
    return 60.0 / mean if mean > 0 else 0.0


def bus_flows(junctions: list[dict], services: list[dict], peak: str) -> Flows:
    """Scheduled buses per hour on each movement, from the services listed in config/junctions.json."""
    col = "am_peak_freq_min" if peak == "AM" else "pm_peak_freq_min"
    per_hour = {(s["service"], str(s["direction"])): headway_to_buses_per_hour(s[col]) for s in services}
    out: Flows = {}
    for j in junctions:
        out[j["id"]] = {}
        for mv, lst in j.get("bus_services", {}).items():
            total = 0.0
            for item in lst:
                no, direction = item.split("/")
                if (no, direction) not in per_hour:
                    raise KeyError(f"bus service {item} not in data/inputs/bus_services.csv")
                total += per_hour[(no, direction)]
            out[j["id"]][mv] = total
    return out


def synthetic_baseline(cfg: dict, peak: str, scale: float = 1.0) -> Flows:
    """General-traffic volumes built from the SYNTHETIC inflows and turn proportions in
    config/baseline_synthetic.json. Arrivals on internal links are the sum of the upstream departures,
    so flow is conserved between junctions."""
    ext = {k: v[peak] * scale for k, v in cfg["external_inflows"].items()}
    links = {k: v for k, v in cfg["links"].items() if not k.startswith("_")}
    flows: Flows = {}
    pending = dict(links)
    while pending:
        progressed = False
        for key, sources in list(pending.items()):
            jid, approach = key.split(".")
            total, ready = 0.0, True
            for src in sources:
                if src.startswith("ext:"):
                    total += ext[src[4:]]
                else:
                    sj, smv = src.split(".")
                    if smv not in flows.get(sj, {}):
                        ready = False
                        break
                    total += flows[sj][smv]
            if not ready:
                continue
            props = cfg["turn_proportions"][jid][approach]
            named = {mv: p[peak] for mv, p in props.items() if p != "rest"}
            rest = [mv for mv, p in props.items() if p == "rest"]
            if len(rest) != 1 or not 0.0 <= sum(named.values()) <= 1.0:
                raise ValueError(f"turn proportions of {key} must name exactly one 'rest' movement and sum to <= 1")
            fj = flows.setdefault(jid, {})
            for mv, p in named.items():
                fj[mv] = total * p
            fj[rest[0]] = total * (1.0 - sum(named.values()))
            del pending[key]
            progressed = True
        if not progressed:
            raise ValueError(f"baseline links cannot be resolved: {sorted(pending)}")
    return flows


def assign(paths: dict, shares: dict[str, float], out_pcu: float, in_pcu: float) -> Flows:
    """Load departing and arriving development traffic onto the junction movements of each gateway's path."""
    flows: Flows = {}
    for gateway, share in shares.items():
        for direction, total in (("out", out_pcu), ("in", in_pcu)):
            for jid, mv in paths[gateway][direction]:
                fj = flows.setdefault(jid, {})
                fj[mv] = fj.get(mv, 0.0) + total * share
    return flows


def combine(*parts: tuple[Flows, float]) -> Flows:
    """Sum of flow sets, each multiplied by a factor (growth factor, pcu factor, ...)."""
    out: Flows = {}
    for flows, k in parts:
        for jid, mvs in flows.items():
            oj = out.setdefault(jid, {})
            for mv, v in mvs.items():
                oj[mv] = oj.get(mv, 0.0) + v * k
    return out


def growth_factor(rate: float, years: int) -> float:
    return (1.0 + rate) ** years


def bus_pcu(flows: Flows) -> Flows:
    return combine((flows, P.PCU["bus_large"]))
