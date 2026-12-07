# Analysis and figure replay

The scripts rebuild main Figs. 1–5, the supplementary public-program timeline (Fig. S1), the capacity and network figure (Fig. S2), and the power stress figure (Fig. S3). They start from pinned research inputs, including phase-level capacity outputs, derived fiscal comparison tables, provider baselines, and fixed artwork layers used in the figure layouts. The analysis scripts are browsable under [workspace/](workspace/). The input archive contains the files needed at the workspace paths expected by those scripts.

The valuation script recomputes all 81 scenarios for Batam. For other locations, it retains the released valuation inputs. The admission script replays Batam's joint water and electricity constraints and aggregates the pinned phase outputs for the other four locations. The fiscal figure rebuilds the plotted comparisons from released derived tables. The utility figure recalculates scenario curves, ranges and incremental water and power demand from the staged model inputs. Supplementary Fig. S2 recomposes fixed vector layers, while the separate admission command regenerates the numerical joint-supply results. Supplementary Table S2 takes its six rows from the [pinned electricity interruption CSV](../data/supplementary/SI_electricity_interruptions_data.csv). The Fig. 4 builder also produces the historical interruption graphic as a by-product.

## Environment

The reference analysis used Python 3.10.4 on Ubuntu 20.04. The Fig. 2 and Fig. 4 builders call the system's `/usr/bin/python3` with PyGObject, PyCairo and librsvg. On Ubuntu these libraries are available in `python3-gi`, `python3-cairo`, `python3-gi-cairo` and `gir1.2-rsvg-2.0`. Install `fonts-liberation` and `fonts-liberation2`. The S2 assembler uses `/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf`. The reference Fig. 5 render used Liberation Sans 1.07.4, and font or SVG renderer changes can move labels or change figure bytes. `mutool`, when available, changes the Fig. 1 SVG conversion path.

From this directory, set up scientific Python and the separate style dependencies.

~~~sh
python3.10 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install --no-deps -r requirements-style.txt
~~~

## Prepare a disposable workspace

Run these commands from the directory containing this README. They preserve the relative paths expected by the figure and model scripts.

~~~sh
reproduction_dir="$PWD"
replay_dir="$(mktemp -d)"
cp -R "$reproduction_dir/workspace/." "$replay_dir"
tar -xzf "$reproduction_dir/pinned-inputs.tar.gz" -C "$replay_dir"
cd "$replay_dir"
sha256sum -c "$reproduction_dir/WORKSPACE.sha256"
mkdir -p replay
export MPLBACKEND=Agg
export MPLCONFIGDIR="$replay_dir/.matplotlib"
~~~

## Replay the analyses

~~~sh
python -B paper_figures/source_data/figure2/land_economy_20261128/align_batam_gva.py --out replay/valuation
python -B paper_figures/scripts/compose_figure3.py --out replay/figure3
python -B paper_figures/source_data/figure5/utility_constraints_20261202/build_admission_ranges.py --out replay/admission.csv
python -B paper_figures/scripts/compose_figure5.py --out replay/figure5
~~~

The fiscal and utility commands generate both the plotted CSVs and the figure files. The utility command also renders Supplementary Fig. S3. Run the remaining figure builders from the same temporary directory.

~~~sh
python -B paper_figures/source_data/figure1/main_typography_20261203/build.py --out replay/figure1
python -B paper_figures/source_data/figure2/main_typography_20261203/build.py --out replay/figure2
python -B paper_figures/scripts/compose_figure4.py --out replay/figure4
python -B paper_figures/source_data/figure3/fiscal_programmes_20261130/build_programme_milestones.py --out replay/milestones
python -B paper_figures/supplementary/figures3_to_5_20261202/build_water_power_constraints_si.py
sha256sum -c "$reproduction_dir/OUTPUTS.sha256"
~~~

[OUTPUTS.sha256](OUTPUTS.sha256) checks 15 regenerated fiscal, valuation, admission and utility CSVs and the reconstructed S2 PDF written under the disposable workspace's `paper_figures/supplementary/` tree. All 16 checks passed in a replay using only the bundled workspace files. Main Figs. 1–5 and Supplementary Figs. S1 and S3 matched the frozen reference figure PDFs in page geometry and extracted text. The replay begins after research data collection, inventory reconciliation and upstream source extraction. Original external records and their locators are documented in the paper's Supplementary Note 5.
