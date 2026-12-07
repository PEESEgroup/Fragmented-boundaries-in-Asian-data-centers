"""Build the paired supply-shock scenarios and proposed Fig. 5e,f."""

import csv
import math
from dataclasses import dataclass
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator


OUT = Path(__file__).resolve().parent
WATER_SOURCE = (
    OUT.parents[3] / "source_data/figure5/complete_20261101"
    / "data/ef_greater_jb_thresholds.csv"
)


@dataclass(frozen=True)
class Case:
    name: str
    date: str
    capacity: float
    baseline: float
    expansion: float
    unit: str
    shock_unit: str
    example: float

    def loss(self, shock):
        return self.capacity * shock / 100 if self.shock_unit == "%" else shock

    @property
    def baseline_failure_threshold(self):
        margin = self.capacity - self.baseline
        return margin * 100 / self.capacity if self.shock_unit == "%" else margin

    def scenario(self, shock, interruptible_fraction, residential_first=False):
        available = self.capacity - self.loss(shock)
        if available < self.baseline and not math.isclose(available, self.baseline):
            raise ValueError("Shock is outside the baseline-served comparison window")
        gross_shortage = max(0.0, self.baseline + self.expansion - available)
        curtailed = min(self.expansion * interruptible_fraction, gross_shortage)
        remaining_demand = self.baseline + self.expansion - curtailed
        shortfall = max(0.0, remaining_demand - available)
        # With enough supply for all baseline demand, household demand can be
        # served in full under residential-first and unconstrained delivery.
        household_unserved_pct = 0.0 if residential_first else shortfall / remaining_demand * 100
        return available, curtailed, shortfall, household_unserved_pct


def cases_from_sources():
    with WATER_SOURCE.open(newline="") as handle:
        water_rows = [
            row for row in csv.DictReader(handle)
            if row["beta"] == "1.0" and row["eta"] == "1.0"
            and row["nonDC_extra_fraction"] == "0.0"
        ]
    base, added = water_rows
    assert base["display_demand_scenario"] == "Baseline"
    assert added["display_demand_scenario"] == "+DC demand"
    water = Case(
        "Greater Johor Bahru", "Jan-Jul 2025", float(base["design_capacity_MLD"]),
        float(base["baseline_production_proxy_MLD"]), float(added["extra_dc_MLD"]),
        "ML/day", "%", 10.0,
    )
    power = Case("Batam–Bintan", "Mar 2026", 880.8, 761.0, 75.0, "MW", "MW", 50.0)
    october = Case("Batam–Bintan", "Oct 2026", 930.0, 780.0, 75.0, "MW", "MW", 50.0)
    return water, power, october


def scenario_rows(case, shocks):
    for shock in shocks:
        for label, fraction, priority in [
            ("no_expansion", 0.0, False),
            ("proportional_no_dc_reduction", 0.0, False),
            ("proportional_50pct_dc_reducible", 0.5, False),
            ("proportional_100pct_dc_reducible", 1.0, False),
            ("ideal_residential_priority", 0.0, True),
        ]:
            available = case.capacity - case.loss(shock)
            curtailed = shortfall = residential = 0.0
            if label != "no_expansion":
                available, curtailed, shortfall, residential = case.scenario(shock, fraction, priority)
            yield {
                "case": case.name, "capacity_reference": case.date, "flow_unit": case.unit,
                "capacity": case.capacity, "baseline_demand": case.baseline,
                "incremental_dc_demand": 0.0 if label == "no_expansion" else case.expansion,
                "shock_value": round(shock, 10), "shock_unit": case.shock_unit, "rule": label,
                "supply_available": round(available, 8),
                "dc_reduced_before_allocation": round(curtailed, 8),
                "system_shortfall_before_allocation": round(shortfall, 8),
                "resident_unserved_demand_pct": round(residential, 8),
            }


