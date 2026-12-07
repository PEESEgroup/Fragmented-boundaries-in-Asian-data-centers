"""Figure 5a location maps. The arrows represent documented water relationships."""

import csv
from pathlib import Path
import runpy

from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, Patch
from pyproj import Transformer
from shapely.geometry import Point, box as bounds_box, shape
from shapely.ops import transform


HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[2]
STANDALONE = PAPER / "candidates/figure4_household_reliability_draft_20261129/water_map.py"
WATER_MAP = runpy.run_path(str(STANDALONE))
GIS = WATER_MAP["GIS"]
INDONESIAN_COAST = PAPER.parent / "sjb_haze_wind_map_20261026/data/REGIONAL_LAND.geojson"
GENERATION = GIS.parent / "ELECTRICITY_GENERATION_MAP_LOCATIONS.csv"
DC_SITES = GIS.parent / "SELECTED_DC_SITES.csv"
THAI_SUPPLY = GIS / "BMR_EEC_supply_nodes.csv"
TOKYO_SUPPLY = GIS / "TOKYO_4_supply_nodes.csv"
INK, CORE_LINE, CORE_FILL = (WATER_MAP[k] for k in ("INK", "CORE_LINE", "CORE_FILL"))
LAND, BORDER, SEA = (WATER_MAP[k] for k in ("LAND", "BORDER", "SEA"))
WATER, LAKE, LINK = (WATER_MAP[k] for k in ("WATER", "LAKE", "LINK"))
POWER = "#7965A0"
SYMBOLS = {**WATER_MAP["SYMBOLS"], "power": ("^", POWER, POWER)}
LINESTYLE = (0, (2.5, 1.6))

# Label positions are fractions of each frame, independent of map coordinates.
MAPS = {
    "SJB": {
        "title": "SJB",
        "center": (103.87, 1.51), "width": 222_000, "crs": 32648, "core": "REG_SJB",
        "hydro": ("JOHOR_RIVER", "LINGGIU_RESERVOIR"), "scale": 25_000,
        "points": {
            "sedenak": ("Sedenak DC area", 0.07, 0.75),
            "semangar": ("Semangar WTP", 0.55, 0.82),
            "sgj": ("Sungai Johor WTP", 0.65, 0.63),
            "jb": ("Johor Bahru", 0.25, 0.40),
            "BTMS004": ("Nongsa DC area", 0.69, 0.29),
            "BATAM_TJK": ("Tanjung Kasam plant", 0.64, 0.11),
        },
        "labels": (("Linggiu", 0.52, 0.94, True), ("Johor River", 0.34, 0.63, True),
                   ("Singapore", 0.44, 0.31, False), ("Batam", 0.51, 0.14, False),
                   ("Bintan", 0.90, 0.205, False)),
    },
    "BMR_EEC": {
        "title": "Bangkok–EEC",
        "center": (100.89, 13.43), "width": 174_000, "crs": 32647, "core": "TH_BANGKOK",
        "hydro": ("CHAO_PHRAYA_RIVER", "BANG_PAKONG_RIVER", "BANG_PHRA_RESERVOIR", "NONG_KHO_RESERVOIR"),
        "scale": 20_000,
        "points": {
            "bridge": ("Bridge DC (EWS)", 0.33, 0.57),
            "laem": ("Laem Chabang (PWA)", 0.18, 0.20),
            "BMR_P_PHANTHONG": ("Phanthong substation", 0.60, 0.65),
        },
        "labels": (("Bangkok", 0.35, 0.83, False), ("Bang Pakong River", 0.80, 0.87, True),
                   ("Bang Phra", 0.53, 0.32, True), ("Nong Kho", 0.74, 0.15, True)),
    },
    "TOKYO_4": {
        "title": "Greater Tokyo",
        "center": (139.93, 35.761), "width": 100_000, "crs": 32654, "core": "JP_TOKYO",
        "hydro": ("TONE", "EDO", "INBA_WEST"), "scale": 10_000,
        "points": {
            "intake": ("Kioroshi intake", 0.73, 0.89),
            "hokuso": ("Hokuso WTP", 0.77, 0.47),
            "newtown": ("Chiba New Town", 0.18, 0.70),
            "SITE-T001": ("Inzai DC area", 0.76, 0.64),
            "TKY_P_SHIN_KEIYO": ("Shin-Keiyo substation", 0.57, 0.32),
        },
        "labels": (("Tone River", 0.31, 0.91, True), ("Tokyo 23 wards", 0.27, 0.39, False)),
    },
}


