"""Update the Fig. 2b estimates using the adopted Batam joint-supply replay."""

import argparse
import csv
from itertools import product
from pathlib import Path
from statistics import mean
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "figure5/utility_constraints_20261202"))
from batam_admission_replay import replay_joint_supply


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows, line_ending):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0].keys(), lineterminator=line_ending)
        writer.writeheader()
        writer.writerows(rows)


def valuation_grid(gdp):
    capacity = {}
    for row in replay_joint_supply():
        key = row["scenario"], row["year"]
        capacity[key] = capacity.get(key, 0.0) + row["commissioned_end_IT_MW"]

    # Inherit the economic model's 27 financial combinations and averaging rule.
    for pathway in ("conservative", "reference", "favorable"):
        freeze, end_2029, end_2030 = (capacity[pathway, year] for year in (2026, 2029, 2030))
        ready = mean((end_2029, end_2030))
        for share, service, fraction in product((.60, .80, .95), (800_000, 1_200_000, 1_600_000), (.60, .75, .90)):
            coefficient = share * service * fraction
            yield {
                "supply_path": pathway,
                "billable_equivalent_share": share,
                "power_stripped_service_USD2025_per_billed_MW_year": service,
                "value_added_fraction": fraction,
                "freeze2026_ready_MW": freeze,
                "end2029_ready_MW": end_2029,
                "end2030_ready_MW": end_2030,
                "annual_average_ready_MW": ready,
                "all_GVA_USD2025": ready * coefficient,
                "existing_GVA_USD2025": freeze * coefficient,
                "expansion_GVA_USD2025": (ready - freeze) * coefficient,
                "GDP_denominator_USD2025": gdp,
            }


def is_reference_finance(row):
    return (
        row["billable_equivalent_share"],
        row["power_stripped_service_USD2025_per_billed_MW_year"],
        row["value_added_fraction"],
    ) == (.80, 1_200_000, .75)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    output = parser.parse_args().out
    output.mkdir(parents=True, exist_ok=True)

    assumptions_path = HERE / "figure2b_gva_assumptions.csv"
    plot_path = HERE / "figure2b_gva_percent_plot.csv"
    assumptions = read_csv(assumptions_path)
    plotted = read_csv(plot_path)
    batam, = (row for row in assumptions if row["region"] == "SJB" and row["label"] == "Batam")
    batam_plot, = (row for row in plotted if row["region"] == "SJB" and row["label"] == "Batam")
    gdp = float(batam["GDP_denominator_USD2025"])
    grid = list(valuation_grid(gdp))
    reference_finance = [row for row in grid if is_reference_finance(row)]
    central, = (row for row in reference_finance if row["supply_path"] == "reference")
    assert len(grid) == 81 and len(reference_finance) == 3

    batam.update({key: value for key, value in central.items() if key in batam})
    for kind in ("all", "existing", "expansion"):
        amount = f"{kind}_GVA_USD2025"
        batam[f"{kind}_percent_reference_GDP"] = 100 * batam[amount] / gdp
        if kind != "existing":
            batam[f"{kind}_percent_whole_region_GDP"] = 100 * batam[amount] / float(batam["whole_region_GDP_USD2025"])
        for side, bound in (("min", min), ("max", max)):
            joint = bound(row[amount] for row in grid)
            supply = bound(row[amount] for row in reference_finance)
            batam[f"{kind}_joint_{side}_USD2025"] = joint
            batam[f"{kind}_supply_{side}_USD2025"] = supply
            batam[f"{kind}_supply_{side}_percent"] = 100 * supply / gdp
            if kind != "existing":
                batam[f"{kind}_range_{side}_USD2025"] = joint

    sjb = [row for row in assumptions if row["region"] == "SJB"]
    for kind in ("all", "expansion"):
        amount = f"{kind}_GVA_USD2025"
        regional_gva = sum(float(row[amount]) for row in sjb)
        for row in sjb:
            row[f"{kind}_share_of_regional_DC_percent"] = 100 * float(row[amount]) / regional_gva

    for output_prefix, input_prefix in (("total", "all"), ("existing", "existing"), ("new", "expansion")):
        batam_plot[f"{output_prefix}_GVA_USD2025"] = batam[f"{input_prefix}_GVA_USD2025"]
        batam_plot[f"{output_prefix}_percent"] = batam[f"{input_prefix}_percent_reference_GDP"]
    for output_side, input_side in (("low", "min"), ("high", "max")):
        batam_plot[f"supply_{output_side}_percent"] = batam[f"all_supply_{input_side}_percent"]
        batam_plot[f"joint_{output_side}_percent"] = 100 * batam[f"all_joint_{input_side}_USD2025"] / gdp

    assert all(row.keys() == assumptions[0].keys() for row in assumptions)
    write_csv(output / assumptions_path.name, assumptions, "\n")
    write_csv(output / plot_path.name, plotted, "\r\n")
    write_csv(output / "figure2b_batam_gva_scenarios.csv", grid, "\n")


if __name__ == "__main__":
    main()
