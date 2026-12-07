"""Draw tax receipts and public service spending for Figure 3."""

import argparse
import csv
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter


HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[2]
WORK = PAPER.parent
MAIN = PAPER / "main/figure3"
INPUTS = HERE / "inputs"
sys.path.insert(0, str(WORK / "asia_country_dc_20261016/.deps/cnsplots_0_8_0"))
import cnsplots as cns

WIDTH, HEIGHT = 210, 73
FONT_FAMILY = "Liberation Sans"
PANEL_LETTER_PT, HEADING_PT, LABEL_PT = 11, 8, 7
PREVIEW_DPI = 300
PAGE_MARGIN, COLUMN_GAP = 2, 3.4
COLUMN_WIDTH = (WIDTH - 2 * PAGE_MARGIN - 2 * COLUMN_GAP) / 3
COLUMN_LEFTS = tuple(PAGE_MARGIN + index * (COLUMN_WIDTH + COLUMN_GAP) for index in range(3))
PLOT_INSET = 24.8
PLOT_WIDTH = COLUMN_WIDTH - PLOT_INSET
HEADING_INSET = 5.9
ROW_LABEL_INSET = 2.1
FIRST_TOP, SECOND_TOP, SPENDING_HEIGHT = 16.8, 47.4, 21
LAST_BOTTOM = SECOND_TOP + SPENDING_HEIGHT
REGIONS = ("Batam", "Chonburi (EEC)", "Chiba Prefecture")
TAX_SCALES = {
    "Batam": ((-5, 55), (0, 25, 50)),
    "Chonburi (EEC)": ((-12.5, 2.5), (-10, -5, 0)),
    "Chiba Prefecture": ((-5, 70), (0, 30, 60)),
}
REGION_ALIASES = {"Batam area": "Batam", "EEC": "Chonburi (EEC)", "Chiba": "Chiba Prefecture"}
ROW_LABELS = ("Batam", "Chonburi", "Inzai–Shiroi")
STUDY_REGIONS = ("SJB", "Bangkok–EEC", "Greater Tokyo")
FISCAL = INPUTS / "figure3a_combined_plot_data.csv"
CAPTION = HERE / "CAPTION.txt"
SOURCES = {
    "Tax receipts": ("a", FISCAL),
    "Education spending": ("b", FISCAL),
    "Health-related spending": ("b", INPUTS / "public_health_plot_data.csv"),
    "Social welfare and protection": ("c", INPUTS / "public_welfare_plot_data.csv"),
    "Housing and community": ("c", INPUTS / "public_housing_plot_data.csv"),
}
FISCAL_ORIGIN = "paper_figures/candidates/figure3a_combined_fiscal_trends_draft_20261129"
SERVICES_ORIGIN = "paper_figures/candidates/figure3_public_service_spending_draft_20261129"
FISCAL_INPUT_ORIGINS = {
    FISCAL: f"{FISCAL_ORIGIN}/{FISCAL.name}",
    INPUTS / "public_health_plot_data.csv": f"{SERVICES_ORIGIN}/public_health_plot_data.csv",
    INPUTS / "public_welfare_plot_data.csv": f"{SERVICES_ORIGIN}/public_welfare_plot_data.csv",
    INPUTS / "public_housing_plot_data.csv": f"{SERVICES_ORIGIN}/public_housing_plot_data.csv",
}
PANEL_TITLES = {
    "a": "Tax receipts over time",
    "b": "Education and health spending changes",
    "c": "Welfare and housing spending changes",
}
INK, MUTED, GRID = "#273843", "#50616D", "#D8DFE1"
MARKERS = {
    "DC cluster": dict(color="#24668F", lw=1.05, marker="o", ms=3.2),
    "Comparator": dict(color="#777777", lw=0.85, marker="o", ms=3.8, mfc="none", mew=0.75),
}
BAR_COLORS = {"DC cluster": "#24668F", "Comparator": "#9EADB6"}


def input_rows():
    data = []
    by_series = defaultdict(list)
    for measure, (panel, path) in SOURCES.items():
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row_number, row in enumerate(csv.DictReader(stream), start=2):
                if path == FISCAL and row["measure"] != measure:
                    continue
                region = REGION_ALIASES.get(row["region"], row["region"])
                role = "Comparator" if row["series"] == "Area average" else row["series"]
                item = dict(
                    panel=panel, measure=measure, region=region, geography=row["geography"], series=role,
                    fiscal_year=int(row["fiscal_year"]), fiscal_account=row["fiscal_account"],
                    currency=row["currency"], nominal_amount=row["nominal_amount"], population=row["population"],
                    nominal_per_resident=row["nominal_per_resident"], base_fiscal_year=int(row["base_fiscal_year"]),
                    pct_change_from_base_year=row["pct_change_from_base_year"],
                    source=FISCAL_INPUT_ORIGINS[path], source_csv_row=row_number,
                )
                data.append(item)
                by_series[measure, region, role].append(item)
    for points in by_series.values():
        latest = max(row["fiscal_year"] for row in points)
        for row in points:
            row["displayed"] = row["panel"] == "a" or row["fiscal_year"] == latest
    return data


