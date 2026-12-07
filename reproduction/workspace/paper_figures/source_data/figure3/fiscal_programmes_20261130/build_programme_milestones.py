"""Render the documented public program timeline as Supplementary Fig. S4."""

import argparse
from collections import Counter
import csv
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D


WIDTH_MM, HEIGHT_MM = 176, 70.5
FONT_FAMILY, LABEL_PT, HEADING_PT = "Liberation Sans", 7, 8
INK, MUTED = "#273843", "#50616D"
STUDY_REGIONS = ("SJB", "Bangkok–EEC", "Greater Tokyo")
PROGRAMMES = Path(__file__).with_name("figure3_programmes.csv")
STEM = "SI_public_program_milestones"
TITLE = "Public program milestones"
CAPTION_TITLE = "Supplementary Fig. S4 | Public program milestones in data center host regions."

TIMELINE_MARKERS = {
    "reported": ("Activity reported", dict(color="#24668F", marker="o")),
    "effective": ("Policy in force", dict(color="#287674", marker="s")),
    "pledged": ("Pledged", dict(color="#A9502E", marker="D", mfc="white")),
    "scheduled": ("Scheduled", dict(color="#A9502E", marker="^", mfc="white")),
}
# Label anchors are measured in mm from the figure's left edge.
TIMELINE_CALLOUTS = {
    "Batam": (32, -1, "left"),
    "Singapore": (67, 1, "left"),
    "Johor Bahru": (80, -1, "left"),
    "Johor state": (111, -1, "left"),
    "Kulai": (115, 1, "left"),
    "Bangkok": (106, -1, "left"),
    "Chonburi": (171, 1, "right"),
    "Tama": (44, -1, "left"),
    "Inzai": (63, 1, "left"),
}
# These are the editorial callout abbreviations used in the main-text panel.
TIMELINE_LABELS = {
    "Batam": "Streetlight earmark",
    "Singapore": "ITE diploma graduate",
    "Johor Bahru": "Water education",
    "Kulai": "School art & tech",
}
PREVIEW_DPI = 300


def read_programmes():
    with PROGRAMMES.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len(TIMELINE_CALLOUTS)
    assert {row["place"] for row in rows} == set(TIMELINE_CALLOUTS)
    assert {row["study_region"] for row in rows} == set(STUDY_REGIONS)
    return rows


