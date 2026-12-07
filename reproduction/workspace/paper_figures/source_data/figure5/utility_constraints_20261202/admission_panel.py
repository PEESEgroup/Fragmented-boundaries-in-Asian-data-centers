"""Draw the 2030 IT admission gaps under joint resource constraints."""

import csv
from math import isclose
from pathlib import Path

from matplotlib.patheffects import withStroke
from build_admission_ranges import RANGE_DATA, SCENARIOS


PLOT_DATA = Path(__file__).with_name("admission_plot_data.csv")
INK, MUTED, GRID = "#273843", "#56646D", "#E1E6E9"
CORE, NONCORE = "#8899A5", "#24668F"
REGIONS = (
    ("SJB", "SJB", 13.0, (
        ("core", "Singapore (core)"),
        ("johor", "Johor"),
        ("batam", "Batam"),
    )),
    ("BMR_EEC", "Bangkok–EEC", 31.0, (
        ("core", "Core"),
        ("noncore", "Non-core"),
    )),
    ("TOKYO_4", "Greater Tokyo", 44.5, (
        ("core", "Core"),
        ("noncore", "Non-core"),
    )),
)


def draw_whisker(ax, left, right, y):
    style = {"colors": INK, "linewidths": 0.65, "zorder": 4,
             "path_effects": [withStroke(linewidth=1.6, foreground="white")]}
    ax.hlines(y, left, right, **style)
    ax.vlines((left, right), y - 0.6, y + 0.6, **style)


def draw_admission(fig, box):
    """Render the joint reference and deterministic supply-scenario range."""
    left, top, width, height = box
    fig_width, fig_height = fig.get_size_inches() * 25.4
    ax = fig.add_axes((left / fig_width, 1 - (top + height) / fig_height,
                       width / fig_width, height / fig_height),
                      xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()

    with PLOT_DATA.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    joint = {(row["system"], row["display_partition"]): row
             for row in rows if row["year"] == "2030" and row["condition"] == "both"}
    assert len(joint) == 7
    with RANGE_DATA.open(encoding="utf-8", newline="") as stream:
        scenarios = {(row["system"], row["display_partition"], row["supply_scenario"]): row
                     for row in csv.DictReader(stream)}

    def text(x, y, value, *, size=7, colour=INK, align="left", weight="normal"):
        ax.text(x, y, value, ha=align, va="center", fontsize=size, color=colour, weight=weight)

    start, end = 22.7, width - 3.0
    baseline = height - 3.8

    def position(share):
        return start + (end - start) * share / 100

    text(1.0, 9.0, "Joint water and power limits", colour=MUTED)
    draw_whisker(ax, width - 29.7, width - 26.2, 9.0)
    text(width - 0.2, 9.0, "Supply-scenario range", colour=MUTED, align="right")
    text(end, 13.0, "Share of planned additions (%)", colour=MUTED, align="right")
    for tick in (0, 50, 100):
        x = position(tick)
        ax.plot((x, x), (16.0, baseline), color=GRID, linewidth=0.55)
        ax.plot((x, x), (baseline, baseline + 0.7), color=MUTED, linewidth=0.55)
        text(x, baseline + 2.1, str(tick), colour=MUTED, align="center")
    ax.plot((start, end), (baseline, baseline), color=MUTED, linewidth=0.55)

    for system, heading, y, partitions in REGIONS:
        text(1.0, y, heading, size=8, weight="bold")
        for index, (partition, label) in enumerate(partitions, start=1):
            row = joint[system, partition]
            ordinate = y + 4.5 * index
            share = float(row["gap_percent_of_future_IT"])
            magnitude = float(row["gap_IT_MW"])
            denominator = float(row["future_planned_IT_MW"])
            assert 0 <= share <= 100 and isclose(share, 100 * magnitude / denominator, abs_tol=1e-8)
            alternatives = {
                name: scenarios[system, partition, name] for name in SCENARIOS
            }
            assert all(isclose(float(case["future_planned_IT_MW"]), denominator, abs_tol=1e-7)
                       for case in alternatives.values())
            shares = {name: float(case["gap_percent_of_future_IT"]) for name, case in alternatives.items()}
            lo, hi = min(shares.values()), max(shares.values())
            assert 0 <= lo <= hi <= 100 and isclose(shares["reference"], share, abs_tol=1e-8)
            colour = CORE if row["zone"] == "core" else NONCORE
            text(1.0, ordinate, label)
            bar_end = position(share)
            if share:
                ax.barh(ordinate, bar_end - start, left=start, height=1.9, color=colour,
                        linewidth=0, zorder=3)
            draw_whisker(ax, position(lo), position(hi), ordinate)
            ax.plot(bar_end, ordinate, marker="o", markersize=2.7, markerfacecolor="white",
                    markeredgecolor=INK, markeredgewidth=0.65, zorder=5)
            if share:
                label_x = bar_end + 0.8 if (system, partition) == ("SJB", "core") else bar_end
                text(label_x, ordinate - 1.9, f"{share:.1f}% · {magnitude:,.1f} MW", align="center")
            else:
                text(start + 0.9, ordinate - 1.9, "0% · 0 MW")
    return ax