def signed(value, decimals=0):
    return f"{value:+.{decimals}f}".replace("-", "−") if value else "0"


def plot_axes(fig, left, top, width, height, grid=None):
    ax = fig.add_axes([left / WIDTH, 1 - (top + height) / HEIGHT, width / WIDTH, height / HEIGHT])
    cns.setup_ax(ax)
    ax.spines[["top", "left", "right"]].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)
    ax.spines["bottom"].set_linewidth(0.5)
    ax.tick_params(axis="x", length=1.8, width=0.5, pad=1.8, labelsize=LABEL_PT, colors=MUTED)
    ax.tick_params(axis="y", length=0, pad=1.9, labelsize=LABEL_PT, colors=MUTED)
    ax.set_axisbelow(True)
    if grid is not None:
        ax.grid(axis=grid, color=GRID, lw=0.5)
    return ax


def draw_tax(fig, text, series, column_left):
    fig.legend(
        handles=[Line2D([], [], label=name, **style) for name, style in MARKERS.items()],
        ncol=2, loc="center left", frameon=False, fontsize=LABEL_PT, handlelength=1.8,
        handletextpad=0.5, columnspacing=1.4, borderaxespad=0,
        bbox_to_anchor=(column_left / WIDTH, 1 - 9.1 / HEIGHT),
    )
    left, width, height = column_left + PLOT_INSET, PLOT_WIDTH, 10.1
    label_left = column_left + ROW_LABEL_INSET
    text(left + width / 2, 13.0, "Change per resident from first FY (%)",
         ha="center", size=LABEL_PT, color=MUTED)
    step = (LAST_BOTTOM - height - FIRST_TOP) / (len(REGIONS) - 1)
    for row_index, (region, cluster, study_area) in enumerate(zip(REGIONS, ROW_LABELS, STUDY_REGIONS, strict=True)):
        top = FIRST_TOP + row_index * step
        centre = top + height / 2
        text(label_left, centre - 1.28, cluster, size=LABEL_PT, weight="bold")
        text(label_left, centre + 1.38, study_area, size=LABEL_PT, color=MUTED)
        # Give the more closely spaced Chonburi ticks extra vertical clearance.
        plot_height = height + 1 if region == "Chonburi (EEC)" else height
        ax = plot_axes(fig, left, centre - plot_height / 2, width, plot_height, "y")
        limits, ticks = TAX_SCALES[region]
        years = [row["fiscal_year"] for row in series["Tax receipts", region, "DC cluster"]]
        ax.set(xlim=(years[0] - 0.2, years[-1] + 0.2), ylim=limits)
        ax.set_xticks(years, [str(year) for year in years])
        ax.set_yticks(ticks, [str(tick).replace("-", "−") for tick in ticks])
        ax.grid(axis="x", color="#EDF0F1", lw=0.45)
        ax.tick_params(axis="x", length=1.5, pad=1.4)
        ax.tick_params(axis="y", pad=1.5)
        ax.axhline(0, color="#9AABB5", lw=0.65, zorder=2)
        for role, style in MARKERS.items():
            points = series["Tax receipts", region, role]
            assert [row["fiscal_year"] for row in points] == years
            values = [float(row["pct_change_from_base_year"]) for row in points]
            assert all(limits[0] < value < limits[1] for value in values)
            ax.plot(years, values, **style, markevery=slice(1, None), zorder=3)