def draw_programmes(fig, programmes):
    label_left = 3.5
    left, top, width, row_height = 31, 12.8, 140, 17.6
    height = row_height * len(STUDY_REGIONS)

    def text(x, y, value, **style):
        fig.text(x / WIDTH_MM, 1 - y / HEIGHT_MM, value, va="center", **style)

    text(label_left, 4.0, TITLE, size=HEADING_PT, weight="bold")
    fig.legend(
        handles=[
            Line2D([], [], label=name, linestyle="none", ms=3.6, mew=0.8, **style)
            for name, style in TIMELINE_MARKERS.values()
        ],
        ncol=4, loc="center left", frameon=False, fontsize=LABEL_PT, handlelength=1,
        handletextpad=0.4, columnspacing=1.15, borderaxespad=0,
        bbox_to_anchor=(label_left / WIDTH_MM, 1 - 9.4 / HEIGHT_MM),
    )
    ax = fig.add_axes([left / WIDTH_MM, 1 - (top + height) / HEIGHT_MM,
                       width / WIDTH_MM, height / HEIGHT_MM])
    ax.spines[["top", "left", "right"]].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)
    ax.spines["bottom"].set_linewidth(0.5)
    ax.tick_params(axis="x", length=1.8, width=0.5, pad=1.8, labelsize=LABEL_PT, colors=MUTED)
    ax.tick_params(axis="y", length=0)
    start, end = -0.5, 36
    ax.set(xlim=(start, end), ylim=(len(STUDY_REGIONS), 0), yticks=[])
    ax.set_xticks((0, 12, 24), ("2024", "2025", "2026"))
    ax.set_xticks((6, 18, 30), minor=True)
    ax.tick_params(axis="x", which="minor", bottom=False)

    lanes = {region: index + 0.5 for index, region in enumerate(STUDY_REGIONS)}
    for region, lane in lanes.items():
        ax.axhline(lane, color="#AAB8C1", lw=0.55, zorder=1)
        ax.vlines((0, 12, 24), lane - 0.045, lane + 0.045, color="#AAB8C1", lw=0.55, zorder=1)
        text(label_left, top + lane * row_height, region, size=LABEL_PT, weight="bold")

    for row in sorted(programmes, key=lambda record: record["timeline_month"]):
        place = row["place"]
        lane = lanes[row["study_region"]]
        centre = top + lane * row_height
        month = date.fromisoformat(f"{row['timeline_month']}-01")
        position = (month.year - 2024) * 12 + month.month - 0.5
        assert start < position < end
        _, style = TIMELINE_MARKERS[row["timeline_status"]]
        x, side, alignment = TIMELINE_CALLOUTS[place]
        marker_x = left + width * (position - start) / (end - start)
        offsets = (1.4, 10.6) if alignment == "left" else (-10.6, -1.4)
        target_x = min(max(marker_x, x + offsets[0]), x + offsets[1])
        target = start + (target_x - left) * (end - start) / width
        ax.plot([position, position, target], [lane, lane + side * 1.25 / row_height,
                 lane + side * 2 / row_height], color="#889BA7", lw=0.53, zorder=2)
        ax.plot(position, lane, linestyle="none", ms=4.3, mew=0.85, zorder=3, **style)
        heading_offset, label_offset = (-6.25, -3.45) if side < 0 else (3.45, 6.25)
        text(x, centre + heading_offset, f"{place} · {month:%b} ’{month:%y}",
             ha=alignment, size=LABEL_PT, weight="bold")
        text(x, centre + label_offset, TIMELINE_LABELS.get(place, row["timeline_label"]),
             ha=alignment, size=LABEL_PT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Directory for the SI figure exports.")
    parser.add_argument("--qa-dir", type=Path, help="Directory for the Nature Figure layout audit.")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": FONT_FAMILY,
        "font.size": LABEL_PT,
        "text.color": INK,
        "pdf.fonttype": 42,
        "svg.fonttype": "none",
        "svg.hashsalt": "si-public-program-milestones",
        "savefig.bbox": None,
    })
    fig = plt.figure(figsize=(WIDTH_MM / 25.4, HEIGHT_MM / 25.4), facecolor="white")
    programmes = read_programmes()
    draw_programmes(fig, programmes)
    if args.qa_dir:
        from audit_panel_alignment import require_matplotlib_panel_alignment

        args.qa_dir.mkdir(parents=True, exist_ok=True)
        require_matplotlib_panel_alignment(
            fig, json_out=args.qa_dir / f"{STEM}.alignment.json", strict=True,
        )
    metadata = {"Title": CAPTION_TITLE}
    fig.savefig(args.out / f"{STEM}.pdf", metadata=metadata)
    fig.savefig(args.out / f"{STEM}.svg", metadata=metadata)
    fig.savefig(args.out / f"{STEM}.png", dpi=600)
    fig.savefig(args.out / f"{STEM}_preview.png", dpi=PREVIEW_DPI)
    plt.close(fig)
    exports = [args.out / f"{STEM}{suffix}" for suffix in (".pdf", ".svg", ".png", "_preview.png")]
    inputs = [PROGRAMMES, Path(__file__)]
    source = {
        "figure": "Supplementary Fig. S4",
        "title": CAPTION_TITLE,
        "previous_panel": "Fig. 3d",
        "canvas_mm": [WIDTH_MM, HEIGHT_MM],
        "programme_rows": len(programmes),
        "study_regions": list(STUDY_REGIONS),
        "status_counts": dict(Counter(row["timeline_status"] for row in programmes)),
        "source_bundle": "paper_figures/source_data/figure3/fiscal_programmes_20261130",
        "inputs_sha256": {path.name: sha256(path.read_bytes()).hexdigest() for path in inputs},
        "export_sha256": {path.name: sha256(path.read_bytes()).hexdigest() for path in exports},
    }
    (args.out / f"{STEM}_source.json").write_text(
        json.dumps(source, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
