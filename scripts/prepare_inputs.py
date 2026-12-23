"""Turn the raw downloads in data/raw/ into the small, committed inputs in data/inputs/.

Needs shapely and pyproj (requirements-tools.txt). The analysis and the tests only read data/inputs/.

    python scripts/prepare_inputs.py

What it writes (all coordinates also given in SVY21 / EPSG:3414 metres):
  site.geojson                     the site polygon: MP2025 parcels at URA's site-plan point (see build_site)
  site_context.json                planning area/region of the site
  osm_roads.geojson                OSM road centrelines in the study area (ODbL)
  osm_signals.csv                  OSM traffic-signal nodes in the study area (ODbL)
  mrt_exits.csv                    LTA MRT exits within 1.2 km
  bus_stops.csv                    DataMall bus stops within 1.2 km
  bus_services.csv                 DataMall peak headways of the services named in config/junctions.json
  bus_hourly_profile.csv           DataMall passenger volume by hour (Aug 2026, weekday) summed over stops near the site
  census_condo_mode.csv            Census 2020 mode to work, condominiums & other apartments column
  census_condo_households.csv      Census 2020 households by number of employed persons, condominiums row
  census_mode_planning_area.csv    Census 2020 mode to work, the site's planning area row (context only)
  census_workplace_car.csv         Census 2020 car/taxi commuters by workplace planning area, the site's region
  workplace_pa_centroids.csv       MP2019 planning-area centroids (for the distribution)
  speedbands_summary.csv           DataMall speed-band samples on links within 250 m of J1-J3, weekdays,
                                   averaged by junction, road, direction and hour
  manifest.csv                     SHA-256 of every input file and the raw files it came from
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import Point, mapping, shape
from shapely.ops import transform, unary_union

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DM = RAW / "datamall"
OUT = ROOT / "data" / "inputs"
CFG = json.loads((ROOT / "config" / "study.json").read_text(encoding="utf-8"))
JCFG = json.loads((ROOT / "config" / "junctions.json").read_text(encoding="utf-8"))

TO_SVY = Transformer.from_crs("EPSG:4326", "EPSG:3414", always_xy=True)
POI = (CFG["site"]["ura_site_plan_point"]["lon"], CFG["site"]["ura_site_plan_point"]["lat"])
POI_XY = TO_SVY.transform(*POI)


def svy(lon, lat):
    x, y = TO_SVY.transform(lon, lat)
    return round(x, 1), round(y, 1)


def dist_poi(lon, lat):
    x, y = TO_SVY.transform(lon, lat)
    return math.hypot(x - POI_XY[0], y - POI_XY[1])


def sha256(path: Path) -> str:
    """SHA-256 of the file with line endings normalised to LF, so the hash does not depend on the checkout."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def write_csv(name, rows, fields):
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def build_site():
    """Site polygon = union of the MP2025 land-use parcels zoned RESIDENTIAL with GPR 2.5 that lie within 150 m of
    the point on URA's site location plan (a drain reserve can split them, so the union may be a multipolygon). URA's annex gives 31,695.7 m2 (subject to cadastral
    survey); the parcel union is reported next to it so the difference is visible."""
    lu = json.loads((RAW / "mp2025_land_use.geojson").read_text(encoding="utf-8"))
    poi = Point(POI)
    cand = []
    for ft in lu["features"]:
        p = ft["properties"]
        if p.get("LU_DESC") != "RESIDENTIAL" or str(p.get("GPR")) != CFG["site"]["mp2025_gpr"]:
            continue
        g = shape(ft["geometry"])
        if transform(TO_SVY.transform, g).distance(Point(POI_XY)) <= 150:
            cand.append((p["OBJECTID"], g))
    group = cand
    union = unary_union([g for _, g in group])
    union_svy = transform(TO_SVY.transform, union)
    feat = {"type": "Feature", "geometry": mapping(union),
            "properties": {"name": CFG["site"]["name"], "mp2025_objectids": sorted(o for o, _ in group),
                           "parcel_union_area_m2": round(union_svy.area, 1),
                           "ura_site_area_m2": CFG["site"]["site_area_m2"],
                           "centroid_svy21": [round(union_svy.centroid.x, 1), round(union_svy.centroid.y, 1)],
                           "svy21_polygons": [[[round(x, 1), round(y, 1)] for x, y in g.exterior.coords]
                                              for g in (union_svy.geoms if union_svy.geom_type == "MultiPolygon"
                                                        else [union_svy])]}}
    (OUT / "site.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [feat]}, indent=1),
                                      encoding="utf-8", newline="\n")
    pa = json.loads((RAW / "mp2019_planning_area.geojson").read_text(encoding="utf-8"))
    ctx = {}
    cents = []
    for ft in pa["features"]:
        g = shape(ft["geometry"])
        p = ft["properties"]
        if g.contains(poi):
            ctx = {"planning_area": p["PLN_AREA_N"], "region": p["REGION_N"]}
        c = transform(TO_SVY.transform, g).centroid
        cents.append({"planning_area": p["PLN_AREA_N"], "region": p["REGION_N"], "x": round(c.x, 1),
                      "y": round(c.y, 1)})
    ctx["poi_svy21"] = [round(POI_XY[0], 1), round(POI_XY[1], 1)]
    (OUT / "site_context.json").write_text(json.dumps(ctx, indent=1), encoding="utf-8", newline="\n")
    write_csv("workplace_pa_centroids.csv", sorted(cents, key=lambda r: r["planning_area"]),
              ["planning_area", "region", "x", "y"])
    return ctx


