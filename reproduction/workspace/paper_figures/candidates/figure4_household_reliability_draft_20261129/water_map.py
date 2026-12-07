"""Render compact water-source locators using the preceding map layers."""

import csv
import json
from pathlib import Path

from matplotlib.lines import Line2D
from matplotlib.path import Path as MplPath
from matplotlib.patches import FancyArrowPatch, PathPatch
from pyproj import Transformer
from shapely.geometry import box, shape
from shapely.geometry.polygon import orient
from shapely.ops import transform


HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[1]
GIS = PAPER / "source_data/figure3/panel_a_20261103/inputs"
LOCATIONS = HERE / "water_map_locations.csv"
LINKS = HERE / "water_map_links.csv"
MAPS = {
    "SJB": ("Greater Johor Bahru", (103.68, 1.71), 114_000, 32648, "REG_SJB",
            ("JOHOR_RIVER", "LINGGIU_RESERVOIR")),
    "BMR_EEC": ("Bangkok–EEC", (100.89, 13.49), 154_000, 32647, "TH_BANGKOK",
                ("CHAO_PHRAYA_RIVER", "BANG_PAKONG_RIVER", "BANG_PHRA_RESERVOIR", "NONG_KHO_RESERVOIR")),
    "TOKYO_4": ("Greater Tokyo", (139.91, 35.775), 88_000, 32654, "JP_TOKYO", ("TONE", "EDO", "INBA_WEST")),
}
MAP_COORDINATES = {
    "SJB": [("Johor River", 0.88, 0.64), ("Linggiu", 0.63, 0.90), ("Singapore", 0.87, 0.085)],
    "BMR_EEC": [("Bangkok", 0.15, 0.84), ("Bang Pakong", 0.79, 0.89),
                ("Bang Phra", 0.37, 0.31), ("Nong Kho", 0.76, 0.19)],
    "TOKYO_4": [("Tone River", 0.49, 0.81), ("Tokyo 23 wards", 0.27, 0.31)],
}
HYDRO_LABELS = {"Johor River", "Linggiu", "Bang Pakong", "Bang Phra", "Nong Kho", "Tone River"}
INK, CORE_LINE, CORE_FILL = "#273843", "#77716C", "#E5DED2"
LAND, BORDER, SEA = "#F8F7F3", "#C6CBCB", "#EDF5F8"
WATER, LAKE, LINK, DC = "#589FB9", "#9DD2E1", "#24668F", "#A85F26"
SYMBOLS = {"facility": ("s", LINK, LINK), "dc": ("D", DC, DC), "service": ("o", "white", CORE_LINE)}


def input_paths():
    return (LOCATIONS, LINKS, GIS / "core_boundaries.geojson",
            *(GIS / f"{region}_{layer}.geojson" for region in MAPS for layer in ("basemap", "hydro")))


def features(path):
    return json.loads(path.read_text(encoding="utf-8"))["features"]


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def geometry(ax, geom, **style):
    if geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        polygon = orient(geom)
        rings = [MplPath(ring.coords) for ring in (polygon.exterior, *polygon.interiors)]
        ax.add_patch(PathPatch(MplPath.make_compound_path(*rings), **style))
    elif geom.geom_type == "LineString":
        style.pop("facecolor", None)
        ax.plot(*geom.xy, c=style.pop("edgecolor"), **style)
    elif geom.geom_type.startswith("Multi") or geom.geom_type == "GeometryCollection":
        for item in geom.geoms:
            geometry(ax, item, **style)