def draw_spending(fig, text, series, measure, column_left, top, limits, ticks, bars=False):
    label_left = column_left + ROW_LABEL_INSET
    left = column_left + PLOT_INSET
    height = SPENDING_HEIGHT
    ax = plot_axes(fig, left, top, PLOT_WIDTH, height)
    ax.set(xlim=limits, ylim=(len(REGIONS), 0), yticks=[])
    ax.set_xticks(ticks)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: signed(value)))
    if bars:
        ax.axvline(0, color="#81939F", lw=0.6, linestyle=(0, (2.5, 2.5)), zorder=2)
    for boundary in range(1, len(REGIONS)):
        ax.axhline(boundary, color=GRID, lw=0.4, zorder=1)

    for index, (region, label) in enumerate(zip(REGIONS, ROW_LABELS)):
        position = index + 0.5
        label_y = top + height * position / len(REGIONS)
        host, = series[measure, region, "DC cluster"]
        text(label_left, label_y - 1.3, label, size=LABEL_PT, weight="bold")
        period = f"FY{host['base_fiscal_year'] % 100:02d}–{host['fiscal_year'] % 100:02d}"
        text(label_left, label_y + 1.38, period, size=LABEL_PT, color=MUTED)

        endpoints = {}
        for role in MARKERS:
            points = series[measure, region, role]
            if points:
                point, = points
                assert point["base_fiscal_year"] == host["base_fiscal_year"]
                assert point["fiscal_year"] == host["fiscal_year"]
                endpoints[role] = float(point["pct_change_from_base_year"])
        if not bars and len(endpoints) == 2:
            ax.plot(list(endpoints.values()), [position, position], color="#B2C0C8", lw=0.9, zorder=2)

        rightmost = max(endpoints, key=endpoints.get)
        for role_index, (role, value) in enumerate(endpoints.items()):
            assert limits[0] < value < limits[1]
            if bars:
                y = position + (-0.2, 0.2)[role_index]
                ax.barh(y, value, height=0.26, color=BAR_COLORS[role], zorder=3)
                side = -1 if value < 0 else 1
            else:
                y = position
                ax.plot(value, y, linestyle="none", **MARKERS[role], zorder=3)
                side = 1 if role == rightmost else -1
            ax.annotate(signed(value, 1), (value, y), xytext=(side * 3, 0), textcoords="offset points",
                        ha="left" if side > 0 else "right", va="center", size=LABEL_PT,
                        color=INK if role == "DC cluster" else MUTED)


def render(data):
    series = defaultdict(list)
    for item in data:
        if item["displayed"]:
            series[item["measure"], item["region"], item["series"]].append(item)
    fig = cns.figure(width=WIDTH, height=HEIGHT, unit="mm", color_cycle="Nature")
    plt.rcParams.update({
        "font.family": FONT_FAMILY, "font.size": LABEL_PT, "text.color": INK, "pdf.fonttype": 42,
        "svg.fonttype": "none", "svg.hashsalt": "fig3-local-fiscal-trends", "savefig.bbox": None,
        "axes.linewidth": 0.5,
    })

    def text(x, y, value, **style):
        fig.text(x / WIDTH, 1 - y / HEIGHT, value, va="center", **style)

    a_left, b_left, c_left = COLUMN_LEFTS
    for letter, left, heading in zip(
        "abc", COLUMN_LEFTS, ("Local tax receipts", "Education spending", "Social welfare and protection"),
        strict=True,
    ):
        text(left, 4.5, letter, size=PANEL_LETTER_PT, weight="bold", color="black")
        text(left + HEADING_INSET, 4.7, heading, size=HEADING_PT, weight="bold")

    draw_tax(fig, text, series, a_left)
    text(b_left + PLOT_INSET + PLOT_WIDTH / 2, 11.7, "Change per resident (%)",
         ha="center", size=LABEL_PT, color=MUTED)
    text(b_left + HEADING_INSET, SECOND_TOP - 3.3, "Health-related spending", size=HEADING_PT, weight="bold")
    draw_spending(fig, text, series, "Education spending", b_left, FIRST_TOP, (0, 38), (0, 10, 20, 30))
    draw_spending(fig, text, series, "Health-related spending", b_left, SECOND_TOP, (0, 310), (0, 100, 200, 300))

    bar_limits, bar_ticks = (-92, 60), (-75, -50, -25, 0, 25, 50)
    text(c_left + PLOT_INSET + PLOT_WIDTH / 2, 11.7, "Change in spending per resident (%)",
         ha="center", size=LABEL_PT, color=MUTED)
    text(c_left + HEADING_INSET, SECOND_TOP - 3.3, "Housing and community", size=HEADING_PT, weight="bold")
    draw_spending(fig, text, series, "Social welfare and protection", c_left, FIRST_TOP, bar_limits, bar_ticks, bars=True)
    draw_spending(fig, text, series, "Housing and community", c_left, SECOND_TOP, bar_limits, bar_ticks, bars=True)
    return fig


