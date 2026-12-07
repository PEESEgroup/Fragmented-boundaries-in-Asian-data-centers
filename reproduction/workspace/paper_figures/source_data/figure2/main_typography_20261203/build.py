"""Assemble Figure 2 at compact manuscript size from frozen panel artwork."""

import argparse
from copy import deepcopy
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import pymupdf


HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[2]
SOURCE = PAPER / "candidates/figure2_land_economy_20261128"
RENDERER = PAPER / "scripts/render_figure_svg.py"
GVA_DATA = HERE.parent / "land_economy_20261128/figure2b_gva_percent_plot.csv"
SVG = "{http://www.w3.org/2000/svg}"
POINTS_PER_MM = 72 / 25.4
COLUMN_MM, GAP_MM = 65.5, 2.5
ROW_HEIGHTS_MM, ROW_GAP_MM = (93, 75.25), 0.5
WIDTH_MM = 3 * COLUMN_MM + 2 * GAP_MM
HEIGHT_MM = sum(ROW_HEIGHTS_MM) + ROW_GAP_MM
REFERENCE_RENDER_HEIGHT_MM = 184
MAP_SCALE = 0.815
PLOT_WIDTH_SCALE = {"a": 0.875, "b": 0.98, "c": 0.89, "d": MAP_SCALE, "e": 0.90, "f": 0.857}
LOWER_PLOT_LIFT_PT = 5.1
LOWER_PLOT_TOP_PT = 68.740157
LOWER_PLOT_BASE_PT = 230.173228
LOWER_MAP_BASE_PT = 234.708661 * MAP_SCALE
LOWER_PLOT_HEIGHT_SCALE = (
    (LOWER_MAP_BASE_PT - (LOWER_PLOT_TOP_PT - LOWER_PLOT_LIFT_PT))
    / (LOWER_PLOT_BASE_PT - LOWER_PLOT_TOP_PT)
)
STANDARD_FONT = re.compile(r"(?<=font-size:)\s*(?:6\.7|6\.8)px\b")
LABEL_OFFSETS_PT = {
    "a": {"Bangkok–EEC": -1.3, "Greater Tokyo": 0.5},
    "e": {"2022 (%)": 1.25, "2022–25 (pp)": 1.25},
    "f": {"expansion": 1.25, "replacement": 1.25},
}


def set_canvas(root, width, height):
    root.set("width", f"{width}mm")
    root.set("height", f"{height}mm")
    width_pt, height_pt = width * POINTS_PER_MM, height * POINTS_PER_MM
    root.set("viewBox", f"0 0 {width_pt} {height_pt}")
    background = root.find(SVG + "rect")
    background.set("width", str(width_pt))
    background.set("height", str(height_pt))


def render_pdf(svg, pdf, width, height):
    subprocess.run(
        ["/usr/bin/python3", str(RENDERER), str(svg), str(pdf), str(width), str(height)],
        check=True,
    )


def stage_artwork(root, stem, width, height, image_count, render_height=None):
    svg = stem.with_suffix(".svg")
    ET.ElementTree(root).write(svg, encoding="utf-8", xml_declaration=True)
    pdf = stem.with_suffix(".pdf")
    if render_height is None:
        render_pdf(svg, pdf, width, height)
    else:
        # Cairo's text positioning depends on the layout viewport. Keep the
        # reference viewport for the upper row and trim the unused lower area
        # through the PDF MediaBox so the finished page has the compact size.
        with TemporaryDirectory() as temporary:
            render_stem = Path(temporary) / "figure2"
            render_root = deepcopy(root)
            set_canvas(render_root, width, render_height)
            render_svg = render_stem.with_suffix(".svg")
            render_file = render_stem.with_suffix(".pdf")
            ET.ElementTree(render_root).write(render_svg, encoding="utf-8", xml_declaration=True)
            render_pdf(render_svg, render_file, width, render_height)
            with pymupdf.open(render_file) as document:
                page = document[0]
                width_pt, height_pt = page.rect.width, page.rect.height
                page.set_mediabox(pymupdf.Rect(0, height_pt - height * POINTS_PER_MM, width_pt, height_pt))
                document.save(pdf)
    with pymupdf.open(pdf) as document:
        page = document[0]
        assert abs(page.rect.width - width * POINTS_PER_MM) < 0.001
        assert abs(page.rect.height - height * POINTS_PER_MM) < 0.001
        sizes = {
            round(span["size"], 2) for block in page.get_text("dict")["blocks"]
            for line in block.get("lines", []) for span in line["spans"]
        }
        assert sizes == {7, 8, 11}, sizes
        assert len(page.get_image_info()) == image_count
        page.get_pixmap(dpi=600, alpha=False).save(stem.with_suffix(".png"))
        page.get_pixmap(dpi=185, alpha=False).save(stem.with_name(f"{stem.name}_preview.png"))