def draw_water_map(fig, page_width, page_height):
    placements = read_rows(LOCATIONS)
    links = read_rows(LINKS)
    cores = {f["properties"]["region"]: shape(f["geometry"]) for f in features(GIS / "core_boundaries.geojson")}
    plot_width, plot_height = 55.4, 36.9
    for index, (region, settings) in enumerate(MAPS.items()):
        title, center, width, crs, core, water_ids = settings
        x, top = 4.2 + index * 58.0, 10.4
        fig.text((x + plot_width / 2) / page_width, 1 - 6.0 / page_height, title,
                 fontsize=7.5, color=INK, weight="bold", ha="center", va="center")
        ax = fig.add_axes([x / page_width, 1 - (top + plot_height) / page_height,
                           plot_width / page_width, plot_height / page_height])
        ax.set_facecolor(SEA)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set(color=BORDER, linewidth=0.5)
        project = Transformer.from_crs(4326, crs, always_xy=True).transform
        cx, cy = project(*center)
        height = width * plot_height / plot_width
        bounds = (cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2)
        extent = box(*bounds)
        ax.set(xlim=(bounds[0], bounds[2]), ylim=(bounds[1], bounds[3]), aspect="equal")

        def clipped(geom):
            return transform(project, geom).intersection(extent).simplify(55, preserve_topology=True)

        for feature in features(GIS / f"{region}_basemap.geojson"):
            geometry(ax, clipped(shape(feature["geometry"])), facecolor=LAND, edgecolor=BORDER,
                     linewidth=0.45, zorder=1)
        geometry(ax, clipped(cores[core]), facecolor=CORE_FILL, edgecolor=CORE_LINE, linewidth=0.6, zorder=2)
        seen = set()
        for feature in features(GIS / f"{region}_hydro.geojson"):
            name = feature["properties"]["hydro_id"]
            if name in water_ids:
                geom = clipped(shape(feature["geometry"]))
                assert not geom.is_empty, name
                geometry(ax, geom, facecolor=LAKE, edgecolor=WATER, linewidth=0.7, zorder=3)
                seen.add(name)
        assert seen == set(water_ids)

        points = {r["id"]: project(float(r["longitude"]), float(r["latitude"]))
                  for r in placements if r["system"] == region}
        if region == "BMR_EEC":
            # The supplier has no single mapped point. Start the schematic
            # paths at the name, away from the actual facility markers.
            points["east_water"] = (bounds[0] + 0.72 * width, bounds[1] + 0.41 * height)
            ax.text(0.735, 0.41, "East Water\nnetwork", transform=ax.transAxes,
                    color=LINK, fontsize=6.35, ha="left", va="center", zorder=8,
                    bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.8, "pad": 0.7})
        for r in links:
            if r["system"] == region:
                patch = FancyArrowPatch(points[r["source"]], points[r["target"]], arrowstyle="-|>",
                                        connectionstyle="arc3,rad=0.1", mutation_scale=6.5,
                                        lw=0.78, linestyle=(0, (2.5, 1.6)),
                                        color=LINK, shrinkA=4, shrinkB=4, zorder=4)
                ax.add_patch(patch)

        for r in placements:
            if r["system"] != region:
                continue
            xy = points[r["id"]]
            assert extent.covers(shape({"type": "Point", "coordinates": xy})), r["id"]
            marker, face, edge = SYMBOLS[r["kind"]]
            ax.plot(*xy, marker=marker, mfc=face, mec=edge, mew=0.75, ms=3.9, ls="none", zorder=7)
            ax.annotate(r["label"], xy=xy, xytext=(float(r["label_x"]), float(r["label_y"])),
                        textcoords="axes fraction", fontsize=6.6, va="center", zorder=8,
                        color=INK,
                        arrowprops={"arrowstyle": "-", "shrinkA": 1.6, "shrinkB": 3.4,
                                    "color": "#77868D", "lw": 0.45})
        for name, lx, ly in MAP_COORDINATES[region]:
            hydro = name in HYDRO_LABELS
            ax.text(lx, ly, name, transform=ax.transAxes, ha="center", va="center", zorder=6,
                    fontsize=6.35, color=LINK if hydro else INK, style="italic" if hydro else "normal")

        scale = 20_000 if width > 100_000 else 10_000
        sx, sy = bounds[0] + 0.055 * width, bounds[1] + 0.075 * height
        ax.plot([sx, sx + scale], [sy, sy], color=INK, lw=0.75, zorder=6)
        ax.text(sx + scale / 2, sy + 0.026 * height, f"{scale // 1000} km", ha="center", va="bottom",
                color=INK, fontsize=6.2, zorder=6)

    handles = [
        Line2D([], [], color=WATER, lw=1, label="River or reservoir"),
        Line2D([], [], marker="s", mfc=LINK, mec=LINK, ms=4, ls="none", label="Water facility"),
        Line2D([], [], marker="D", mfc=DC, mec=DC, ms=4, ls="none", label="Data-centre area"),
        Line2D([], [], marker="o", mfc="white", mec=CORE_LINE, ms=4, ls="none", label="Public supply area"),
        Line2D([], [], color=LINK, lw=0.85, ls=(0, (2.5, 1.6)), label="Supply link (schematic)"),
    ]
    fig.legend(handles=handles, ncol=5, frameon=False, loc="center", fontsize=6.6, handletextpad=0.45,
               columnspacing=1.4, handlelength=1.9, bbox_to_anchor=(0.5, 1 - 52 / page_height))
