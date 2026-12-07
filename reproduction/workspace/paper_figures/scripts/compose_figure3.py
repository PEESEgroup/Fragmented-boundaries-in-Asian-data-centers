"""Build Figure 3 from the frozen fiscal and public programme evidence."""
from pathlib import Path
import runpy


if __name__ == '__main__':
    paper = Path(__file__).resolve().parents[1]
    runpy.run_path(str(paper / 'source_data/figure3/fiscal_programmes_20261130/build.py'), run_name='__main__')