def standalone_svg(root, letter, width, height):
    art = ET.Element(SVG + "svg", {
        "width": f"{width:g}mm",
        "height": f"{height:g}mm",
        "viewBox": f"0 0 {width * POINTS_PER_MM} {height * POINTS_PER_MM}",
        "version": "1.1",
    })
    ET.SubElement(art, SVG + "rect", {"width": "100%", "height": "100%", "fill": "white"})
    panel = deepcopy(root.find(f"{SVG}g[@id='panel_{letter}']"))
    del panel.attrib["transform"]
    art.append(panel)
    return art


def fit_land_legend(panel):
    """Align the four keys in two columns and wrap the longest phrase."""
    for number, center, length, text_x in (
        (43, 7, 0, 14), (44, 7, 5.5, 14),
        (45, 108, 0, 117), (46, 108, 6.45, 117),
    ):
        line = plot_group(panel, f"c_line2d_{number}")
        marker = line.find(f".//{SVG}use")
        if length:
            y = float(marker.get("y"))
            left, right = center - length / 2, center + length / 2
            line.find(SVG + "path").set("d", f"M {left} {y} L {center} {y} L {right} {y}")
        marker.set("x", str(center))
        text = plot_group(panel, f"c_text_{number - 17}").find(SVG + "text")
        text.set("x", str(text_x))
        text.attrib.pop("transform", None)
    right_key = plot_group(panel, "c_text_29").find(SVG + "text")
    wrap_svg_text(right_key, "IT equivalent +", "design range")


def wrap_svg_text(text, first_line, second_line):
    """Break one legend phrase without changing its typography or wording."""
    assert text.text == f"{first_line} {second_line}"
    text.text = f"{first_line} "
    line = ET.SubElement(text, SVG + "tspan", {"x": text.get("x"), "dy": "8"})
    line.text = second_line


def appended_transform(node, transform):
    original = node.get("transform", "")
    node.set("transform", f"{original} {transform}".strip())


def scale_around(x, y, sx, sy):
    return f"translate({x:g} {y:g}) scale({sx:.12g} {sy:.12g}) translate({-x:g} {-y:g})"


def plot_group(panel, identifier):
    group = panel.find(f".//{SVG}g[@id='{identifier}']")
    assert group is not None, identifier
    return group


