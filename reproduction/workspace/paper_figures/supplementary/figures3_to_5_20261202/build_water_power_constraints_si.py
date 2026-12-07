"""Export the archived resource-admission and network detail as Supplementary Fig. S2."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import pymupdf


HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parents[1] / "archive/before_figure3_4_swap_20261117/main/figure3"
OUTPUT = HERE / "SI_water_power_constraints.pdf"
MM = 72 / 25.4
SIDE_MARGIN, HEADER_HEIGHT = 2, 16
TITLE = "Supplementary Fig. S2 | Capacity admission scenarios and potential network links"
HEADINGS = {
    "b": ("a", "Conditional IT capacity awaiting admission"),
    "c": ("b", "Potential water-supply links"),
    "d": ("c", "Potential electricity-grid links"),
}
INK = (48 / 255, 65 / 255, 76 / 255)
FONT = "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"


def verified_layer(page, registered, layer, rect):
    path = ARCHIVE / f"figure3{layer}.pdf"
    if sha256(path.read_bytes()).hexdigest() != registered[path.name]:
        raise ValueError(f"Archived artwork hash changed for {path.name}")
    with pymupdf.open(path) as source:
        native = source[0].rect
        assert len(source) == 1 and abs(native.width - rect.width) < 0.01
        assert abs(native.height - rect.height) < 0.01
        page.show_pdf_page(rect, source, 0)


def main():
    provenance = json.loads((ARCHIVE / "SOURCE.json").read_text(encoding="utf-8"))
    registered = {
        Path(record["destination"]).name: record["sha256"]
        for record in provenance["assets"]
        if record["destination"].startswith("main/figure3/")
    }
    width, height = provenance["canvas_mm"]
    locations = provenance["panel_placements_mm"]
    original_top = locations["b"][1]
    _, _, w, h = locations["b"]
    legend_center = (locations["c"][0] + locations["d"][0] + w) / 2
    layers = {layer: locations[layer] for layer in HEADINGS}
    layers["b_axis_label"] = (locations["b"][0], original_top + h + 0.15, w, 3.5)
    layers["cd_legend"] = (legend_center - 90, original_top + h + 0.8, 180, 7.5)

    with pymupdf.open() as document:
        page = document.new_page(
            width=(width + SIDE_MARGIN * 2) * MM,
            height=(height - original_top + HEADER_HEIGHT) * MM,
        )
        page.insert_font(fontname="LBSI", fontfile=FONT)
        page.insert_text((6 * MM, 6 * MM), TITLE, fontname="LBSI", fontsize=11, color=INK)
        for layer, (letter, title) in HEADINGS.items():
            x = SIDE_MARGIN + locations[layer][0]
            page.insert_text((x * MM, 13.2 * MM), letter, fontname="LBSI", fontsize=11, color=INK)
            page.insert_text(((x + 5.5) * MM, 13.2 * MM), title, fontname="LBSI", fontsize=8, color=INK)
        for layer, (x, y, w, h) in layers.items():
            left, top = x + SIDE_MARGIN, y - original_top + HEADER_HEIGHT
            verified_layer(
                page, registered, layer,
                pymupdf.Rect(left * MM, top * MM, (left + w) * MM, (top + h) * MM),
            )
        document.set_metadata({
            "title": "Supplementary Figure S2",
            "subject": "2030 water and power admission scenarios and potential resource links",
            "creator": Path(__file__).name,
        })

        # Check that all visible model labels and values survive the recomposition.
        with pymupdf.open(ARCHIVE / "figure3.pdf") as original:
            expected = Counter(word[4] for word in original[0].get_text(
                "words", clip=pymupdf.Rect(0, original_top * MM, width * MM, height * MM)
            ))
        expected.subtract(HEADINGS.keys())
        observed = Counter(word[4] for word in page.get_text(
            "words", clip=pymupdf.Rect(0, HEADER_HEIGHT * MM, page.rect.width, page.rect.height)
        ))
        assert +expected == observed, (expected - observed, observed - expected)
        assert not page.get_images()
        document.save(OUTPUT, garbage=4, deflate=True, no_new_id=True)


if __name__ == "__main__":
    main()
