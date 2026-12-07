"""Stage the complete Figure 1 at the common manuscript width."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory

import pymupdf


HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[2]
INPUT = HERE.parent
WIDTH_MM = 232
GAP_MM = 4
LEFT_WIDTH_MM = 2 * (WIDTH_MM - GAP_MM) / 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="Directory for the figure exports and source record.")
    output = parser.parse_args().out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    scripts = [PAPER / f"scripts/plot_figure1{panel}.py" for panel in "abcd"]
    inputs = [
        path for path in sorted(INPUT.iterdir())
        if path.is_file() and (path.suffix == ".geojson" or "snapshot" in path.stem
                               or path.name in {"figure1b_basemap_sources.json", "figure1d_operator_mapping.json"})
    ]
    with TemporaryDirectory(prefix="figure1_main_") as work:
        work = Path(work)
        data = work / "data"
        data.mkdir()
        for path in inputs:
            copyfile(path, data / path.name)
        plots = work / "plots"
        env = {
            **os.environ,
            "DC_FIGURE1_DATA": str(data),
            "DC_FIGURE1_OUT": str(plots),
            "DC_FIGURE1_LEFT_WIDTH_MM": str(LEFT_WIDTH_MM),
            "MPLCONFIGDIR": os.environ.get("MPLCONFIGDIR", str(work / "matplotlib")),
        }
        for script in scripts:
            subprocess.run([sys.executable, str(script)], env=env, check=True)
        for suffix in (".pdf", ".svg", ".png", "_preview.png"):
            name = f"figure1abcd{suffix}"
            copyfile(plots / name, output / name)
        panels = {
            letter: json.loads((data / f"figure1{letter}_provenance.json").read_text())
            for letter in "abcd"
        }

    with pymupdf.open(output / "figure1abcd.pdf") as document:
        page = document[0]
        width, height = [round(value * 25.4 / 72, 3) for value in page.rect[2:]]
        assert width == WIDTH_MM
        assert len(document) == 1
    paths = [*inputs, *scripts, Path(__file__), PAPER / "scripts/_figure1_phase_timing.py"]
    provenance = {
        "figure": 1,
        "status": "current_main_text",
        "version": "main_typography_20261203",
        "canvas_mm": [width, height],
        "panels": {label: {"canvas_mm": panel["canvas_mm"]} for label, panel in panels.items()},
        "typography": {"font": "Liberation Sans", "letter_pt": 11, "standard_pt": 7, "English": "American"},
        "paths_relative_to": "data_center",
        "inputs_sha256": {
            str(path.relative_to(PAPER.parent)): sha256(path.read_bytes()).hexdigest() for path in paths
        },
        "export_sha256": {
            path.name: sha256(path.read_bytes()).hexdigest()
            for path in sorted(output.glob("figure1abcd*"))
        },
    }
    (output / "SOURCE.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