def input_paths():
    """Return files used for coordinates, relationships and geographic layers."""
    return (STANDALONE, *WATER_MAP["input_paths"](), INDONESIAN_COAST, GENERATION, DC_SITES, THAI_SUPPLY, TOKYO_SUPPLY)


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def map_markers():
    for row in read_rows(WATER_MAP["LOCATIONS"]):
        yield row["system"], row["id"], row["kind"], row
    for path, key, selected in (
        (GENERATION, "asset_id", {"BATAM_TJK": ("SJB", "power")}),
        (DC_SITES, "site_id", {"BTMS004": ("SJB", "dc"), "SITE-T001": ("TOKYO_4", "dc")}),
        (THAI_SUPPLY, "node_id", {"BMR_P_PHANTHONG": ("BMR_EEC", "power")}),
        (TOKYO_SUPPLY, "node_id", {"TKY_P_SHIN_KEIYO": ("TOKYO_4", "power")}),
    ):
        rows = {row[key]: row for row in read_rows(path)}
        for marker_id, (region, kind) in selected.items():
            yield region, marker_id, kind, rows[marker_id]


def draw_map(fig, box):
    """Draw the three locators and common legend within a top-origin mm box."""
    features, geometry = WATER_MAP["features"], WATER_MAP["geometry"]
    left, top, width_mm, height_mm = box
    page_width, page_height = (value * 25.4 for value in fig.get_size_inches())
    gap = 3
    frame_width = (width_mm - 2 * gap) / 3
    frame_top = top + 5.9
    frame_height = top + height_mm - frame_top - 7.3
    heading_y = 1 - (frame_top - 3.7) / page_height
    cores = {f["properties"]["region"]: shape(f["geometry"]) for f in features(GIS / "core_boundaries.geojson")}
    markers = list(map_markers())
    links = read_rows(WATER_MAP["LINKS"])

    fig.text((left + 1.4) / page_width, heading_y, "a",
             fontsize=11, weight="bold", color="black", va="center")
    for index, (region, settings) in enumerate(MAPS.items()):
        x = left + index * (frame_width + gap)
        fig.text((x + frame_width / 2) / page_width, heading_y, settings["title"],
                 fontsize=8, color=INK, weight="bold", ha="center", va="center")
        ax = fig.add_axes([x / page_width, 1 - (frame_top + frame_height) / page_height,
                           frame_width / page_width, frame_height / page_height])
        ax.set_facecolor(SEA)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set(color=BORDER, linewidth=0.5)

        project = Transformer.from_crs(4326, settings["crs"], always_xy=True).transform
        cx, cy = project(*settings["center"])
        width = settings["width"]
        height = width * frame_height / frame_width
        x0, y0 = cx - width / 2, cy - height / 2
        extent = bounds_box(x0, y0, x0 + width, y0 + height)
        ax.set(xlim=(x0, x0 + width), ylim=(y0, y0 + height), aspect="equal")

        def clipped(geom):
            return transform(project, geom).intersection(extent).simplify(55, preserve_topology=True)

        if region == "SJB":
            # The frozen country outlines stop at Singapore. Add the published
            # Riau coast from the project's existing SJB regional map.
            riau = bounds_box(102.7, 0.65, 105.1, 1.222)
            for feature in features(INDONESIAN_COAST):
                geom = shape(feature["geometry"]).intersection(riau)
                geometry(ax, clipped(geom), facecolor=LAND, edgecolor=BORDER, linewidth=0.45, zorder=1)
        for feature in features(GIS / f"{region}_basemap.geojson"):
            geometry(ax, clipped(shape(feature["geometry"])), facecolor=LAND, edgecolor=BORDER,
                     linewidth=0.45, zorder=1)
        geometry(ax, clipped(cores[settings["core"]]), facecolor=CORE_FILL, edgecolor=CORE_LINE,
                 linewidth=0.55, zorder=2)
        for feature in features(GIS / f"{region}_hydro.geojson"):
            if feature["properties"]["hydro_id"] in settings["hydro"]:
                geometry(ax, clipped(shape(feature["geometry"])), facecolor=LAKE, edgecolor=WATER,
                         linewidth=0.65, zorder=3)

        points = {}
        for system, marker_id, kind, row in markers:
            if system == region and marker_id in settings["points"]:
                xy = project(float(row["longitude"]), float(row["latitude"]))
                if not extent.covers(Point(xy)):
                    raise ValueError(f"{marker_id} lies outside the {region} frame")
                points[marker_id] = (xy, kind)
        if set(settings["points"]) != set(points):
            raise ValueError(f"Missing {region} markers: {set(settings['points']) - set(points)}")
        if region == "BMR_EEC":
            supplier_x, supplier_y = 0.75, 0.44
            points["east_water"] = ((x0 + supplier_x * width, y0 + supplier_y * height), None)
            ax.text(supplier_x, supplier_y, "East Water\nnetwork", transform=ax.transAxes,
                    color=LINK, fontsize=7, ha="left", va="center", zorder=8,
                    bbox={"facecolor": LAND, "edgecolor": "none", "alpha": 0.85, "pad": 0.8})
        for row in links:
            if row["system"] != region:
                continue
            patch = FancyArrowPatch(points[row["source"]][0], points[row["target"]][0], arrowstyle="-|>",
                                    connectionstyle="arc3,rad=0.10", mutation_scale=6.0, lw=0.85,
                                    linestyle=LINESTYLE, color=LINK, shrinkA=3.5, shrinkB=3.5, zorder=4)
            ax.add_patch(patch)

        for marker_id, (label, lx, ly) in settings["points"].items():
            xy, kind = points[marker_id]
            marker, face, edge = SYMBOLS[kind]
            ax.plot(*xy, marker=marker, mfc=face, mec=edge, mew=0.7, ms=4.2, ls="none", zorder=7)
            ax.annotate(label, xy=xy, xytext=(lx, ly), textcoords="axes fraction", fontsize=7,
                        color=INK, va="center", zorder=8,
                        arrowprops={"arrowstyle": "-", "shrinkA": 1.6, "shrinkB": 3.0,
                                    "color": "#77868D", "lw": 0.45})
        for label, lx, ly, hydro in settings["labels"]:
            ax.text(lx, ly, label, transform=ax.transAxes, ha="center", va="center", zorder=6, fontsize=7,
                    color=LINK if hydro else INK, style="italic" if hydro else "normal")

        scale = settings["scale"]
        sx, sy = x0 + 0.047 * width, y0 + 0.071 * height
        ax.plot([sx, sx + scale], [sy, sy], color=INK, lw=0.75, zorder=6)
        ax.text(sx + scale / 2, sy + 0.024 * height, f"{scale // 1000} km", ha="center", va="bottom",
                color=INK, fontsize=7, zorder=6)

    handles = [Patch(facecolor=CORE_FILL, edgecolor=CORE_LINE, linewidth=0.55, label="Urban core"),
               Line2D([], [], color=WATER, lw=1, label="River or reservoir")]
    for kind, label in (("facility", "Water facility"), ("power", "Power facility"),
                        ("dc", "Data center area"), ("service", "Public supply area")):
        marker, face, edge = SYMBOLS[kind]
        handles.append(Line2D([], [], marker=marker, mfc=face, mec=edge, ms=4, ls="none", label=label))
    handles.append(Line2D([], [], color=LINK, lw=0.85, ls=LINESTYLE, label="Water link (schematic)"))
    fig.legend(handles=handles, ncol=len(handles), frameon=False, loc="center", fontsize=7,
               labelcolor=INK, handletextpad=0.38, columnspacing=1.1, handlelength=1.65,
               bbox_to_anchor=((left + width_mm / 2) / page_width, 1 - (top + height_mm - 2.8) / page_height))
