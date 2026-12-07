"""Assemble the household utility, resident report and service panels."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import matplotlib
import pymupdf

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from wide_service_panels import (
    ORIGINAL_POWER_SOURCE, ORIGINAL_WATER_SOURCE, POWER_SIZE, POWER_SOURCE, REGIONS, WATER_SOURCE,
    TOKYO_BENCHMARK_INPUTS, draw_power, draw_water,
)


HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[2]
PROJECT = PAPER.parent
SI = PAPER / "supplementary/figures3_to_5_20261202"
BACKGROUND = PAPER / "context/figures3_to_5_20261202"
POWER_FIGURE = SI / "SI_electricity_interruptions.pdf"
POWER_CAPTION = SI / "SI_electricity_interruptions_caption.txt"
POWER_BACKGROUND = BACKGROUND / "Fig4_electricity_interruptions.md"
CHIBA_BACKGROUND = BACKGROUND / "Fig4_Chiba_complaints_comparability.md"
POWER_LABEL, POWER_TITLE = "S1", "Electricity interruptions"
ORIGINAL = HERE / "inputs"
STEM = ORIGINAL / "figure3_public_benefits_draft"
ARCHIVED_FIG3 = PAPER / "archive/figure3_before_fiscal_programmes_20261130/main/figure3"
ORIGINAL_ARTWORK = PAPER / "candidates/figure3_public_benefits_draft_20261128"
CANDIDATE = PAPER / "candidates/figures3_to_5_reorganization_20261129/figure4"
POINTS_PER_MM = 72 / 25.4
SVG = "{http://www.w3.org/2000/svg}"
CHARGES_WIDTH, REPORTS_WIDTH, COMPLAINTS_WIDTH, PANEL_HEIGHT = 74, 65, 66, 94
MARGIN_X, MARGIN_Y, GUTTER = 2, 1.5, 2.5
SECOND_LEFT = MARGIN_X + CHARGES_WIDTH + GUTTER
RIGHT_LEFT = SECOND_LEFT + REPORTS_WIDTH + GUTTER
WIDTH, HEIGHT = RIGHT_LEFT + COMPLAINTS_WIDTH + MARGIN_X, PANEL_HEIGHT + 2 * MARGIN_Y
PANELS = {
    "a": ("d", "Mean household utility charges", (MARGIN_X, MARGIN_Y, CHARGES_WIDTH, PANEL_HEIGHT)),
    "b": ("e", "Resident concerns and disruptions", (SECOND_LEFT, MARGIN_Y, REPORTS_WIDTH, PANEL_HEIGHT)),
    "c": ("f", "Water complaints by area", (RIGHT_LEFT, MARGIN_Y, COMPLAINTS_WIDTH, PANEL_HEIGHT)),
}
TITLE = "Household utility conditions in data center host regions"
SVG_RENDERER = PAPER / "scripts/render_figure_svg.py"


def legacy_placement(panel, placements):
    old, _, (left, top, width, height) = PANELS[panel]
    _, _, native_width, native_height = placements[old]
    assert native_width <= width and native_height == height
    return left + (width - native_width) / 2, top, native_width, native_height


def render_service_panels(directory):
    rc = {"font.family": "Liberation Sans", "font.size": 7, "text.color": "#273843",
          "pdf.fonttype": 42, "svg.fonttype": "none", "savefig.bbox": None}
    sources = {}
    details = {}
    _, water_title, (_, _, water_width, water_height) = PANELS["c"]
    panels = (("c", water_title, (water_width, water_height), draw_water),
              (POWER_LABEL, POWER_TITLE, POWER_SIZE, draw_power))
    for panel, title, (width, height), draw in panels:
        with plt.rc_context({**rc, "svg.hashsalt": f"fig4-service-{panel}"}):
            fig = plt.figure(figsize=(width / 25.4, height / 25.4))
            details[panel] = draw(fig)
            fig.text(1.6 / width, 1 - 4.5 / height, panel, va="center",
                     fontsize=11, fontweight="bold", color="black")
            fig.text(7.5 / width, 1 - 4.7 / height, title, va="center",
                     fontsize=8, fontweight="bold")
            stem = directory / panel
            fig.savefig(stem.with_suffix(".svg" if panel == "c" else ".pdf"), facecolor="white")
            plt.close(fig)
        sources[panel] = stem
    return sources, details


def render_publication_exports(output_dir):
    pdf = output_dir / "figure4.pdf"
    subprocess.run(
        ["/usr/bin/python3", str(SVG_RENDERER), str(pdf.with_suffix(".svg")), str(pdf),
         str(WIDTH), str(HEIGHT), "--title", TITLE], check=True,
    )
    with pymupdf.open(pdf) as output:
        page = output[0]
        assert not page.get_images()
        panels_text = page.get_text()
        assert all(title in panels_text for _, title, _ in PANELS.values())
        page.get_pixmap(dpi=210, alpha=False).save(output_dir / "figure4_preview.png")
        page.get_pixmap(dpi=600, alpha=False).save(output_dir / "figure4.png")


def service_svg_group(stem, label):
    native = ET.parse(stem.with_suffix(".svg")).getroot()
    ids = {item.get("id"): f"wide_{label}_{item.get('id')}"
           for item in native.iter() if item.get("id")}
    for item in native.iter():
        for key, value in item.attrib.items():
            if key == "id":
                item.set(key, ids[value])
            elif value.startswith("#") and value[1:] in ids:
                item.set(key, f"#{ids[value[1:]]}")
            elif "url(#" in value:
                item.set(key, re.sub(r"url\(#([^)]*)\)", lambda match: f"url(#{ids[match[1]]})", value))
    group = ET.Element(SVG + "g")
    group.extend(item for item in native if item.tag != SVG + "metadata")
    return group


def assemble_svg(output_dir, placements, service_panels):
    ET.register_namespace("", SVG[1:-1])
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    original = ET.parse(STEM.with_suffix(".svg")).getroot()
    root = ET.Element(SVG + "svg", {"width": f"{WIDTH}mm", "height": f"{HEIGHT}mm",
                                     "viewBox": f"0 0 {WIDTH * POINTS_PER_MM} {HEIGHT * POINTS_PER_MM}"})
    ET.SubElement(root, SVG + "rect", {"width": "100%", "height": "100%", "fill": "white"})
    for letter, (old, title, (x, y, _, _)) in PANELS.items():
        if letter in service_panels:
            group = service_svg_group(service_panels[letter], letter)
        else:
            x, y, _, _ = legacy_placement(letter, placements)
            group = original.find(f"./{SVG}g[@id='panel_{old}']")
            label, = [item for item in group.iter(SVG + "text") if item.text == old]
            label.text = letter
        assert any(item.text == title for item in group.iter(SVG + "text"))
        headings = (title, *REGIONS) if letter == "c" else (title,)
        for item in group.iter(SVG + "text"):
            if item.text == letter:
                size = 11
            elif item.text in headings:
                size = 8
            else:
                size = 7
            item.set("style", re.sub(r"font-size:\s*[\d.]+px", f"font-size: {size}px", item.get("style", "")))
            if letter == "b" and (item.text or "").startswith("n="):
                item.set("x", str(float(item.get("x")) + 1.6 * POINTS_PER_MM))
            if letter == "a" and (item.text or "").endswith("%†"):
                x_pos = float(item.get("x"))
                if item.get("style").endswith("fill: #b9490d"):
                    item.set("x", str(x_pos - 0.3 * POINTS_PER_MM))
                    item.set("y", str(float(item.get("y")) - 1.15 * POINTS_PER_MM))
        group.set("id", f"panel_{letter}")
        group.set("transform", f"translate({x * POINTS_PER_MM} {y * POINTS_PER_MM})")
        root.append(group)

    identifiers = [item.get("id") for item in root.iter() if item.get("id")]
    assert len(identifiers) == len(set(identifiers))
    assert not list(root.iter(SVG + "image"))
    ET.ElementTree(root).write(output_dir / "figure4.svg", encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="Write rebuild outputs to this directory.")
    output = parser.parse_args().out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    provenance_path = ORIGINAL / "legacy_figure3_artwork_source.json"
    prior_provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    placements = prior_provenance["placements_mm"]
    with TemporaryDirectory(prefix="figure4_service_") as directory:
        service_panels, details = render_service_panels(Path(directory))
        water_panel = {"c": service_panels["c"]}
        assemble_svg(output, placements, water_panel)
        render_publication_exports(output)
        copyfile(service_panels[POWER_LABEL].with_suffix(".pdf"), output / POWER_FIGURE.name)

    source_data = {
        "a": [ORIGINAL / name for name in (
            "figure3d_period_means.csv",
            "figure3d_display_means.csv",
            "figure3d_endpoint_differences.csv",
        )],
        "b": [ORIGINAL / "figure3e_compact_points.csv"],
        "c": [WATER_SOURCE, TOKYO_BENCHMARK_INPUTS],
    }
    source_paths = {
        Path(__file__), STEM.with_suffix(".pdf"), STEM.with_suffix(".svg"), provenance_path,
        ORIGINAL / "service_panels.py", HERE / "wide_service_panels.py", HERE / "CAPTION.txt", SVG_RENDERER,
        ORIGINAL_WATER_SOURCE, ORIGINAL_POWER_SOURCE, POWER_SOURCE,
        *(path for sources in source_data.values() for path in sources),
    }
    archived_inputs = {
        **{path: ARCHIVED_FIG3 / path.name for panel in ("a", "b") for path in source_data[panel]},
        WATER_SOURCE: CANDIDATE / WATER_SOURCE.name,
        POWER_SOURCE: CANDIDATE.parent / "SI" / POWER_SOURCE.name,
        STEM.with_suffix(".pdf"): ORIGINAL_ARTWORK / STEM.with_suffix(".pdf").name,
        STEM.with_suffix(".svg"): ORIGINAL_ARTWORK / STEM.with_suffix(".svg").name,
        provenance_path: ORIGINAL_ARTWORK / "SOURCE.json",
        ORIGINAL / "service_panels.py": ORIGINAL_ARTWORK / "service_panels.py",
    }
    provenance = {
        "status": "current_main_text",
        "figure": 4,
        "title": TITLE,
        "version": "household_services_20261202",
        "canvas_mm": [WIDTH, HEIGHT],
        "paths_relative_to": "data_center",
        "candidate_bundle": str(CANDIDATE.relative_to(PROJECT)),
        "source_figure": str(STEM.relative_to(PROJECT)),
        "data_bundle": str(HERE.relative_to(PROJECT)),
        "build_script": "paper_figures/scripts/compose_figure4.py",
        "caption_path": "paper_figures/captions/figure4.txt",
        "previous_edition": "paper_figures/archive/main_before_us_typography_20261203/main/figure4",
        "panels": {new: {"previous_panel": old, "heading": title,
                         "placement_mm": box, "data": [str(path.relative_to(PROJECT)) for path in source_data[new]]}
                   for new, (old, title, box) in PANELS.items()},
        "supplementary_figure": {
            "label": POWER_LABEL,
            "heading": POWER_TITLE,
            "previous_panel": "d",
            "canvas_mm": POWER_SIZE,
            "figure": str(POWER_FIGURE.relative_to(PROJECT)),
            "caption": str(POWER_CAPTION.relative_to(PROJECT)),
            "background": str(POWER_BACKGROUND.relative_to(PROJECT)),
            "data": str((SI / POWER_SOURCE.name).relative_to(PROJECT)),
            **details[POWER_LABEL],
        },
        "prior_source_paths": {str(path.relative_to(PROJECT)): str(original.relative_to(PROJECT))
                               for path, original in sorted(archived_inputs.items())},
        "inputs_sha256": {str(path.relative_to(PROJECT)): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in sorted(source_paths)},
        "approved_exports_sha256": {str(path.relative_to(PROJECT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                    for path in sorted((HERE / "exports").glob("figure4*"))},
    }
    provenance["panels"]["b"]["native_artwork_mm"] = legacy_placement("b", placements)
    provenance["panels"]["c"].update(details["c"])
    provenance["panels"]["c"]["chiba_background"] = str(CHIBA_BACKGROUND.relative_to(PROJECT))
    (output / "SOURCE.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")


if __name__ == "__main__":
    main()