def update_batam_gva(panel):
    """Refresh Batam's stack, ranges and label in the frozen economic artwork."""
    with GVA_DATA.open(encoding="utf-8", newline="") as stream:
        row, = (row for row in csv.DictReader(stream) if (row["region"], row["label"]) == ("SJB", "Batam"))

    axis = plot_group(panel, "b_line2d_4").find(SVG + "path").get("d").split()
    left, right = float(axis[1]), float(axis[4])
    maximum = float(row["axis_max_percent"])

    def position(field):
        return left + (right - left) * float(row[field]) / maximum

    def set_x(group, coordinates):
        path = plot_group(panel, group).find(SVG + "path")
        tokens = path.get("d").split()
        for index, x in zip(range(1, len(tokens), 3), coordinates, strict=True):
            tokens[index] = f"{x:.6f}"
        path.set("d", " ".join(tokens))

    stock, total = position("existing_percent"), position("total_percent")
    set_x("b_patch_8", (left, stock, stock, left))
    set_x("b_patch_9", (stock, total, total, stock))
    for first, scenario in ((31, "joint"), (34, "supply")):
        low, high = (position(f"{scenario}_{side}_percent") for side in ("low", "high"))
        set_x(f"b_line2d_{first}", (low, high))
        set_x(f"b_line2d_{first+1}", (low, low))
        set_x(f"b_line2d_{first+2}", (high, high))

    label = plot_group(panel, "b_text_18").find(SVG + "text")
    label.set("x", f"{total + 0.5 * POINTS_PER_MM:.6f}")
    label.text = (f"{float(row['total_percent']):.3f}% "
                  f"({float(row['total_GVA_USD2025'])/1e9:.2f} / {float(row['GDP_denominator_USD2025'])/1e9:.2f})")


def position_map_legend(artwork):
    label = plot_group(artwork, "d_a_text_20").find(SVG + "text")
    wrap_svg_text(label, "Built-up gain,", "2022–2025")
    entries = {
        "d_a_patch_29": 0, "d_a_patch_30": 0, "d_a_patch_31": 0,
        "d_a_patch_32": 10, "d_a_patch_33": 10, "d_a_patch_34": 10,
        "d_a_text_18": 0, "d_a_text_19": 0, "d_a_text_20": 0,
        "d_a_text_21": 10, "d_a_text_22": 10, "d_a_text_23": 10,
        "d_a_text_24": 10, "d_a_text_25": 10,
        "d_a_line2d_16": 10, "d_a_line2d_17": 10,
    }
    for identifier, down in entries.items():
        plot_group(artwork, identifier).set("transform", f"translate(-3 {down + 5:g})")


def position_map_windows(artwork):
    """Center the three square map windows and their fixed-size titles."""
    panels = [*(f"d_a_axes_{i}" for i in range(1, 4)), *(f"d_a_text_{i}" for i in range(15, 18))]
    for identifier in panels:
        appended_transform(plot_group(artwork, identifier), "translate(6 0)")


def preserve_vertical_text_scale(text, scale):
    if text.get("x") is not None:
        x, y = float(text.get("x")), float(text.get("y"))
        appended_transform(text, scale_around(x, y, 1, 1 / scale))
    elif "rotate(-90)" in text.get("transform", ""):
        appended_transform(text, f"scale({1 / scale:.12g} 1)")
    else:
        appended_transform(text, f"scale(1 {1 / scale:.12g})")


def compact_lower_plot(artwork, letter):
    """Tighten regional rows to the map baseline while preserving glyph sizes."""
    prefix, marker_ids = ("e_b", (40, 41)) if letter == "e" else ("f_c", (12, 13))
    axes = plot_group(artwork, f"{prefix}_axes_1")
    above_plot = {f"{prefix}_text_{i}" for i in range(1, 5)}
    above_plot.update(f"{prefix}_line2d_{i}" for i in marker_ids)
    header_ids = (13, 17) if letter == "e" else (13, 14, 15)
    column_headers = {f"{prefix}_text_{i}" for i in header_ids}
    region_labels = {f"{prefix}_text_{i}" for i in (6, 7, 8, 10, 11, 12)}
    if letter == "e":
        footer_shifts = {f"{prefix}_text_{i}": 3.9 for i in (14, 15, 16, 18, 19, 20, 21)}
    else:
        footer_shifts = {f"{prefix}_text_{i}": -1.4 for i in (16, 17, 18, 19)}
        footer_shifts.update({f"{prefix}_text_{i}": -6.05 for i in (20, 21, 22, 23)})
    for item in axes:
        identifier = item.get("id")
        if identifier in above_plot:
            continue
        x = -1.5 if identifier in region_labels else 0
        y = -LOWER_PLOT_LIFT_PT + footer_shifts.get(identifier, 0)
        appended_transform(item, f"translate({x:g} {y:g})")
        if identifier in column_headers:
            continue
        scale = LOWER_PLOT_HEIGHT_SCALE
        appended_transform(item, scale_around(0, LOWER_PLOT_TOP_PT, 1, scale))
        for label in item.iter(SVG + "text"):
            preserve_vertical_text_scale(label, scale)
        for marker in item.iter(SVG + "use"):
            x, y = float(marker.get("x")), float(marker.get("y"))
            appended_transform(marker, scale_around(x, y, 1, 1 / scale))