def audit_layout(fig, output):
    from audit_panel_alignment import audit_layout_manifest, require_matplotlib_panel_alignment, write_json_report

    output.mkdir(parents=True, exist_ok=True)
    axis_audit = require_matplotlib_panel_alignment(
        fig,
        panel_ids=("a-Batam", "a-Chonburi", "a-Chiba", "b-education", "b-health", "c-welfare", "c-housing"),
        row_groups=[["b-education", "c-welfare"], ["b-health", "c-housing"]],
        column_groups=[
            ["a-Batam", "a-Chonburi", "a-Chiba"],
            ["b-education", "b-health"],
            ["c-welfare", "c-housing"],
        ],
        json_out=output / "figure3.axes-alignment.json",
        strict=True,
    )
    layout = axis_audit["layout"]
    panels = []
    for letter in "abc":
        boxes = [panel["bbox_pt"] for panel in layout["panels"] if panel["id"].startswith(f"{letter}-")]
        label, = [artist for artist in fig.texts if artist.get_text() == letter]
        x, y = label.get_transform().transform(label.get_position())
        panels.append({
            "id": letter,
            "bbox_pt": [min(box[0] for box in boxes), min(box[1] for box in boxes),
                        max(box[2] for box in boxes), max(box[3] for box in boxes)],
            "panel_label": letter,
            "panel_label_anchor_pt": [x * 72 / fig.dpi, y * 72 / fig.dpi],
        })
    panel_audit = audit_layout_manifest({
        "schema_version": layout["schema_version"],
        "backend": layout["backend"],
        "figure": layout["figure"],
        "panels": panels,
        "row_groups": [["a", "b", "c"]],
    }, require_panel_labels=True)
    write_json_report(panel_audit, output / "figure3.alignment.json")
    if panel_audit["verdict"] != "PASS":
        raise ValueError("Figure 3 panels failed row alignment")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=MAIN, help="Output directory (defaults to main/figure3).")
    parser.add_argument("--qa-dir", type=Path, help="Write the panel alignment audit (requires the Nature Figure audit module on PYTHONPATH).")
    args = parser.parse_args()
    output = args.out
    output.mkdir(parents=True, exist_ok=True)
    data = input_rows()
    with cns.settings.context(verbosity=0, font_family=FONT_FAMILY):
        fig = render(data)
        if args.qa_dir:
            audit_layout(fig, args.qa_dir)
        for extension in ("pdf", "svg"):
            fig.savefig(output / f"figure3.{extension}", facecolor="white")
        fig.savefig(output / "figure3.png", dpi=600, facecolor="white")
        fig.savefig(output / "figure3_preview.png", dpi=PREVIEW_DPI, facecolor="white")
        plt.close(fig)
    with (output / "figure3_plot_data.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    (output / "figure3_caption.txt").write_bytes(CAPTION.read_bytes())
    input_paths = {path for _, path in SOURCES.values()} | {CAPTION, Path(__file__).resolve()}
    metadata = {
        "figure": 3,
        "title": CAPTION.read_text(encoding="utf-8").splitlines()[0],
        "status": "current_main_text",
        "version": "main_fiscal_row_20261203",
        "candidate_bundle": "paper_figures/candidates/figures3_to_5_reorganization_20261129/figure3",
        "data_bundle": str(HERE.relative_to(WORK)),
        "build_script": "paper_figures/scripts/compose_figure3.py",
        "caption_path": "paper_figures/captions/figure3.txt",
        "supplementary_figure": {
            "number": "S4",
            "pdf": "paper_figures/supplementary/figure3_public_programmes_20261130/SI_public_program_milestones.pdf",
            "caption": "paper_figures/supplementary/figure3_public_programmes_20261130/SI_public_program_milestones_caption.txt",
        },
        "previous_edition": "main_compact_layout_20261203",
        "canvas_mm": [WIDTH, HEIGHT],
        "panels": PANEL_TITLES,
        "typography": {
            "font": FONT_FAMILY,
            "panel_letter_pt": PANEL_LETTER_PT,
            "heading_pt": HEADING_PT,
            "label_pt": LABEL_PT,
            "language": "American English",
        },
        "panel_plot_width_mm": PLOT_WIDTH,
        "panel_a_y_limits_percent": {region: list(limits) for region, (limits, _) in TAX_SCALES.items()},
        "data_rows": len(data),
        "displayed_fiscal_rows": sum(row["displayed"] for row in data),
        "original_fiscal_inputs": {
            str(path.relative_to(WORK)): origin for path, origin in sorted(FISCAL_INPUT_ORIGINS.items())
        },
        "inputs_sha256": {
            str(path.relative_to(WORK)): sha256(path.read_bytes()).hexdigest()
            for path in sorted(input_paths)
        },
    }
    metadata["export_sha256"] = {
        name: sha256((output / name).read_bytes()).hexdigest()
        for name in ("figure3.pdf", "figure3.svg", "figure3.png", "figure3_preview.png")
    }
    (output / "SOURCE.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
