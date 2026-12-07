"""Reproduce the three joint Batam supply paths with the adopted phase inventory."""

import copy
import csv
import importlib
import json
from math import isclose
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[4]
PANEL = ROOT / "paper_figures/source_data/figure3/panel_b_20261103"
LEGACY = ROOT / "sg_johor_agent_pack_v1.1"
NATIVE = LEGACY / "cities/batam/data/batam_resource_closure_20261008"
INTEGRATED = LEGACY / "data/water_energy_integrated_v1"
DELIVERY = LEGACY / "data/water_energy_delivery_v1"
UNVERIFIED_PHASE = "BPH005-P1"
SCENARIOS = ("conservative", "reference", "favorable")
METRICS = ("planned_end_IT_MW", "commissioned_end_IT_MW", "waiting_end_IT_MW",
           "facility_electricity_GWh", "annual_mean_water_MLD")
PHASE_INPUTS = PANEL / "inputs/batam_phase_parameters.csv"
ALIGNED_PHASES = PANEL / "aligned_replay/batam_phase_annual.csv"
DENOMINATORS = PANEL / "PHASE_CAPACITY_DENOMINATORS_2030.csv"


def input_paths():
    """Inputs and model code used for the reruns and comparison checks."""
    return (
        PHASE_INPUTS, ALIGNED_PHASES, DENOMINATORS,
        NATIVE / "scenario_parameters.csv", NATIVE / "annual_phase.csv",
        INTEGRATED / "decisions.json", INTEGRATED / "shared_assets.csv", DELIVERY / "decisions.json",
        *(LEGACY / "src" / name for name in (
            "build_batam_resource_closure_20261008.py", "build_water_energy_evidence.py",
            "build_water_energy_delivery.py", "build_water_energy_integrated.py",
        )),
    )


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def typed(value):
    if value == "":
        return None
    if value in ("True", "False"):
        return value == "True"
    try:
        return json.loads(value)
    except ValueError:
        return value


def compare_rows(computed, published):
    expected = {(row["phase_id"], int(row["year"])): row for row in published}
    actual = {(row["phase_id"], row["year"]): row for row in computed}
    if expected.keys() != actual.keys():
        raise ValueError("Batam replay phase-year keys are inconsistent with the saved trajectories")
    for key, row in actual.items():
        for field in METRICS:
            if not isclose(row[field], float(expected[key][field]), abs_tol=1e-7, rel_tol=0):
                raise ValueError(f"Batam {row['scenario']} replay differs at {key} in {field}")


def replay_joint_supply():
    """Return annual phase rows for the three aligned joint-supply replays."""
    sys.path.insert(0, str(LEGACY / "src"))
    try:
        legacy = importlib.import_module("build_batam_resource_closure_20261008")
    finally:
        sys.path.pop(0)

    old = json.loads((INTEGRATED / "decisions.json").read_text(encoding="utf-8"))
    config = json.loads((DELIVERY / "decisions.json").read_text(encoding="utf-8"))
    all_phases = [{key: typed(value) for key, value in row.items()} for row in read_rows(PHASE_INPUTS)]
    for phase in all_phases:
        for field in ("shared_system", "source_urls"):
            phase[field] = phase[field] or ""
    excluded, = [row for row in all_phases if row["phase_id"] == UNVERIFIED_PHASE]
    if (excluded["project_id"], excluded["capacity_role"], excluded["native_IT_MW"]) != ("BPP005", "baseline", 24):
        raise ValueError("Unexpected stock for the excluded Batam phase")
    kept = [row for row in all_phases if row["phase_id"] != UNVERIFIED_PHASE]

    # Apply the same existing-stock proxy correction as the adopted 15 November replay.
    reference = old["scenarios"][0]
    lf, pue, wue = legacy.parent.coefficients(excluded, 2026., reference, old)
    excluded_mw = excluded["native_IT_MW"]
    adjustments = {"BASE_POWER_BPP005": excluded_mw * pue,
                   "NONGSA_TEMP": excluded_mw * lf * wue * .024 * reference["water_peak"]}
    scenarios = {row["scenario"]: {key: typed(value) for key, value in row.items()}
                 for row in read_rows(NATIVE / "scenario_parameters.csv") if row["scenario"] in SCENARIOS}
    native = [row for row in read_rows(NATIVE / "annual_phase.csv") if row["scenario"] in SCENARIOS]
    aligned_reference = [row for row in read_rows(ALIGNED_PHASES) if row["scenario"] == "reference"]
    denominators = {row["phase_id"]: row for row in read_rows(DENOMINATORS) if row["city"] == "batam"}
    if {row["phase_id"] for row in kept} != denominators.keys():
        raise ValueError("Batam replay inventory differs from the adopted phase denominator")

    rows = []
    for name in SCENARIOS:
        scenario = scenarios[name]
        original = legacy.Model(copy.deepcopy(all_phases), old, config, scenario)
        original_rows, *_ = original.run(scenario, detail=False)
        compare_rows(original_rows, [row for row in native if row["scenario"] == name])

        aligned = legacy.Model(copy.deepcopy(kept), old, config, scenario)
        for asset, delta in adjustments.items():
            proxy = aligned.assets[asset]
            if "BPP005" not in proxy["member_project_ids"].split(";") or proxy["quantity"] < delta:
                raise ValueError(f"Invalid Batam existing-stock adjustment for {asset}")
            proxy["quantity"] -= delta
        aligned.native_water_floor = aligned.qty("NONGSA_TEMP")
        annual, *_ = aligned.run(scenario, detail=False)
        if name == "reference":
            compare_rows(annual, aligned_reference)
        for row in annual:
            if row["year"] != 2030:
                continue
            denominator = denominators[row["phase_id"]]
            if not isclose(row["planned_end_IT_MW"], float(denominator["planned_end_IT_MW"]), abs_tol=1e-7, rel_tol=0):
                raise ValueError(f"Batam {name} planned additions changed at {row['phase_id']}")
            if denominator["capacity_role"] == "baseline" and abs(row["waiting_end_IT_MW"]) > 1e-7:
                raise ValueError(f"Batam {name} has a waiting gap in baseline stock")
        rows.extend(annual)
    return rows


def replay_2030():
    """Return the 2030 rows used by the admission comparison."""
    return [row for row in replay_joint_supply() if row["year"] == 2030]
