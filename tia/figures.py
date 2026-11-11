"""Figures for the report (matplotlib, static PNG)."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

from .pipeline import tcp_route  # noqa: E402
from .tcp import point_at  # noqa: E402

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK2 = "#52514e"
GRID = "#e4e3de"
ROAD = "#b9b8b2"
BLUE, ORANGE, AQUA, YELLOW = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
NEUTRAL = "#9a9992"
SCENARIO_STYLE = [("existing", "Existing", BLUE), ("future_base", "Future base", ORANGE),
                  ("future_dev_fixed", "With development, base timings", AQUA),
                  ("future_dev_opt", "With development, re-optimised", YELLOW)]
SYNTHETIC_NOTE = "Background traffic is SYNTHETIC (no counts were surveyed). Screening study, not an LTA submission."

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "font.family": "DejaVu Sans", "font.size": 9, "text.color": INK, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.edgecolor": GRID, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": False, "legend.frameon": False,
})


def _save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight", metadata={"Software": None})
    plt.close(fig)


def _roads(ax, roads, xlim, ylim, lw_scale=1.0):
    width = {"motorway": 2.6, "trunk": 2.2, "primary": 2.0, "secondary": 1.6, "tertiary": 1.2, "residential": 0.8}
    for f in roads:
        p = f["properties"]
        hw = (p["highway"] or "").replace("_link", "")
        if hw not in width:
            continue
        xs, ys = zip(*p["svy21"])
        if max(xs) < xlim[0] or min(xs) > xlim[1] or max(ys) < ylim[0] or min(ys) > ylim[1]:
            continue
        ax.plot(xs, ys, color=ROAD, lw=width[hw] * lw_scale, solid_capstyle="round", zorder=1)


def _map_axes(ax, xlim, ylim):
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    x0, y0 = xlim[0] + 30, ylim[0] + 30
    ax.plot([x0, x0 + 200], [y0, y0], color=INK, lw=2)
    ax.text(x0 + 100, y0 + 12, "200 m", ha="center", va="bottom", fontsize=8, color=INK)
    ax.annotate("N", xy=(xlim[1] - 40, ylim[1] - 30), xytext=(xlim[1] - 40, ylim[1] - 110), ha="center",
                arrowprops=dict(arrowstyle="-|>", color=INK), fontsize=9, color=INK)


def _site(ax, site, label=True):
    for poly in site["svy21_polygons"]:
        ax.add_patch(Polygon(poly, closed=True, facecolor=ORANGE, alpha=0.35, edgecolor=ORANGE, lw=1.2, zorder=2))
    if label:
        cx, cy = site["centroid_svy21"]
        ax.text(cx, cy, "Site", ha="center", va="center", fontsize=9, fontweight="bold", color=INK, zorder=6)


def _svy_of_junctions(R):
    """Junction positions in SVY21: the mean of the two OSM signal nodes nearest to the configured lat/lon."""
    d = R["inputs"]
    sig = [(float(r["x"]), float(r["y"]), float(r["lat"]), float(r["lon"])) for r in d["signals"]]
    out = {}
    for j in d["junctions"]["junctions"]:
        near = sorted(sig, key=lambda s: (s[2] - j["lat"]) ** 2 + (s[3] - j["lon"]) ** 2)[:2]
        out[j["id"]] = (sum(s[0] for s in near) / len(near), sum(s[1] for s in near) / len(near))
    return out


def site_context(R: dict, path: Path) -> None:
    d = R["inputs"]
    site = d["site"]
    xlim, ylim = (30350, 31750), (36650, 37800)
    fig, ax = plt.subplots(figsize=(9.2, 7.6))
    _roads(ax, d["roads"], xlim, ylim)
    _site(ax, site)
    jxy = _svy_of_junctions(R)
    for j in d["junctions"]["junctions"]:
        x, y = jxy[j["id"]]
        ax.plot(x, y, "o", ms=13, mfc=SURFACE, mec=INK, mew=1.6, zorder=5)
        ax.text(x, y, j["id"], ha="center", va="center", fontsize=7.5, fontweight="bold", zorder=6)
        ax.annotate(j["name"], (x, y), xytext=(14, -4), textcoords="offset points", fontsize=8, color=INK,
                    zorder=6)
    bx = [float(s["x"]) for s in d["bus_stops"]]
    by = [float(s["y"]) for s in d["bus_stops"]]
    ax.scatter(bx, by, s=14, color=AQUA, zorder=4, label="Bus stop (LTA DataMall)", edgecolors=SURFACE,
               linewidths=0.6)
    seen = set()
    for e in d["mrt_exits"]:
        x, y = float(e["x"]), float(e["y"])
        ax.plot(x, y, "s", ms=7, color=BLUE, mec=SURFACE, mew=0.8, zorder=4,
                label="MRT exit (LTA)" if not seen else None)
        if e["station"] not in seen and xlim[0] < x < xlim[1]:
            ax.annotate(e["station"].title().replace("Mrt", "MRT"), (x, y), xytext=(8, 8),
                        textcoords="offset points", fontsize=8, color=INK)
        seen.add(e["station"])
    labels = [("Chuan Grove", 30990, 37075, -33), ("Lorong Chuan", 31075, 36820, 42),
              ("Ang Mo Kio Avenue 1", 31010, 37462, -9), ("Serangoon Avenue 3", 31500, 37020, -8),
              ("Central Expressway", 30610, 36900, -72), ("Lorong Chuan", 31560, 37440, 16)]
    for text, x, y, rot in labels:
        ax.text(x, y, text, rotation=rot, fontsize=7.5, color=INK2, ha="center", va="center", zorder=3)
    ax.plot([], [], color=ORANGE, alpha=0.5, lw=8, label="Site: MP2025 parcels (URA)")
    ax.plot([], [], color=ROAD, lw=2, label="Roads (OpenStreetMap)")
    _map_axes(ax, xlim, ylim)
    ax.legend(loc="lower right", fontsize=8)
    ax.set_title("Site, study junctions and public transport", loc="left", fontsize=11, color=INK)
    fig.text(0.125, 0.06, "Map data © OpenStreetMap contributors (ODbL). Contains information from URA and LTA "
             "accessed under the Singapore Open Data Licence.", fontsize=7, color=INK2)
    _save(fig, path)


def trip_generation(R: dict, path: Path) -> None:
    tg = R["trip_generation"]
    cases = [("Adopted: first principles\n(Census 2020 + DataMall)", tg["adopted"]["pcu"])]
    cases += [(k.replace("TPDM ", "HK TPDM "), v) for k, v in tg["benchmarks"].items()]
    panels = [("AM", "out", "AM peak, leaving"), ("AM", "in", "AM peak, arriving"),
              ("PM", "out", "PM peak, leaving"), ("PM", "in", "PM peak, arriving")]
    vmax = max(v[pk][dr] for _, v in cases for pk, dr, _ in panels)
    fig, axs = plt.subplots(1, 4, figsize=(11, 3.2), sharey=True)
    for ax, (pk, dr, title) in zip(axs, panels):
        vals = [v[pk][dr] for _, v in cases]
        ys = list(range(len(cases)))[::-1]
        ax.barh(ys, vals, height=0.55, color=[BLUE] + [NEUTRAL] * (len(cases) - 1))
        for y, v in zip(ys, vals):
            ax.text(v + vmax * 0.02, y, f"{v:.0f}", va="center", fontsize=8, color=INK)
        ax.set_title(title, loc="left", fontsize=9, color=INK)
        ax.set_xlim(0, vmax * 1.2)
        ax.set_yticks(ys)
        ax.set_yticklabels([c for c, _ in cases], fontsize=8)
        ax.tick_params(length=0)
        ax.xaxis.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.set_xlabel("pcu/h")
    fig.suptitle(f"Vehicle trips of the {tg['units']}-unit site: adopted estimate against published rates",
                 x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    _save(fig, path)


def assignment(R: dict, path: Path) -> None:
    d = R["inputs"]
    site = d["site"]
    shares = R["distribution"]["shares"]
    pcu = R["trip_generation"]["adopted"]["pcu"]
    gws = d["study"]["distribution"]["gateways"]
    xlim, ylim = (30450, 31750), (36650, 37700)
    fig, ax = plt.subplots(figsize=(9.2, 7.2))
    _roads(ax, d["roads"], xlim, ylim)
    _site(ax, site)
    jxy = _svy_of_junctions(R)
    for jid, (x, y) in jxy.items():
        ax.plot(x, y, "o", ms=13, mfc=SURFACE, mec=INK, mew=1.6, zorder=5)
        ax.text(x, y, jid, ha="center", va="center", fontsize=7.5, fontweight="bold", zorder=6)
    anchors = {"S": (jxy["J1"], (-150, -210), "left"), "SE": (jxy["J2"], (330, -60), "left"),
               "W": (jxy["J3"], (-330, 60), "right"), "E": (jxy["J3"], (300, 110), "left")}
    for g, ((x, y), (dx, dy), ha) in anchors.items():
        ax.annotate("", xy=(x + dx, y + dy), xytext=(x, y),
                    arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1 + 6 * shares[g], shrinkA=9), zorder=4)
        txt = (f"{gws[g]['label']}\n{shares[g] * 100:.0f}%  |  AM {pcu['AM']['out'] * shares[g]:.0f} out, "
               f"{pcu['AM']['in'] * shares[g]:.0f} in  |  PM {pcu['PM']['out'] * shares[g]:.0f} out, "
               f"{pcu['PM']['in'] * shares[g]:.0f} in")
        ax.text(x + dx, y + dy + (18 if dy >= 0 else -18), txt, ha="center", va="bottom" if dy >= 0 else "top",
                fontsize=8, color=INK, zorder=6,
                bbox=dict(boxstyle="round,pad=0.3", fc=SURFACE, ec=GRID, lw=0.8))
    cx, cy = site["centroid_svy21"]
    ax.annotate("", xy=jxy["J1"], xytext=(cx + 40, cy - 130),
                arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=5, shrinkB=9, connectionstyle="arc3,rad=0.12"),
                zorder=4)
    ax.text(30985, 37150, "all site traffic\nvia Chuan Grove", fontsize=8, color=INK, ha="left")
    _map_axes(ax, xlim, ylim)
    ax.set_title("Assignment of development traffic to gateways (pcu/h, adopted trip generation)", loc="left",
                 fontsize=11, color=INK)
    fig.text(0.125, 0.07, "Shares: Census 2020 car/taxi commuters of the North-East Region by workplace planning "
             "area, grouped by bearing sector. Map data © OpenStreetMap contributors.", fontsize=7, color=INK2)
    _save(fig, path)


def junction_saturation(R: dict, path: Path) -> None:
    fig, axs = plt.subplots(1, 2, figsize=(11, 3.9), sharey=True)
    jids = [j["id"] for j in R["inputs"]["junctions"]["junctions"]]
    short = {"J1": "Chuan Grove", "J2": "Serangoon Ave 3", "J3": "Ang Mo Kio Ave 1"}
    w = 0.19
    for ax, peak in zip(axs, ("AM", "PM")):
        for i, (key, label, color) in enumerate(SCENARIO_STYLE):
            xs = [k + (i - 1.5) * (w + 0.02) for k in range(len(jids))]
            vals = [R["junctions"][peak][j][key]["max_x"] for j in jids]
            ax.bar(xs, vals, width=w, color=color, label=label)
            for x, v in zip(xs, vals):
                ax.text(x, v + 0.015, f"{v:.2f}", ha="center", va="bottom", fontsize=7, color=INK)
        ax.axhline(0.9, color=INK2, lw=0.9, ls=(0, (4, 3)))
        ax.axhline(1.0, color=INK, lw=0.9)
        ax.text(-0.52, 0.905, "0.90 practical", fontsize=7, color=INK2, ha="left", va="bottom")
        ax.text(-0.52, 1.005, "1.00 capacity", fontsize=7, color=INK, ha="left", va="bottom")
        ax.set_xticks(range(len(jids)))
        ax.set_xticklabels([f"{j}\n{short.get(j, j)}" for j in jids], fontsize=8)
        ax.set_xlim(-0.55, len(jids) - 0.45)
        ax.set_ylim(0, 1.2)
        ax.set_title(f"{peak} peak", loc="left", fontsize=10, color=INK)
        ax.yaxis.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
    axs[0].set_ylabel("Highest degree of saturation of any lane group")
    fig.suptitle("Degree of saturation by junction and scenario", x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    handles, labels = axs[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=7.5, bbox_to_anchor=(0.5, 0.03))
    fig.text(0.01, -0.02, SYNTHETIC_NOTE, fontsize=7.5, color=INK2)
    _save(fig, path)


def scale_sensitivity(R: dict, path: Path) -> None:
    ss = R["scale_sensitivity"]
    jids = [j["id"] for j in R["inputs"]["junctions"]["junctions"]]
    colors = dict(zip(jids, (BLUE, ORANGE, AQUA)))
    fig, axs = plt.subplots(1, 2, figsize=(11, 3.9), sharey=True)
    for ax, peak in zip(axs, ("AM", "PM")):
        for jid in jids:
            for name, ls in (("future_base", (0, (4, 3))), ("future_dev", "-")):
                rows = [r for r in ss["sweep"] if r["peak"] == peak and r["junction"] == jid
                        and r["scenario"] == name]
                ax.plot([r["scale"] for r in rows], [r["max_x"] for r in rows], color=colors[jid], lw=2, ls=ls)
            last = [r for r in ss["sweep"] if r["peak"] == peak and r["junction"] == jid
                    and r["scenario"] == "future_dev" and r["scale"] <= 1.5][-1]
            ax.text(1.51, min(last["max_x"], 1.38), jid, color=INK, fontsize=8, va="center")
        ax.axhline(ss["practical_x"], color=INK2, lw=0.9, ls=(0, (1, 2)))
        ax.axhline(1.0, color=INK, lw=0.9)
        ax.axvline(1.0, color=GRID, lw=1.2)
        ax.set_xlim(0.5, 1.58)
        ax.set_ylim(0.2, 1.4)
        ax.set_title(f"{peak} peak", loc="left", fontsize=10, color=INK)
        ax.set_xlabel("Multiplier applied to the synthetic background traffic")
        ax.yaxis.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
    axs[0].set_ylabel(f"Highest degree of saturation at a {ss['cycle']:.0f} s cycle")
    for jid in jids:
        axs[0].plot([], [], color=colors[jid], lw=2, label=jid)
    axs[0].plot([], [], color=INK2, lw=2, ls=(0, (4, 3)), label="future base")
    axs[0].plot([], [], color=INK2, lw=2, label="with development")
    axs[0].legend(loc="upper left", fontsize=8, ncol=2)
    fig.suptitle("How the answer depends on the unknown background level", x=0.01, ha="left", fontsize=11,
                 color=INK)
    fig.text(0.01, -0.03, SYNTHETIC_NOTE, fontsize=7.5, color=INK2)
    fig.tight_layout()
    _save(fig, path)


def _diamond(ax, x, y, size, text, lamp=None):
    ax.add_patch(Polygon([(x, y + size), (x + size * 2.2, y), (x, y - size), (x - size * 2.2, y)], closed=True,
                         facecolor=ORANGE, edgecolor=INK, lw=0.8, zorder=5))
    ax.text(x, y, text, ha="center", va="center", fontsize=6.5, color=INK, zorder=6)
    if lamp:
        ax.plot(x, y + size * 1.25, "o", ms=5, color=YELLOW, mec=INK, mew=0.6, zorder=6)


def tcp_layout(R: dict, path: Path) -> None:
    t = R["tcp"]
    lay, st = t["layout"], t["layout"]["stations"]
    cfg = R["inputs"]["study"]["tcp"]
    w = cfg["lane_width_m"]
    k = 6.0                                       # lateral exaggeration
    x0, x1 = st["S1"] - 25, t["stop_line_chainage_m"] + 12
    fig, ax = plt.subplots(figsize=(13, 5.2))
    ax.add_patch(Rectangle((x0, 0), x1 - x0, 2 * w * k, facecolor="#d9d8d3", edgecolor="none", zorder=1))
    ax.plot([x0, x1], [2 * w * k] * 2, color=INK, lw=1.4, zorder=2)      # left kerb (top of the drawing)
    ax.plot([x0, x1], [0, 0], color=INK, lw=1.4, zorder=2)               # right edge / median
    ax.plot([x0, x1], [w * k] * 2, color=SURFACE, lw=1.2, ls=(0, (8, 8)), zorder=2)
    ax.text(x0 + 4, 2 * w * k + 2.5, "kerb, footpath side", fontsize=7, color=INK2, va="bottom")
    ax.text(x1 - 30, -2.5, "median side", fontsize=7, color=INK2, va="top", ha="right")
    for xa in (x0 + 45, st["S3"] + 55, st["END"] + 40):
        for lane in (0.5, 1.5):
            if xa > st["LSM1"] - 10 and xa < st["end_taper_end"] and lane == 1.5:
                continue
            ax.annotate("", xy=(xa + 22, lane * w * k), xytext=(xa, lane * w * k),
                        arrowprops=dict(arrowstyle="-|>", color=SURFACE, lw=1.6), zorder=3)
    ax.annotate("", xy=(st["work_start"] + 28, 0.5 * w * k), xytext=(st["work_start"] + 2, 0.5 * w * k),
                arrowprops=dict(arrowstyle="-|>", color=SURFACE, lw=1.6), zorder=3)
    lat = lay["lateral_buffer_m"]["desirable"]
    edge = w * k                                  # delineators stand on the lane line
    inner = (w + lat) * k                         # the work area keeps the lateral safety buffer clear
    ax.add_patch(Rectangle((st["work_start"], inner), st["work_end"] - st["work_start"], 2 * w * k - inner,
                           facecolor=SURFACE, edgecolor=INK, hatch="////", lw=0.8, zorder=3))
    ax.annotate(f"lateral buffer {lat} m", xy=(st["work_end"] - 4, (edge + inner) / 2),
                xytext=(st["work_end"] + 30, 0.45 * w * k), fontsize=6.5, color=INK, zorder=6,
                arrowprops=dict(arrowstyle="-", color=INK, lw=0.6))
    ax.text((st["work_start"] + st["work_end"]) / 2, (inner + 2 * w * k) / 2, "WORK\nAREA", ha="center",
            va="center", fontsize=7, fontweight="bold", color=INK, zorder=6,
            bbox=dict(boxstyle="round,pad=0.15", fc=SURFACE, ec="none"))
    sp = lay["device_spacing_m"]
    cones = []
    n = lay["devices"]["taper_cones"]
    for i in range(n):
        f = i * sp / lay["taper_m"]
        cones.append((st["LSM1"] + i * sp, 2 * w * k - f * (2 * w * k - edge)))
    x = st["LSM2"]
    while x <= st["work_end"] + 1e-6:
        cones.append((x, edge))
        x += sp
    n = lay["devices"]["end_taper_cones"]
    for i in range(n):
        f = i * sp / lay["end_taper_m"]
        cones.append((st["work_end"] + i * sp, edge + f * (2 * w * k - edge)))
    ax.plot([c[0] for c in cones], [c[1] for c in cones], "^", ms=5, color=ORANGE, mec=INK, mew=0.5, zorder=5)
    ysign = 2 * w * k + 17
    for sid, text, lamp in (("S1", "CAUTION", True), ("S2", "WORKS\nAHEAD", False), ("S3", "LEFT LANE\nCLOSED", False)):
        _diamond(ax, st[sid], ysign, 6.5, text, lamp)
        ax.plot([st[sid]] * 2, [2 * w * k, ysign - 6.5], color=INK, lw=0.8, zorder=4)
        ax.text(st[sid], ysign + 11, sid, ha="center", fontsize=8, fontweight="bold")
    for sid, rotating in (("LSM1", True), ("LSM2", False)):
        ax.add_patch(Rectangle((st[sid] - 7, ysign - 5), 14, 10, facecolor=INK, edgecolor=INK, zorder=5))
        ax.text(st[sid], ysign, "»", color=YELLOW, ha="center", va="center", fontsize=11, zorder=6)
        ax.plot([st[sid]] * 2, [2 * w * k, ysign - 5], color=INK, lw=0.8, zorder=4)
        ax.plot(st[sid], ysign + 7.5, "o", ms=5, color=YELLOW if rotating else SURFACE, mec=INK, mew=0.6, zorder=6)
        ax.text(st[sid], ysign + 11, sid, ha="center", fontsize=8, fontweight="bold")
    ax.plot([], [], "o", ms=5, color=YELLOW, mec=INK, mew=0.6, label="amber rotating lamp")
    ax.plot([], [], "o", ms=5, color=SURFACE, mec=INK, mew=0.6, label="flashing lamp")
    ax.plot([], [], "^", ms=5, color=ORANGE, mec=INK, mew=0.5, label=f"cone / delineator at {sp:.0f} m centres")
    ax.legend(loc="upper right", fontsize=7, ncol=3)
    for sid, text in (("INFO", "Project\ninformation"), ("END", "END OF\nWORK ZONE")):
        xs = st[sid] + (22 if sid == "INFO" else 0)
        ax.add_patch(Rectangle((xs - 13, ysign - 6), 26, 12, facecolor=ORANGE, edgecolor=INK, lw=0.8, zorder=5))
        ax.text(xs, ysign, text, ha="center", va="center", fontsize=6, zorder=6)
        ax.plot([xs] * 2, [2 * w * k, ysign - 6], color=INK, lw=0.8, zorder=4)
        ax.text(xs, ysign + 11, sid, ha="center", fontsize=8, fontweight="bold")
    ydim = -13
    dims = [("S1", "S2", "a"), ("S2", "S3", "b"), ("S3", "LSM1", "c"), ("LSM1", "LSM2", "d  merging taper"),
            ("LSM2", "work_start", "LB"), ("work_start", "work_end", "work"), ("work_end", "end_taper_end", "e"),
            ("end_taper_end", "END", "f")]
    for a, b, lab in dims:
        ax.annotate("", xy=(st[b], ydim), xytext=(st[a], ydim), arrowprops=dict(arrowstyle="<->", color=INK, lw=0.8))
        for s in (a, b):
            ax.plot([st[s]] * 2, [ydim - 3, 0], color=INK2, lw=0.5, ls=":")
        ax.text((st[a] + st[b]) / 2, ydim - 4, f"{lab}\n{st[b] - st[a]:.0f} m", ha="center", va="top", fontsize=7)
    zy = ydim - 26
    zones = [("S1", "LSM1", "ADVANCE WARNING ZONE"), ("LSM1", "LSM2", "TRANSITION"),
             ("LSM2", "work_end", "ACTIVITY ZONE (buffer + work area)"), ("work_end", "END", "TERMINATION")]
    for i, (a, b, lab) in enumerate(zones):
        ax.plot([st[a] + 1, st[b] - 1], [zy, zy], color=BLUE, lw=3, solid_capstyle="butt")
        ax.text((st[a] + st[b]) / 2, zy - 3 - (7 if i % 2 else 0), lab, ha="center", va="top", fontsize=6.5,
                color=INK)
    sl = t["stop_line_chainage_m"]
    ax.plot([sl, sl], [0, 2 * w * k], color=SURFACE, lw=3, zorder=3)
    ax.text(sl, 2 * w * k + 3, "J1 stop line\n(Lorong Chuan)", ha="center", va="bottom", fontsize=7)
    cs = t["carriageway_start_chainage_m"]
    ax.plot([cs, cs], [0, 2 * w * k], color=INK2, lw=0.8, ls="--", zorder=3)
    ax.text(cs + 3, -2.5, "end of the turning loop, start of the 2-lane carriageway", ha="left", va="top",
            fontsize=6.5, color=INK2)
    ax.set_xlim(x0, x1)
    ax.set_ylim(zy - 18, ysign + 32)
    ax.set_yticks([])
    for s in ("left", "top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_xlabel("Chainage along the route (m). Lateral dimensions exaggerated; not a scaled drawing.")
    ax.set_title(f"Temporary traffic control layout: kerbside lane closure on Chuan Grove, design speed "
                 f"{lay['speed_kmh']} km/h", loc="left", fontsize=11, color=INK)
    fig.text(0.125, -0.02, "Distances from LTA Code of Practice for Traffic Control at Work Zone (July 2019): "
             "Tables 3-1, 3-3, 3-6, 3-7 and Appendix II Table 18. Indicative layout for a study, not an approved "
             "plan.", fontsize=7, color=INK2)
    _save(fig, path)


def tcp_plan(R: dict, path: Path) -> None:
    d, t = R["inputs"], R["tcp"]
    xlim, ylim = (30700, 31260), (36860, 37300)
    fig, ax = plt.subplots(figsize=(9.2, 7.2))
    _roads(ax, d["roads"], xlim, ylim, lw_scale=1.6)
    _site(ax, d["site"], label=False)
    route = tcp_route(d)
    ax.plot([p[0] for p in route], [p[1] for p in route], color=BLUE, lw=2.2, zorder=3,
            label="Route with the closure (direction of travel towards J1)")
    pts, st = t["station_points"], t["layout"]["stations"]
    n = int((st["end_taper_end"] - st["LSM1"]) / 5)
    seg = [point_at(route, st["LSM1"] + i * 5)[:2] for i in range(n + 1)]
    ax.plot([p[0] for p in seg], [p[1] for p in seg], color=ORANGE, lw=6, zorder=4, solid_capstyle="butt",
            label="Taper, buffer, work area and end taper")
    offs = {"S1": (-52, 10), "S2": (-12, 16), "S3": (8, 12), "LSM1": (8, 12), "INFO": (10, 14), "END": (10, 12)}
    for sid, (dx, dy) in offs.items():
        p = pts[sid]
        ax.plot(p["x"], p["y"], "D", ms=7, color=YELLOW, mec=INK, mew=0.8, zorder=5)
        name = {"INFO": "work area", "LSM1": "taper start"}.get(sid, sid)
        ax.annotate(f"{name}  ch {st[sid]:.0f}", (p["x"], p["y"]), xytext=(dx, dy), textcoords="offset points",
                    fontsize=8, color=INK, zorder=6, bbox=dict(boxstyle="round,pad=0.2", fc=SURFACE, ec=GRID, lw=0.6))
    jxy = _svy_of_junctions(R)
    x, y = jxy["J1"]
    ax.plot(x, y, "o", ms=13, mfc=SURFACE, mec=INK, mew=1.6, zorder=5)
    ax.text(x, y, "J1", ha="center", va="center", fontsize=7.5, fontweight="bold", zorder=6)
    ax.text(30985, 37090, "Chuan Grove", rotation=-33, fontsize=8, color=INK2, ha="center")
    ax.text(31165, 37015, "Lorong Chuan", rotation=42, fontsize=8, color=INK2, ha="center")
    ax.text(30800, 37262, "Site", fontsize=9, fontweight="bold", ha="center")
    ax.plot([], [], "D", ms=7, color=YELLOW, mec=INK, mew=0.8, label="Sign position (chainage in m)")
    _map_axes(ax, xlim, ylim)
    ax.legend(loc="lower left", fontsize=8, bbox_to_anchor=(0.0, 0.08))
    ax.set_title("Where the layout sits on Chuan Grove", loc="left", fontsize=11, color=INK)
    fig.text(0.125, 0.07, "Road geometry © OpenStreetMap contributors (ODbL); positions are indicative and need a "
             "site survey.", fontsize=7, color=INK2)
    _save(fig, path)


def all_figures(R: dict, outdir: Path) -> list[str]:
    jobs = [("site_context.png", site_context), ("trip_generation.png", trip_generation),
            ("assignment.png", assignment), ("junction_saturation.png", junction_saturation),
            ("scale_sensitivity.png", scale_sensitivity), ("tcp_layout.png", tcp_layout),
            ("tcp_plan.png", tcp_plan)]
    for name, fn in jobs:
        fn(R, outdir / name)
    return [n for n, _ in jobs]