def write_csv(name, rows):
    rows = list(rows)
    with (OUT / name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def shock_grid(case):
    limit = case.baseline_failure_threshold
    return sorted({limit * step / 200 for step in range(201)} | {case.example})


def draw(water, power):
    plt.rcParams.update({
        "font.family": "Liberation Sans", "font.size": 7, "axes.linewidth": 0.5,
        "axes.labelpad": 3, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
        "xtick.major.width": 0.5, "ytick.major.width": 0.5,
        "pdf.fonttype": 42, "svg.fonttype": "none",
    })
    no_cut = "#28668F"
    half_cut = "#B86D1E"
    zero = "#737373"
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(180 / 25.4, 66 / 25.4))
    fig.subplots_adjust(left=0.095, right=0.983, top=0.84, bottom=0.31, wspace=0.28)
    specs = [
        (water, "e", "Residential water, Greater Johor Bahru", "Treated-water supply loss (%)"),
        (power, "f", "Residential electricity, Batam–Bintan", "Coincident loss of available supply (MW)"),
    ]
    for ax, (case, letter, title, xlabel) in zip(axes, specs):
        shocks = shock_grid(case)
        ax.text(-0.135, 1.08, letter, transform=ax.transAxes, fontsize=11, weight="bold")
        ax.text(0, 1.08, title, transform=ax.transAxes, fontsize=8, weight="bold")
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_axisbelow(True)
        ax.yaxis.grid(True, lw=0.45, color="#e3e3e3")
        ax.axhline(0, c=zero, ls=(0, (2, 2)), lw=1.15, zorder=5)
        ax.axvline(case.example, c="#b1b1b1", lw=0.7, ls=(0, (2, 2)), zorder=1)
        for fraction, color, style in [(0.0, no_cut, "-"), (0.5, half_cut, "--")]:
            y = [case.scenario(shock, fraction)[-1] for shock in shocks]
            ax.plot(shocks, y, color=color, ls=style, lw=1.5, zorder=3)
            value = case.scenario(case.example, fraction)[-1]
            ax.plot(case.example, value, marker="o", color=color, ms=3, ls="none", zorder=6)
        value = case.scenario(case.example, 0)[-1]
        ax.annotate(f"{value:.2f}%", (case.example, value), xytext=(-5, 13),
                    textcoords="offset points", color=no_cut, ha="right",
                    arrowprops={"arrowstyle": "-", "lw": 0.55, "color": no_cut})
        ax.set(xlim=(0, case.baseline_failure_threshold), ylim=(-0.34, 9.35), xlabel=xlabel)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
        ax.set_yticks([0, 2, 4, 6, 8])
    axes[0].set_ylabel("Household demand unserved (%)")
    labels = [
        Line2D([0], [0], color=no_cut, lw=1.5, label="Proportional cuts, 0% of added DC load reducible"),
        Line2D([0], [0], color=half_cut, lw=1.5, ls="--", label="Proportional cuts, 50% reducible"),
        Line2D([0], [0], color=zero, lw=1.15, ls=(0, (2, 2)),
               label="No expansion, ideal household priority, or 100% reducible"),
    ]
    fig.legend(handles=labels, loc="lower center", bbox_to_anchor=(0.5, 0.015),
               ncol=2, frameon=False, fontsize=7, columnspacing=1.6, handlelength=2.3)
    for ext in ("pdf", "svg", "png"):
        fig.savefig(OUT / f"figure5ef_resident_reliability.{ext}", dpi=600)
    plt.close(fig)


def main():
    water, power, october = cases_from_sources()
    assert math.isclose(water.scenario(10, 0)[2], 22.387601235551006)
    assert math.isclose(power.scenario(50, 0)[2], 5.2)
    assert october.scenario(50, 0)[2] == 0
    for case in (water, power, october):
        for shock in shock_grid(case):
            assert case.scenario(shock, 1)[-1] < 1e-9
            assert case.scenario(shock, 0, residential_first=True)[-1] == 0
            assert case.scenario(shock, 0)[-1] >= case.scenario(shock, 0.5)[-1]
    rows = [row for case in (water, power) for row in scenario_rows(case, shock_grid(case))]
    write_csv("plot_data.csv", rows)
    rows = [row for case in (water, power, october) for row in scenario_rows(case, [case.example])]
    write_csv("worked_examples.csv", rows)
    draw(water, power)


if __name__ == "__main__":
    main()