def build_osm():
    d = json.loads((RAW / "osm_study_area.json").read_text(encoding="utf-8"))
    keep = ["name", "highway", "lanes", "oneway", "maxspeed", "turn:lanes"]
    feats, sig = [], []
    for e in d["elements"]:
        if e["type"] == "way":
            coords = [(round(p["lon"], 6), round(p["lat"], 6)) for p in e["geometry"]]
            feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
                          "properties": {"osm_way_id": e["id"], **{k: e["tags"].get(k) for k in keep},
                                         "svy21": [list(svy(*c)) for c in coords]}})
        elif e["tags"].get("highway") == "traffic_signals":
            x, y = svy(e["lon"], e["lat"])
            sig.append({"osm_node_id": e["id"], "lat": e["lat"], "lon": e["lon"], "x": x, "y": y})
    (OUT / "osm_roads.geojson").write_text(json.dumps({
        "type": "FeatureCollection", "attribution": "(c) OpenStreetMap contributors, ODbL 1.0",
        "osm_base": d.get("osm3s", {}).get("timestamp_osm_base"), "features": feats}), encoding="utf-8", newline="\n")
    write_csv("osm_signals.csv", sig, ["osm_node_id", "lat", "lon", "x", "y"])


def build_transit():
    mx = json.loads((RAW / "lta_mrt_exit.geojson").read_text(encoding="utf-8"))
    rows = []
    for ft in mx["features"]:
        lon, lat = ft["geometry"]["coordinates"][:2]
        dd = dist_poi(lon, lat)
        if dd <= 1200:
            x, y = svy(lon, lat)
            rows.append({"station": ft["properties"]["STATION_NA"], "exit": ft["properties"]["EXIT_CODE"],
                         "x": x, "y": y, "crow_fly_m_from_poi": round(dd)})
    write_csv("mrt_exits.csv", sorted(rows, key=lambda r: r["crow_fly_m_from_poi"]),
              ["station", "exit", "x", "y", "crow_fly_m_from_poi"])

    stops = {s["BusStopCode"]: s for s in json.loads((DM / "BusStops_20260926.json").read_text(encoding="utf-8"))}
    near = {}
    for c, s in stops.items():
        dd = dist_poi(s["Longitude"], s["Latitude"])
        if dd <= 1200:
            x, y = svy(s["Longitude"], s["Latitude"])
            near[c] = {"code": c, "road": s["RoadName"], "description": s["Description"], "x": x, "y": y,
                       "crow_fly_m_from_poi": round(dd)}
    write_csv("bus_stops.csv", sorted(near.values(), key=lambda r: r["crow_fly_m_from_poi"]),
              ["code", "road", "description", "x", "y", "crow_fly_m_from_poi"])

    svcs = json.loads((DM / "BusServices_20260926.json").read_text(encoding="utf-8"))
    routes = json.loads((DM / "BusRoutes_20260926.json").read_text(encoding="utf-8"))
    serving = defaultdict(set)
    for r in routes:
        if r["BusStopCode"] in near:
            serving[(r["ServiceNo"], r["Direction"])].add(r["BusStopCode"])
    wanted = set()
    for j in JCFG["junctions"]:
        for lst in j.get("bus_services", {}).values():
            for item in lst:
                no, d = item.split("/")
                wanted.add((no, int(d)))
    rows = []
    for s in svcs:
        key = (s["ServiceNo"], s["Direction"])
        if key in wanted or key in serving:
            rows.append({"service": s["ServiceNo"], "direction": s["Direction"], "category": s["Category"],
                         "am_peak_freq_min": s["AM_Peak_Freq"], "pm_peak_freq_min": s["PM_Peak_Freq"],
                         "stops_within_1200m": ";".join(sorted(serving.get(key, [])))})
    write_csv("bus_services.csv", sorted(rows, key=lambda r: (r["service"], r["direction"])),
              ["service", "direction", "category", "am_peak_freq_min", "pm_peak_freq_min", "stops_within_1200m"])

    # Weekday passenger volume by hour, summed over stops within the PTAL bus radius (400 m walk ~ 310 m crow-fly
    # with the 1.3 detour factor) plus the Lorong Chuan stops next to J1/J2 (all residential catchment).
    prof_stops = set(CFG["temporal_profile"]["bus_stops"])
    vol = defaultdict(lambda: [0, 0])
    with open(DM / "transport_node_bus_202608.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["DAY_TYPE"] == "WEEKDAY" and r["PT_CODE"] in prof_stops:
                h = int(r["TIME_PER_HOUR"])
                vol[h][0] += int(r["TOTAL_TAP_IN_VOLUME"])
                vol[h][1] += int(r["TOTAL_TAP_OUT_VOLUME"])
    write_csv("bus_hourly_profile.csv", [{"hour": h, "tap_in": vol[h][0], "tap_out": vol[h][1]} for h in range(24)],
              ["hour", "tap_in", "tap_out"])


def _census_rows(name):
    with open(RAW / name, encoding="utf-8-sig") as f:
        return list(csv.reader(f))


def build_census(ctx):
    r = _census_rows("census2020_mode_by_dwelling.csv")
    col = r[0].index("Total_CondominiumsandOtherApartments")
    write_csv("census_condo_mode.csv", [{"mode": row[0].strip(), "employed_residents": row[col]} for row in r[1:]],
              ["mode", "employed_residents"])
    r = _census_rows("census2020_households_employed_by_dwelling.csv")
    row = next(x for x in r if x[0].startswith("Condominiums"))
    write_csv("census_condo_households.csv", [dict(zip(r[0], row))], r[0])
    r = _census_rows("census2020_mode_by_planning_area.csv")
    row = next(x for x in r if x[0].strip().upper() == ctx["planning_area"])
    write_csv("census_mode_planning_area.csv", [dict(zip(r[0], row))], r[0])
    r = _census_rows("census2020_workplace_mode_region.csv")
    region_key = ctx["region"].title().replace(" ", "").replace("-", "_")  # 'NORTH-EAST REGION' -> 'North_EastRegion'
    car_col = next(i for i, h in enumerate(r[0]) if h.startswith(region_key) and "CarorTaxi" in h)
    tot_col = next(i for i, h in enumerate(r[0]) if h == f"{region_key}_Total")
    rows = [{"workplace_planning_area": x[0].strip(), "car_or_taxi_commuters": x[car_col].replace("-", "0"),
             "all_commuters": x[tot_col].replace("-", "0")} for x in r[1:] if x[0].strip() != "Total"]
    write_csv("census_workplace_car.csv", rows, ["workplace_planning_area", "car_or_taxi_commuters", "all_commuters"])
    return r[0][car_col]


def build_speedbands():
    links = {}
    with open(DM / "speedband_links.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            links[r["LinkID"]] = r
    js = {j["id"]: svy(j["lon"], j["lat"]) for j in JCFG["junctions"]}
    roads = {"LORONG CHUAN", "ANG MO KIO AVENUE 1", "SERANGOON AVENUE 3"}
    near = {}
    for lid, r in links.items():
        if r["RoadName"].upper() not in roads:
            continue
        mx, my = svy((float(r["StartLon"]) + float(r["EndLon"])) / 2, (float(r["StartLat"]) + float(r["EndLat"])) / 2)
        for jid, (jx, jy) in js.items():
            dd = math.hypot(mx - jx, my - jy)
            if dd <= 250:
                b = math.degrees(math.atan2(float(r["EndLon"]) - float(r["StartLon"]),
                                            float(r["EndLat"]) - float(r["StartLat"]))) % 360
                near[lid] = {"junction": jid, "road": r["RoadName"], "bearing_deg": round(b), "dist_m": round(dd)}
    # Aggregate: weekday samples only, by junction, road, compass direction of travel and clock hour.
    import datetime as dt
    agg = defaultdict(lambda: [0, 0.0, 0.0, 0, set()])
    for f in sorted((DM / "speedbands").glob("sb_*.csv.gz")):
        day = dt.datetime.strptime(f.name[3:11], "%Y%m%d")
        if day.weekday() >= 5:
            continue
        hour = int(f.name[12:14])
        with gzip.open(f, "rt", encoding="utf-8") as g:
            for r in csv.DictReader(g):
                if r["LinkID"] in near:
                    n = near[r["LinkID"]]
                    comp = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int(((n["bearing_deg"] + 22.5) % 360) // 45)]
                    a = agg[(n["junction"], n["road"], comp, hour)]
                    a[0] += 1
                    a[1] += float(r["MinimumSpeed"])
                    a[2] += float(r["MaximumSpeed"])
                    a[3] += int(r["SpeedBand"]) <= 2
                    a[4].add(f.name[3:11])
    rows = [{"junction": k[0], "road": k[1], "direction": k[2], "hour": k[3], "n_samples": v[0],
             "n_days": len(v[4]), "mean_band_min_kmh": round(v[1] / v[0], 1),
             "mean_band_max_kmh": round(v[2] / v[0], 1), "share_band_1_or_2": round(v[3] / v[0], 3)}
            for k, v in sorted(agg.items())]
    write_csv("speedbands_summary.csv", rows, ["junction", "road", "direction", "hour", "n_samples", "n_days",
                                               "mean_band_min_kmh", "mean_band_max_kmh", "share_band_1_or_2"])
    return len(near)


def write_manifest():
    raw = {}
    if (RAW / "manifest.csv").exists():
        raw = {r["file"]: r for r in csv.DictReader(open(RAW / "manifest.csv", encoding="utf-8"))}
    rows = [{"file": p.name, "sha256": sha256(p), "bytes": p.stat().st_size} for p in sorted(OUT.glob("*"))
            if p.name != "manifest.csv"]
    rows += [{"file": f"raw:{k}", "sha256": v["sha256"], "bytes": v["bytes"]} for k, v in sorted(raw.items())]
    write_csv("manifest.csv", rows, ["file", "sha256", "bytes"])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = build_site()
    print("site context", ctx)
    build_osm()
    build_transit()
    print("census car column:", build_census(ctx))
    print("speed-band links near junctions:", build_speedbands())
    write_manifest()


if __name__ == "__main__":
    main()
