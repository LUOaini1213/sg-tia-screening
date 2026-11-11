"""Download the public inputs into data/raw/ and record source, retrieval time and SHA-256 in data/raw/manifest.csv.

Everything here is keyless:
  * data.gov.sg (URA Master Plan layers, LTA MRT exits, SingStat Census 2020 tables) via the v1 poll-download API;
  * URA's press release annex for the Chuan Grove GLS site (PDF, parsed by hand into config/study.json);
  * OpenStreetMap via the Overpass API (road geometry, lane tags, signal locations);
  * LTA DataMall files are NOT downloaded here: no DataMall AccountKey is configured on this machine.
    Pass --datamall-cache DIR to copy files that were already downloaded from DataMall (bus stops,
    services, routes, passenger volume by stop, speed bands) into data/raw/datamall/.

data/raw/ is git-ignored. scripts/prepare_inputs.py turns it into the small files in data/inputs/,
which are committed and are all the analysis and the tests need.

    python scripts/fetch_data.py [--force] [--datamall-cache PATH]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import shutil
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = RAW / "manifest.csv"
HDR = {"User-Agent": "sg-tia-screening/0.1 (personal study; github.com/LUOaini1213)"}

DATAGOV = {
    "mp2025_land_use.geojson": ("d_a8c3546b26712e35021f3a681d0353ae", "URA: Master Plan 2025 Land Use Layer"),
    "mp2019_planning_area.geojson": ("d_4765db0e87b9c86336792efe8a1f7a66",
                                     "URA: Master Plan 2019 Planning Area Boundary (No Sea)"),
    "lta_mrt_exit.geojson": ("d_b39d3a0871985372d7e1637193335da5", "LTA: LTA MRT Station Exit (GEOJSON)"),
    "census2020_mode_by_dwelling.csv": (
        "d_148e3c9b9e5bb2a18b09ea9e15e02f05",
        "SingStat: Employed Residents Aged 15 Years and Over by Usual Mode of Transport to Work, Type of Dwelling "
        "and Sex (Census of Population 2020)"),
    "census2020_households_employed_by_dwelling.csv": (
        "d_31b08a74dc59554fa4b1c2128a55488f",
        "SingStat: Resident Households by Type of Dwelling and Number of Employed Persons in Household "
        "(Census of Population 2020)"),
    "census2020_workplace_mode_region.csv": (
        "d_5b38192e9c6f8d2c5f38c70939c76e71",
        "SingStat: Employed Residents Aged 15 Years and Over by Planning Area of Workplace, Usual Mode of Transport "
        "to Work and Planning Region of Residence (Census of Population 2020)"),
    "census2020_mode_by_planning_area.csv": (
        "d_1f8f5ec7201964e365c77551cab99503",
        "SingStat: Employed Residents Aged 15 Years and Over by Planning Area of Residence and Usual Mode of "
        "Transport to Work (Census of Population 2020)"),
}
URA_ANNEX = ("ura_pr26-75a.pdf",
             "https://isomer-user-content.by.gov.sg/467/38c12dec-1af0-4d3b-adc5-2ec5b0d305f4/pr26-75a.pdf",
             "URA: Annex A to press release pr26-75 (27 Oct 2026), details of land parcels (Chuan Grove)")
# Study-area bounding box (south, west, north, east): about 1.2 km x 1.8 km around the site.
OSM_BBOX = (1.3440, 103.8500, 1.3600, 103.8700)
OSM_QUERY = (
    "[out:json][timeout:120];("
    'way["highway"~"motorway|trunk|primary|secondary|tertiary|residential|service|unclassified|_link"]({s},{w},{n},{e});'
    'node["highway"~"traffic_signals|crossing|give_way|stop"]({s},{w},{n},{e}););out geom tags;'
)
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
DATAMALL_FILES = ["BusStops_20260926.json", "BusServices_20260926.json", "BusRoutes_20260926.json",
                  "transport_node_bus_202608.csv", "speedband_links.csv"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _get(url, method="get", **kw):
    for attempt in range(5):
        try:
            r = requests.request(method, url, headers=HDR, timeout=300, **kw)
            if r.status_code in (429, 502, 503, 504):
                time.sleep(10 * (attempt + 1))
                continue
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"giving up on {url}")


def datagov(ds: str) -> bytes:
    meta = _get(f"https://api-open.data.gov.sg/v1/public/api/datasets/{ds}/poll-download").json()
    return _get(meta["data"]["url"]).content


def overpass() -> bytes:
    s, w, n, e = OSM_BBOX
    q = OSM_QUERY.format(s=s, w=w, n=n, e=e)
    last = None
    for ep in OVERPASS:
        try:
            r = _get(ep, method="post", data={"data": q})
            if r.content.lstrip().startswith(b"{"):
                return r.content
        except requests.RequestException as exc:  # try the next mirror
            last = exc
    raise RuntimeError(f"Overpass failed: {last}")


def main(force: bool = False, datamall_cache: str | None = None) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    log = {}
    if MANIFEST.exists():
        log = {r["file"]: r for r in csv.DictReader(open(MANIFEST, encoding="utf-8"))}
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M SGT")

    def record(name, source, title, retrieved=None):
        p = RAW / name
        log[name] = {"file": name, "title": title, "source": source, "retrieved": retrieved or now,
                     "bytes": p.stat().st_size, "sha256": sha256(p)}

    for name, (ds, title) in DATAGOV.items():
        if force or not (RAW / name).exists():
            (RAW / name).write_bytes(datagov(ds))
            record(name, f"https://data.gov.sg/datasets/{ds}/view", title)
            print("ok", name)
            time.sleep(2)
    name, url, title = URA_ANNEX
    if force or not (RAW / name).exists():
        (RAW / name).write_bytes(_get(url).content)
        record(name, url, title)
    name = "osm_study_area.json"
    if force or not (RAW / name).exists():
        (RAW / name).write_bytes(overpass())
        record(name, OVERPASS[0], "OpenStreetMap contributors via Overpass API (ODbL 1.0), study-area roads and "
                                  f"signal nodes, bbox {OSM_BBOX}")
    if datamall_cache:
        src = Path(datamall_cache)
        (RAW / "datamall").mkdir(exist_ok=True)
        for fn in DATAMALL_FILES:
            dst = RAW / "datamall" / fn
            if force or not dst.exists():
                shutil.copy2(src / fn, dst)
                record(f"datamall/{fn}", "LTA DataMall API (copied from a local cache downloaded earlier with the "
                       "owner's own AccountKey)", f"LTA DataMall: {fn}",
                       retrieved=dt.datetime.fromtimestamp((src / fn).stat().st_mtime).strftime("%Y-%m-%d"))
        sb_dst = RAW / "datamall" / "speedbands"
        sb_dst.mkdir(exist_ok=True)
        for f in sorted((src / "speedbands").glob("sb_*.csv.gz")):
            if force or not (sb_dst / f.name).exists():
                shutil.copy2(f, sb_dst / f.name)
        print("datamall cache copied")

    with open(MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["file", "title", "source", "retrieved", "bytes", "sha256"])
        w.writeheader()
        for k in sorted(log):
            w.writerow(log[k])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--datamall-cache", default=None)
    a = ap.parse_args()
    main(a.force, a.datamall_cache)
