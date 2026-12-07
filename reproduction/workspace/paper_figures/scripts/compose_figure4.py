"""Build the current Figure 4 and the electricity interruptions supplement."""

from pathlib import Path
import runpy
import sys


if __name__ == "__main__":
    paper = Path(__file__).resolve().parents[1]
    source = paper / "source_data/figure4/household_services_20261202"
    sys.path.insert(0, str(source))
    runpy.run_path(str(source / "build.py"), run_name="__main__")