def compact_panel(panel, letter):
    """Move plot anchors inward while retaining native text and symbol shapes."""
    sx = PLOT_WIDTH_SCALE[letter]
    sy = sx if letter == "d" else 1
    artwork = panel.find(SVG + "g")
    wrapper = ET.Element(SVG + "g", {"transform": f"scale({sx:g} {sy:g})"})
    panel.insert(list(panel).index(artwork), wrapper)
    panel.remove(artwork)
    wrapper.append(artwork)
    # The frozen source translates the two right-hand land panels from shared page
    # coordinates back to a panel-local origin. Compaction runs outside that offset.
    heading = {
        "a": "a_text_2", "b": "b_text_2", "d": "d_a_text_14",
        "e": "e_b_text_2", "f": "f_c_text_2",
    }.get(letter)
    heading_text = None
    if heading:
        heading_text = plot_group(artwork, heading).find(SVG + "text")

    # Keep each number and its bold ratio together while moving the whole label.
    ratio_anchors = {}
    if letter == "c":
        for number_id in (7, 9, 12, 14, 17, 19):
            number = plot_group(artwork, f"c_text_{number_id}").find(SVG + "text")
            ratio = plot_group(artwork, f"c_text_{number_id + 1}").find(SVG + "text")
            ratio_anchors[ratio] = float(number.get("x"))
            if number_id in (12, 17):
                # Center the 30.7-ha labels between the adjacent gridlines.
                for node in (number, ratio):
                    appended_transform(node, f"translate({-1.5 / sx:.8g} 0)")

    for node in artwork.iter(SVG + "text"):
        if node is heading_text:
            node.set("transform", f"scale({1 / sx:.12g} {1 / sy:.12g})")
        elif node.get("x") is not None:
            x = ratio_anchors.get(node, float(node.get("x")))
            y = float(node.get("y"))
            appended_transform(node, scale_around(x, y, 1 / sx, 1 / sy))
        elif "rotate(-90)" in node.get("transform", ""):
            appended_transform(node, f"scale({1 / sy:.12g} {1 / sx:.12g})")
        else:
            appended_transform(node, f"scale({1 / sx:.12g} {1 / sy:.12g})")

    if letter == "d":
        position_map_windows(artwork)
        position_map_legend(artwork)
    else:
        # Marker shapes stay native as the axes and their clip paths narrow.
        for marker in artwork.iter(SVG + "use"):
            appended_transform(
                marker,
                scale_around(float(marker.get("x")), float(marker.get("y")), 1 / sx, 1),
            )
    if letter in {"e", "f"}:
        compact_lower_plot(artwork, letter)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="Directory for the figure exports and source record.")
    output = parser.parse_args().out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    ET.register_namespace("", SVG[1:-1])
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    ET.register_namespace("dc", "http://purl.org/dc/elements/1.1/")
    ET.register_namespace("cc", "http://creativecommons.org/ns#")
    ET.register_namespace("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#")

    source_svg = SOURCE / "figure2.svg"
    tree = ET.parse(source_svg)
    root = tree.getroot()
    set_canvas(root, WIDTH_MM, HEIGHT_MM)
    source_record = SOURCE / "SOURCE.json"
    original = json.loads(source_record.read_text())
    labels = []
    for index, letter in enumerate("abcdef"):
        panel = root.find(f"{SVG}g[@id='panel_{letter}']")
        panel_source = original["panels"][letter]
        row = index // 3
        y_mm = 0 if row == 0 else ROW_HEIGHTS_MM[0] + ROW_GAP_MM
        panel_height = ROW_HEIGHTS_MM[row]
        x_mm = (index % 3) * (COLUMN_MM + GAP_MM)
        panel.set("transform", f"translate({x_mm * POINTS_PER_MM} {y_mm * POINTS_PER_MM})")
        panel_source["placement_mm"] = [x_mm, y_mm, COLUMN_MM, panel_height]
        background = panel.find(SVG + "rect")
        background.set("id", f"panel_{letter}_frame")
        background.set("width", str(COLUMN_MM * POINTS_PER_MM))
        background.set("height", str(panel_height * POINTS_PER_MM))
        if letter == "b":
            update_batam_gva(panel)
        if letter == "c":
            fit_land_legend(panel)
        for node in panel.iter(SVG + "text"):
            if "style" in node.attrib:
                node.set("style", STANDARD_FONT.sub(" 7px", node.get("style", "")))
            offset = LABEL_OFFSETS_PT.get(letter, {}).get(node.text)
            if offset is not None:
                transform = node.get("transform")
                anchor = re.match(r"translate\((\S+) ([^)]*)\)(.*)", transform)
                x, y, remainder = anchor.groups()
                node.set("transform", f"translate({x} {float(y) + offset:g}){remainder}")
            if node.get("font-size") == "11":
                node.set("id", f"panel_{letter}_letter")
                labels.append(node.text)
        compact_panel(panel, letter)
    assert labels == list("abcdef")
    assert len(list(root.iter(SVG + "image"))) == 3
    stage_artwork(root, output / "figure2", WIDTH_MM, HEIGHT_MM, 3, render_height=REFERENCE_RENDER_HEIGHT_MM)
    for letter, panel in original["panels"].items():
        width, height = panel["placement_mm"][2:]
        standalone = standalone_svg(root, letter, width, height)
        stage_artwork(standalone, output / f"figure2{letter}", width, height, 3 if letter == "d" else 0)

    source_paths = [source_svg, source_record, RENDERER, Path(__file__), GVA_DATA]
    provenance = {
        **original,
        "figure": 2,
        "status": "current_main_text",
        "version": "main_compact_layout_v3_batam_alignment_20261205",
        "panel_b_revision": "Batam's three supply paths omit stage-unverified phase BPH005-P1 (24 MW) and apply the existing-stock proxy corrections used for Fig. 5. The GDP and financial assumptions are retained.",
        "previous_edition": "paper_figures/archive/main_before_us_typography_20261203/main/figure2",
        "caption_path": "paper_figures/captions/figure2.txt",
        "data_bundle": "paper_figures/source_data/figure2/land_economy_20261128",
        "canvas_mm": [WIDTH_MM, HEIGHT_MM],
        "column_width_mm": COLUMN_MM,
        "column_gap_mm": GAP_MM,
        "row_gap_mm": ROW_GAP_MM,
        "plot_width_scale": PLOT_WIDTH_SCALE,
        "bottom_row_plot_base_mm": LOWER_MAP_BASE_PT / POINTS_PER_MM,
        "bottom_row_quantitative_plot_height_scale": LOWER_PLOT_HEIGHT_SCALE,
        "typography": {"font": "Liberation Sans", "letter_pt": 11, "heading_pt": 8, "standard_pt": 7, "English": "American"},
        "paths_relative_to": "data_center",
        "inputs_sha256": {
            str(path.relative_to(PAPER.parent)): sha256(path.read_bytes()).hexdigest() for path in source_paths
        },
        "export_sha256": {
            path.name: sha256(path.read_bytes()).hexdigest()
            for path in sorted(output.glob("figure2*"))
        },
    }
    (output / "SOURCE.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
