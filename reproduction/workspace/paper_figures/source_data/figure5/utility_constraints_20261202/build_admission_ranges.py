"""Aggregate the 2030 joint-supply scenarios for the Fig. 5b whiskers."""

import argparse
import csv
from collections import defaultdict
from math import isclose
from pathlib import Path

from batam_admission_replay import SCENARIOS, input_paths as batam_inputs, replay_2030


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FROZEN = ROOT / "paper_figures/source_data/figure3/panel_b_20261103"
DENOMINATORS = FROZEN / "PHASE_CAPACITY_DENOMINATORS_2030.csv"
REFERENCE = HERE / "admission_plot_data.csv"
RANGE_DATA = HERE / "admission_supply_scenarios.csv"
CITIES = ROOT / "sg_johor_agent_pack_v1.1/cities"
SOURCES = {
    "singapore": ROOT / "nc_water_energy_main_figure_20261016/data/model_refresh/singapore/annual_phase.csv",
    "johor": CITIES / "johor/data/resource_delivery_20261008/annual_phase.csv",
    "batam": HERE / "batam_admission_replay.py",
    "bangkok": CITIES / "bangkok/data/resource_delivery_20261008/annual_phase.csv",
    "tokyo": CITIES / "tokyo/data/resource_delivery_admitted_20261010/annual_phase.csv",
}


def input_paths():
    return (Path(__file__).resolve(), DENOMINATORS, REFERENCE, *SOURCES.values(), *batam_inputs())


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def summarize():
    phases = defaultdict(dict)
    for phase in read_rows(DENOMINATORS):
        phases[phase["city"]][phase["phase_id"]] = phase

    records = []
    for city, source in SOURCES.items():
        rows = replay_2030() if city == "batam" else read_rows(source)
        cases = {scenario: {} for scenario in SCENARIOS}
        for row in rows:
            if int(row["year"]) == 2030 and row["scenario"] in cases:
                case = cases[row["scenario"]]
                if row["phase_id"] in case:
                    raise ValueError(f"Duplicate phase in {city} {row['scenario']}: {row['phase_id']}")
                case[row["phase_id"]] = row

        for scenario, trajectory in cases.items():
            if trajectory.keys() != phases[city].keys():
                raise ValueError(f"{city} {scenario} uses a different phase inventory")
            totals = defaultdict(lambda: {"phase_count": 0, "future_planned_IT_MW": 0., "gap_IT_MW": 0.})
            for phase_id, phase in phases[city].items():
                row = trajectory[phase_id]
                planned = float(row["planned_end_IT_MW"])
                admitted = float(row["commissioned_end_IT_MW"])
                gap = float(row["waiting_end_IT_MW"])
                if (row["project_id"] != phase["project_id"]
                        or not isclose(planned, float(phase["planned_end_IT_MW"]), abs_tol=1e-7, rel_tol=0)
                        or not isclose(gap, planned - admitted, abs_tol=1e-7, rel_tol=0)):
                    raise ValueError(f"Inconsistent plan or gap for {city} {scenario}, phase {phase_id}")
                if phase["capacity_role"] == "baseline" and abs(gap) > 1e-7:
                    raise ValueError(f"{city} {scenario} baseline stock has a waiting gap at {phase_id}")
                system, zone = phase["system"], phase["zone"]
                partition = city if system == "SJB" and zone == "noncore" else zone
                total = totals[system, partition]
                total["phase_count"] += 1
                total["future_planned_IT_MW"] += float(phase["future_planned_IT_MW"])
                total["gap_IT_MW"] += gap

            for (system, partition), total in totals.items():
                share = 100 * total["gap_IT_MW"] / total["future_planned_IT_MW"]
                records.append({"system": system, "display_partition": partition, "city": city,
                                "year": 2030, "supply_scenario": scenario, **total,
                                "gap_percent_of_future_IT": share, "source": str(source.relative_to(ROOT))})

    adopted = {(row["system"], row["display_partition"]): row for row in read_rows(REFERENCE)
               if row["year"] == "2030" and row["condition"] == "both"}
    for scenario in SCENARIOS:
        comparisons = {(row["system"], row["display_partition"]): row for row in records
                       if row["supply_scenario"] == scenario}
        if comparisons.keys() != adopted.keys():
            raise ValueError(f"{scenario} partitions differ from panel b")
        for key, row in comparisons.items():
            fields = ("future_planned_IT_MW", "gap_IT_MW") if scenario == "reference" else ("future_planned_IT_MW",)
            for field in fields:
                if not isclose(row[field], float(adopted[key][field]), abs_tol=1e-7, rel_tol=0):
                    raise ValueError(f"{scenario} {key} does not match the adopted {field}")
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=RANGE_DATA, help="Path to the recomputed scenario CSV.")
    output = parser.parse_args().out
    data = summarize()
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
