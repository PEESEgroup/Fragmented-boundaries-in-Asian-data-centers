"""Build the combined water, power and household-service Figure 5."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from math import isclose
from pathlib import Path

import matplotlib
import numpy as np
import pymupdf

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from admission_panel import draw_admission
from batam_admission_replay import replay_joint_supply
from build_admission_ranges import RANGE_DATA, SCENARIOS, SOURCES, read_rows, input_paths as admission_range_inputs
from map_panel import draw_map, input_paths as map_input_paths
from resident_reliability import build as reliability


HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[2]
PROJECT = PAPER.parent
WORKED = HERE / "resident_reliability/worked_examples.csv"
REGIONAL = HERE / "resident_reliability/regional_extension.csv"
TOKYO_PHASES = PAPER / "source_data/figure3/panel_b_20261103/inputs/tokyo_annual_phase.csv"
BANGKOK_PHASES = TOKYO_PHASES.with_name("bangkok_annual_phase.csv")
BATAM_PHASES = TOKYO_PHASES.parents[1] / "aligned_replay/batam_phase_annual.csv"
JOHOR_PHASES = TOKYO_PHASES.with_name("johor_annual_phase.csv")
SINGAPORE_ANNUAL = TOKYO_PHASES.with_name("singapore_annual_region.csv")
ADMIN_DEMAND = BATAM_PHASES.with_name("panel_a_demand_administrative_annual.csv")
WATER_PROVIDER_PHASES = PAPER / "source_data/figure3/panel_c_20261103/SERVICE_CAPACITY_PHASE_CROSSWALK.csv"
WATER_PRESSURE_BASELINES = HERE / "water_pressure_baselines.csv"
POWER_PRESSURE_BASELINES = HERE / "power_pressure_baselines.csv"
POWER_STRESS_BASELINES = HERE / "power_stress_baselines.csv"
ADMISSION_DATA = HERE / "admission_plot_data.csv"
ADMISSION_SOURCE = PAPER / "source_data/figure3/panel_b_20261103/PLOT_DATA_2030.csv"
CANDIDATE = PAPER / "candidates/figures3_to_5_reorganization_20261129/figure5"
PREVIOUS = PAPER / "archive/figure5_before_resident_service_relayout_20261202/figure5"
SI = PAPER / "supplementary/figures3_to_5_20261202"
SUPPLEMENT = SI / "SI_water_power_constraints.pdf"
POWER_STRESS_SUPPLEMENT = SI / "SI_power_supply_stress.pdf"
WIDTH, HEIGHT = 210, 113.5
MARGIN_X, GUTTER = 2, 2.5
LOWER_TOP, LOWER_HEIGHT = 52, 59
ADMISSION_WIDTH, WATER_CURVE_WIDTH, PRESSURE_WIDTH = 62, 50.5, 43
WATER_LEFT = MARGIN_X + ADMISSION_WIDTH + GUTTER
WATER_WIDTH = WATER_CURVE_WIDTH + GUTTER + PRESSURE_WIDTH
POWER_LEFT = WATER_LEFT + WATER_WIDTH + GUTTER
TITLE = "Water and power constraints on data center expansion and household service"
POWER_STRESS_TITLE = "Supplementary Fig. S3 | Household power shortfall"
PANELS = {
    "a": ("Water and power supply interfaces", (MARGIN_X, 1.5, WIDTH - 2 * MARGIN_X, 47.5)),
    "b": ("2030 capacity admission gap", (MARGIN_X, LOWER_TOP, ADMISSION_WIDTH, LOWER_HEIGHT)),
    "c": ("Household water shortfall", (WATER_LEFT, LOWER_TOP, WATER_WIDTH, LOWER_HEIGHT)),
    "d": ("Power pressure", (POWER_LEFT, LOWER_TOP, PRESSURE_WIDTH, LOWER_HEIGHT)),
}
INK, MUTED, GRID = "#273843", "#56646D", "#E1E6E9"
BLUE, OCHRE, GREY = "#24668F", "#B86D1E", "#777777"
PURPLE, TEAL = "#765492", "#237D70"
RULES = {
    "no_expansion": ("No DC expansion", GREY),
    "proportional_no_dc_reduction": ("Expansion, proportional cuts", BLUE),
    "proportional_50pct_dc_reducible": ("Expansion, up to 50% DC cut", OCHRE),
    "ideal_residential_priority": ("Expansion, residents first", GREY),
}
CHIBA = "Chiba Prefectural Waterworks"
BANGKOK = "Bangkok fringe (MWA)"
BATAM = "Batam SPAM"
GREATER_JOHOR = "Greater Johor Bahru"
BANGKOK_FRINGE = {"Nonthaburi", "Samut Prakan"}
GREATER_JOHOR_DISTRICTS = {"Johor Bahru", "Kulai"}
PROVIDER_CASES = {
    CHIBA: ("tokyo", {"CHIBA_PREF", "CHIBA_PREF_WW"}, TOKYO_PHASES, "chiba_expansion_projects.csv"),
    BANGKOK: ("bangkok", {"MWA"}, BANGKOK_PHASES, "bangkok_expansion_projects.csv"),
    BATAM: ("batam", {"BATAM"}, BATAM_PHASES, "batam_expansion_projects.csv"),
}
MWA_PLANT_CAPACITY = {"Bang Khen": 4200, "Mahasawat": 1600, "Sam Sen": 420, "Thonburi": 100}
MWA_FY2024_PRODUCTION_ML, MWA_FY2024_DAYS = 2_038_100, 366
MWA_REPORT = "https://www.mwa.co.th/wp-content/uploads/2025/07/AR-MWA_EN-2024.pdf"
BATAM_REFERENCE = "Sep 2026"
BATAM_SUPPLY_LPS, BATAM_DEMAND_LPS = 3780, 3700
BATAM_REPORT = "https://bpbatam.go.id/pantau-ketat-kondisi-waduk-nongsa-bp-batam-siapkan-langkah-antisipatif/"
REFERENCE_SHOCK = 10.0
MAX_SUPPLY_LOSS = 25
MAX_UNSERVED_DEMAND = 35
WATER_LOCATIONS = {
    (GREATER_JOHOR, None): (GREATER_JOHOR, BLUE),
    (CHIBA, None): ("Chiba Waterworks", PURPLE),
    (BANGKOK, None): ("Bangkok fringe", OCHRE),
    (BATAM, None): ("Batam SPAM", TEAL),
}
POWER_STYLES = {
    GREATER_JOHOR: (GREATER_JOHOR, BLUE),
    "Chiba": ("Chiba · Tokyo grid", PURPLE),
    "Bangkok fringe": ("Bangkok fringe", OCHRE),
    "Batam": ("Batam · PLN grid", TEAL),
}
POWER_LOAD_PORTFOLIOS = {
    GREATER_JOHOR: ("johor", None, JOHOR_PHASES, GREATER_JOHOR_DISTRICTS),
    "Chiba": (*PROVIDER_CASES[CHIBA][:3], None),
    "Bangkok fringe": (*PROVIDER_CASES[BANGKOK][:3], BANGKOK_FRINGE),
    "Batam": (*PROVIDER_CASES[BATAM][:3], None),
}
PROPORTIONAL_CURTAILMENT = {
    "no_expansion": 0.0,
    "proportional_no_dc_reduction": 0.0,
    "proportional_50pct_dc_reducible": 0.5,
}
WATER_PRESSURE_PAIRS = (
    ("SJB · Johor", "Singapore", "Greater Johor Bahru"),
    ("SJB · Batam", "Singapore", BATAM),
    ("Bangkok (MWA)", "Bangkok core", "Bangkok fringe"),
    ("Greater Tokyo", "Tokyo 23 wards", CHIBA),
)
POWER_PRESSURE_PAIRS = (
    ("SJB · Johor", "Singapore", "Greater Johor Bahru"),
    ("SJB · Batam", "Singapore", "Batam"),
    ("Bangkok (MEA)", "Bangkok core", "Bangkok fringe"),
    ("Greater Tokyo", "Tokyo 23 wards", "Chiba"),
)
PRESSURE_GEOGRAPHIES = {
    "Singapore": ("singapore", None, None),
    GREATER_JOHOR: ("johor", GREATER_JOHOR_DISTRICTS, None),
    BATAM: ("batam", None, None),
    "Batam": ("batam", {"Batam"}, None),
    "Bangkok core": ("bangkok", {"Bangkok"}, None),
    "Bangkok fringe": ("bangkok", BANGKOK_FRINGE, None),
    "Tokyo 23 wards": ("tokyo", None, "core"),
    CHIBA: ("tokyo", None, None),
    "Chiba": ("tokyo", {"Chiba"}, None),
}
WATER_PRESSURE_PROVIDERS = {
    BATAM: PROVIDER_CASES[BATAM][1],
    "Bangkok core": {"MWA"},
    "Bangkok fringe": PROVIDER_CASES[BANGKOK][1],
    "Tokyo 23 wards": {"TOKYO"},
    CHIBA: PROVIDER_CASES[CHIBA][1],
}
COMPARISONS = {
    "c": (("Greater Johor Bahru", "Jan-Jul 2025"), (CHIBA, "FY2025"), (BANGKOK, "FY2024"),
          (BATAM, BATAM_REFERENCE)),
    "d": (("Batam–Bintan", "Mar 2026"), ("Batam–Bintan", "Oct 2026")),
}


def text(fig, x, y, label, **style):
    return fig.text(x / WIDTH, 1 - y / HEIGHT, label, va="center", **style)


def portfolio_phases(city, provider_ids=None, admin_groups=None, zone=None):
    with WATER_PROVIDER_PHASES.open(encoding="utf-8-sig", newline="") as stream:
        return {(row["project_id"], row["phase_id"]): row for row in csv.DictReader(stream)
                if row["city"] == city and (provider_ids is None or row["adopted_provider_id"] in provider_ids)
                and (admin_groups is None or row["admin_group"] in admin_groups)
                and (zone is None or row["zone"] == zone)}


def reference_phase_history(city, provider_ids, annual_phases, admin_groups=None, zone=None):
    phases = portfolio_phases(city, provider_ids, admin_groups, zone)
    annual = {year: {} for year in ("2026", "2030")}
    with annual_phases.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["project_id"], row["phase_id"]
            year = row["year"]
            if row["scenario"] == "reference" and year in annual and key in phases:
                if key in annual[year]:
                    raise ValueError(f"Duplicate {city} model record for {key} in {year}")
                annual[year][key] = row
    if not phases or any(rows.keys() != phases.keys() for rows in annual.values()):
        raise ValueError(f"{city} provider phases must match both reference model years")
    return phases, annual


def provider_project_rows(city, provider_ids, annual_phases, admin_groups=None, zone=None):
    phases, water = reference_phase_history(city, provider_ids, annual_phases, admin_groups, zone)
    projects = defaultdict(list)
    for key in phases:
        projects[key[0]].append(key)
    for project, keys in projects.items():
        matches = [phases[key] for key in keys]
        w2026, w2030 = (sum(float(water[year][key]["annual_mean_water_MLD"]) for key in keys)
                        for year in ("2026", "2030"))
        project_row = {
            "project_id": project, "project_name": matches[0]["project_name"],
            "provider_id": matches[0]["adopted_provider_id"],
            "provider_assignment_tier": matches[0]["network_assignment_tier"],
            "approximate_provider_assignment": any(row["network_assignment_approximate"] == "True" for row in matches),
            "phase_count": len(keys),
            "addition_phase_count": sum(float(row["future_planned_IT_MW"]) > 0 for row in matches),
            "water_2026_MLD": w2026, "water_2030_MLD": w2030, "water_change_MLD": w2030 - w2026,
        }
        if city == "batam":
            shared_group, = {water["2030"][key]["shared_system"] for key in keys}
            project_row["model_shared_system"] = shared_group
        yield project_row


def chiba_case(expansion):
    with REGIONAL.open(encoding="utf-8", newline="") as stream:
        source, = (
            row for row in csv.DictReader(stream)
            if row["system"] == "Chiba prefectural water utility"
            and row["scenario"] == "baseline"
            and isclose(float(row["supply_loss"]), float(row["supply_before_shock"]) * REFERENCE_SHOCK / 100)
        )
    return reliability.Case(CHIBA, source["basis"], float(source["supply_before_shock"]),
                            float(source["base_demand"]), expansion, source["unit"], "%", REFERENCE_SHOCK)


def scenario_rows(provider_cases, batam_expansion):
    with WORKED.open(encoding="utf-8", newline="") as stream:
        inputs = {(row["case"], row["capacity_reference"], row["rule"]): row
                  for row in csv.DictReader(stream)}
    for case in provider_cases:
        for row in reliability.scenario_rows(case, [REFERENCE_SHOCK]):
            inputs[row["case"], row["capacity_reference"], row["rule"]] = row
    for rule in PROPORTIONAL_CURTAILMENT:
        inputs[BATAM, BATAM_REFERENCE, rule] = proportional_outcome({
            "case": BATAM, "capacity_reference": BATAM_REFERENCE, "flow_unit": "ML/day",
            "capacity": BATAM_SUPPLY_LPS * 0.0864, "baseline_demand": BATAM_DEMAND_LPS * 0.0864,
            "incremental_dc_demand": 0.0 if rule == "no_expansion" else batam_expansion,
            "shock_unit": "%", "rule": rule,
        }, REFERENCE_SHOCK)
    return [
        {"panel": panel, "display_rule": RULES[rule][0], **inputs[case, reference, rule]}
        for panel, series in COMPARISONS.items()
        for case, reference in series
        for rule in RULES
        if case != BATAM or rule in PROPORTIONAL_CURTAILMENT
    ]


def proportional_outcome(row, shock):
    available = float(row["capacity"]) * (1 - shock / 100)
    added_demand = float(row["incremental_dc_demand"])
    demand = float(row["baseline_demand"]) + added_demand
    max_cut = PROPORTIONAL_CURTAILMENT[row["rule"]] * added_demand
    curtailed = min(max_cut, max(0.0, demand - available))
    remaining = demand - curtailed
    shortfall = max(0.0, remaining - available)
    return {**row, "shock_value": round(shock, 10), "supply_available": round(available, 8),
            "dc_reduced_before_allocation": round(curtailed, 8),
            "system_shortfall_before_allocation": round(shortfall, 8),
            "resident_unserved_demand_pct": round(100 * shortfall / remaining, 8)}


def power_stress_cases():
    with POWER_STRESS_BASELINES.open(encoding="utf-8", newline="") as stream:
        for baseline in csv.DictReader(stream):
            case = baseline["case"]
            phases, annual = reference_phase_history(*POWER_LOAD_PORTFOLIOS[case])
            loads = {year: sum(float(row["end_average_power_MW"]) for row in records.values())
                     for year, records in annual.items()}
            yield {
                "case": case, "capacity_reference": baseline["capacity_reference"],
                "grid_scope": baseline["grid_scope"], "capacity": float(baseline["available_supply_MW"]),
                "baseline_demand": float(baseline["baseline_demand_MW"]),
                "project_count": len({project for project, _ in phases}), "phase_count": len(phases),
                "incremental_dc_demand": round(loads["2030"] - loads["2026"], 8),
            }


def power_stress_rows(cases):
    for case in cases:
        for rule in PROPORTIONAL_CURTAILMENT:
            yield proportional_outcome({
                "panel": "d", "display_rule": RULES[rule][0], **case, "flow_unit": "MW", "shock_unit": "%",
                "incremental_dc_demand": 0.0 if rule == "no_expansion" else case["incremental_dc_demand"],
                "rule": rule,
            }, REFERENCE_SHOCK)


def stress_curve_rows(rows):
    for row in rows:
        rule = row["rule"]
        if rule not in PROPORTIONAL_CURTAILMENT:
            continue
        capacity = float(row["capacity"])
        baseline = float(row["baseline_demand"])
        added_demand = float(row["incremental_dc_demand"])
        max_cut = PROPORTIONAL_CURTAILMENT[rule] * added_demand
        threshold = 100 * (capacity - (baseline + added_demand - max_cut)) / capacity
        reference = float(row["shock_value"])
        shocks = {step / 10 for step in range(MAX_SUPPLY_LOSS * 10 + 1)} | {reference}
        if 0 < threshold < MAX_SUPPLY_LOSS:
            shocks.add(threshold)
        for shock in sorted(shocks):
            outcome = proportional_outcome(row, shock)
            if shock == reference:
                assert isclose(outcome["resident_unserved_demand_pct"],
                               float(row["resident_unserved_demand_pct"]), abs_tol=1e-8)
            yield outcome


def stress_range_rows(curves, locations):
    for case, reference in locations:
        points = {rule: [] for rule in PROPORTIONAL_CURTAILMENT}
        for row in curves:
            if row["case"] == case and (reference is None or row["capacity_reference"] == reference):
                points[row["rule"]].append((row["shock_value"], row["resident_unserved_demand_pct"]))
        # Each rule is piecewise linear. Include every rule's threshold in the common grid.
        shocks = sorted({shock for series in points.values() for shock, _ in series})
        projected = [np.interp(shocks, *zip(*series, strict=True)) for series in points.values()]
        source = {"case": case}
        if reference is not None:
            source["capacity_reference"] = reference
        for shock, estimates in zip(shocks, zip(*projected, strict=True), strict=True):
            yield {**source, "supply_loss_pct": shock,
                   "lower_unserved_pct": round(float(min(estimates)), 8),
                   "upper_unserved_pct": round(float(max(estimates)), 8)}


def pressure_scenario_increments():
    histories = {}
    for city, source in SOURCES.items():
        rows = replay_joint_supply() if city == "batam" else read_rows(source)
        history = {}
        for row in rows:
            year = int(row["year"])
            scenario = row["scenario"]
            if year not in (2026, 2030) or scenario not in SCENARIOS:
                continue
            key = scenario, year, row["project_id"], row["phase_id"]
            if key in history:
                raise ValueError(f"Duplicate {city} model record for {key}")
            history[key] = row
        histories[city] = history

    resources = (("water", "annual_mean_water_MLD", WATER_PRESSURE_PAIRS, WATER_PRESSURE_PROVIDERS),
                 ("power", "facility_electricity_GWh", POWER_PRESSURE_PAIRS, {}))
    increments = {}
    for resource, measure, pairs, providers in resources:
        for area in dict.fromkeys(area for _, core, noncore in pairs for area in (core, noncore)):
            city, admin_groups, zone = PRESSURE_GEOGRAPHIES[area]
            phases = portfolio_phases(city, providers.get(area), admin_groups, zone)
            if not phases:
                raise ValueError(f"No {resource} model phases selected for {area}")
            model = histories[city]
            increments[resource, area] = {
                scenario: sum(float(model[scenario, 2030, project, phase][measure])
                              - float(model[scenario, 2026, project, phase][measure])
                              for project, phase in sorted(phases))
                for scenario in SCENARIOS
            }
    return increments


def pressure_range_fields(area, increment, shock, estimates, unit):
    if not isclose(increment, estimates["reference"], abs_tol=1e-7, rel_tol=1e-9):
        raise ValueError(f"{area} {unit} scenario baseline differs from the plotted reference")
    low_case, high_case = estimates["conservative"], estimates["favorable"]
    values = [round(100 * modelled / shock, 8) for modelled in (low_case, increment, high_case)]
    return {f"conservative_incremental_dc_{unit}": round(low_case, 8),
            f"favorable_incremental_dc_{unit}": round(high_case, 8),
            "conservative_pct_of_shock": values[0], "favorable_pct_of_shock": values[2],
            "lower_increment_pct_of_shock": min(values), "upper_increment_pct_of_shock": max(values)}


def water_pressure_rows(scenarios, scenario_increments):
    increments = {row["case"]: float(row["incremental_dc_demand"]) for row in scenarios
                  if row["panel"] == "c" and row["rule"] == "proportional_no_dc_reduction"}
    increments["Bangkok fringe"] = increments.pop(BANGKOK)
    increments["Bangkok core"] = sum(row["water_change_MLD"] for row in
                                     provider_project_rows("bangkok", {"MWA"}, BANGKOK_PHASES, {"Bangkok"}))
    increments["Tokyo 23 wards"] = sum(row["water_change_MLD"] for row in
                                       provider_project_rows("tokyo", {"TOKYO"}, TOKYO_PHASES, zone="core"))
    with SINGAPORE_ANNUAL.open(encoding="utf-8-sig", newline="") as stream:
        singapore = {row["year"]: float(row["annual_mean_water_MLD"]) for row in csv.DictReader(stream)
                     if row["scenario"] == "reference" and row["region"] == "SG"}
    increments["Singapore"] = singapore["2030"] - singapore["2026"]
    with WATER_PRESSURE_BASELINES.open(encoding="utf-8", newline="") as stream:
        baselines = {row["area"]: row for row in csv.DictReader(stream)}
    for pair, core, noncore in WATER_PRESSURE_PAIRS:
        for zone, area in (("Core", core), ("Non-core", noncore)):
            baseline = baselines[area]
            flow = float(baseline["reported_volume_m3"]) / float(baseline["period_days"]) / 1000
            shock_mld = flow * REFERENCE_SHOCK / 100
            yield {"pair": pair, "zone": zone, **baseline, "baseline_MLD": round(flow, 8),
                   "shock_pct_of_baseline": REFERENCE_SHOCK, "shock_MLD": round(shock_mld, 8),
                   "incremental_dc_MLD": round(increments[area], 8),
                   "increment_pct_of_shock": round(100 * increments[area] / shock_mld, 8),
                   **pressure_range_fields(area, increments[area], shock_mld, scenario_increments["water", area], "MLD")}


def power_pressure_rows(scenario_increments):
    scope = {
        "Singapore": (("singapore", "Singapore"),),
        "Greater Johor Bahru": (("johor", "Johor Bahru"), ("johor", "Kulai")),
        "Batam": (("batam", "Batam"),),
        "Bangkok core": (("bangkok", "Bangkok"),),
        "Bangkok fringe": tuple(("bangkok", province) for province in sorted(BANGKOK_FRINGE)),
        "Chiba": (("tokyo", "Chiba"),),
    }
    with ADMIN_DEMAND.open(encoding="utf-8-sig", newline="") as stream:
        annual = {(row["year"], row["city"], row["admin_group"]): float(row["facility_electricity_GWh"])
                  for row in csv.DictReader(stream)}
    increments = {area: sum(annual["2030", city, group] - annual["2026", city, group]
                            for city, group in groups) for area, groups in scope.items()}
    with WATER_PROVIDER_PHASES.open(encoding="utf-8-sig", newline="") as stream:
        wards = {(row["project_id"], row["phase_id"]) for row in csv.DictReader(stream)
                 if row["city"] == "tokyo" and row["zone"] == "core"}
    with TOKYO_PHASES.open(encoding="utf-8-sig", newline="") as stream:
        model = {(row["year"], row["project_id"], row["phase_id"]): float(row["facility_electricity_GWh"])
                 for row in csv.DictReader(stream) if row["scenario"] == "reference"}
    increments["Tokyo 23 wards"] = sum(model["2030", project, phase] - model["2026", project, phase]
                                      for project, phase in sorted(wards))
    with POWER_PRESSURE_BASELINES.open(encoding="utf-8", newline="") as stream:
        baselines = {row["area"]: row for row in csv.DictReader(stream)}
    for pair, core, noncore in POWER_PRESSURE_PAIRS:
        for zone, area in (("Core", core), ("Non-core", noncore)):
            row = baselines[area]
            energy = float(row["baseline_GWh"])
            shock = energy * REFERENCE_SHOCK / 100
            yield {"pair": pair, "zone": zone, **row,
                   "shock_pct_of_baseline": REFERENCE_SHOCK, "shock_GWh": round(shock, 8),
                   "incremental_dc_GWh": round(increments[area], 8),
                   "increment_pct_of_shock": round(100 * increments[area] / shock, 8),
                   **pressure_range_fields(area, increments[area], shock, scenario_increments["power", area], "GWh")}


def draw_stress_ranges(fig, box, rows, locations, xlabel, *, label_size=None, plot_top=19.0):
    left, top, width, _ = box
    figure_width, figure_height = fig.get_size_inches() * 25.4
    plot_left, plot_height = 10.1, 51.0 - plot_top
    ax = fig.add_axes([(left + plot_left) / figure_width, 1 - (top + plot_top + plot_height) / figure_height,
                       (width - plot_left - 2.6) / figure_width, plot_height / figure_height])
    ax.set(xlim=(0, MAX_SUPPLY_LOSS), ylim=(0, MAX_UNSERVED_DEMAND),
           xticks=range(0, MAX_SUPPLY_LOSS + 1, 5), yticks=range(0, MAX_UNSERVED_DEMAND + 1, 10))
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["bottom", "left"]].set_color(MUTED)
    ax.tick_params(length=1.8, width=0.5, pad=1.7, labelsize=label_size or 6.5, colors=MUTED)
    ax.set_xlabel(xlabel, fontsize=label_size or 6.2, labelpad=2.25)
    ax.set_ylabel("Household demand unserved (%)", fontsize=label_size or 6.3, labelpad=2.0)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, lw=0.5)
    ax.axvline(REFERENCE_SHOCK, color="#A4ADB3", lw=0.7, ls=(0, (3, 2)), zorder=1)

    region_handles = [Patch(facecolor=to_rgba(colour, 0.28), edgecolor=to_rgba(colour, 0.64),
                            linewidth=0.55, label=label) for label, colour in locations.values()]
    fig.legend(handles=region_handles, ncol=2, loc="center left", frameon=False,
               fontsize=label_size or 5.85, handlelength=1.3, handletextpad=0.38, columnspacing=0.75,
               borderaxespad=0, bbox_to_anchor=((left + 1.6) / figure_width, 1 - (top + 13.0) / figure_height))
    bands = []
    for (case, reference), (_, colour) in locations.items():
        region = [row for row in rows if row["case"] == case and row.get("capacity_reference") == reference]
        span = max(row["upper_unserved_pct"] - row["lower_unserved_pct"] for row in region)
        bands.append((span, region, colour))
    # Draw the widest envelopes behind the narrower ones where scenarios overlap.
    for _, region, colour in sorted(bands, key=lambda band: band[0], reverse=True):
        # Where the range coincides at zero, the axis already marks its position.
        first = next((i for i, row in enumerate(region) if row["upper_unserved_pct"] > 0), len(region))
        visible = region[max(first - 1, 0):]
        ax.fill_between([row["supply_loss_pct"] for row in visible],
                        [row["lower_unserved_pct"] for row in visible],
                        [row["upper_unserved_pct"] for row in visible], facecolor=to_rgba(colour, 0.28),
                        edgecolor=to_rgba(colour, 0.64), linewidth=0.55, zorder=3)
        marked, = (row for row in region if row["supply_loss_pct"] == REFERENCE_SHOCK)
        lo, hi = marked["lower_unserved_pct"], marked["upper_unserved_pct"]
        if hi > 0:
            ax.vlines(REFERENCE_SHOCK, lo, hi, color=colour, lw=0.95, zorder=4)
            low = f"{lo:.2f}" if lo else "0"
            ax.annotate(f"{low}–{hi:.2f}%", (REFERENCE_SHOCK, hi), xytext=(-4, 1.4), textcoords="offset points",
                        ha="right", va="bottom", color=colour, fontsize=label_size or 6.0, zorder=5,
                        bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.8, "pad": 0.3})


def draw_pressure_comparison(fig, box, rows, pairs, xlabel, heading=None):
    left, top, width, _ = box
    points = {(row["pair"], row["zone"]): row for row in rows}
    if heading:
        text(fig, left + 0.8, top + 4.7, heading, size=8, weight="bold")
    whisker_styles = (
        ("Core", "white", MUTED, (0, (1.8, 1.2)), 0.7, 3.8),
        ("Non-core", BLUE, BLUE, "solid", 1.05, 2.8),
    )
    handles = [Line2D([], [], label=zone, marker="o", mfc=face, mec=BLUE, ms=3.6,
                      color=colour, ls=style, lw=line_width)
               for zone, face, colour, style, line_width, _ in whisker_styles]
    fig.legend(handles=handles, ncol=2, loc="center left", frameon=False, fontsize=7,
               handlelength=2.1, handletextpad=0.45, columnspacing=1.1, borderaxespad=0,
               bbox_to_anchor=((left + 0.8) / WIDTH, 1 - (top + 12.5) / HEIGHT))
    plot_top, plot_height = 17.0, 34.0
    ax = fig.add_axes([(left + 0.8) / WIDTH, 1 - (top + plot_top + plot_height) / HEIGHT,
                       (width - 3.4) / WIDTH, plot_height / HEIGHT])
    ax.set(xscale="log", xlim=(0.09, 4000), ylim=(3.62, -0.55), yticks=[])
    ticks = (0.2, 2, 20, 200, 2000)
    ax.set_xticks(ticks, [f"{tick:g}" for tick in ticks])
    ax.minorticks_off()
    ax.spines[["top", "left", "right"]].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)
    ax.tick_params(axis="x", length=1.8, width=0.5, pad=1.7, labelsize=7, colors=MUTED)
    ax.set_xlabel(xlabel, fontsize=7, labelpad=2.2)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color=GRID, lw=0.5)
    for y, (pair, _, _) in enumerate(pairs):
        ordinate = y + 0.10
        ax.text(0, y - 0.27, pair, transform=ax.get_yaxis_transform(),
                size=7, weight="bold", va="center")
        ax.hlines(ordinate, points[pair, "Core"]["increment_pct_of_shock"],
                  points[pair, "Non-core"]["increment_pct_of_shock"], color="#B3BDC4", lw=0.7, zorder=2)
        # Put the dashed core interval over the solid interval on their common centerline.
        for zone, face, colour, style, line_width, cap_size in reversed(whisker_styles):
            row = points[pair, zone]
            value = row["increment_pct_of_shock"]
            low, high = row["lower_increment_pct_of_shock"], row["upper_increment_pct_of_shock"]
            if not 0 < low <= value <= high:
                raise ValueError(f"Invalid log-scale pressure range for {row['area']}")
            if high > low:
                ax.hlines(ordinate, low, high, colors=colour, linestyles=style, linewidths=line_width, zorder=3)
                ax.plot((low, high), (ordinate, ordinate), ls="none", marker="|", color=colour,
                        ms=cap_size, mew=0.65, zorder=3)
            ax.plot(value, ordinate, marker="o", ms=3.6, mfc=face, mec=BLUE, mew=0.75, zorder=4)
            precision = 2 if value < 2 else 1 if value < 100 else 0
            label = f"{value:,.{precision}f}"
            offset, align = (-1.3, "right") if zone == "Core" or value >= 500 else (1.3, "left")
            ax.annotate(label, (value, ordinate), xytext=(offset, -3.2), textcoords="offset points",
                        size=7, ha=align, va="top", color=INK)


def draw(water_ranges, water_pressure, power_pressure):
    fig = plt.figure(figsize=(WIDTH / 25.4, HEIGHT / 25.4), facecolor="white")
    draw_map(fig, PANELS["a"][1])
    divider = PANELS["b"][1][1] - 1.6
    fig.add_artist(Line2D((MARGIN_X / WIDTH, 1 - MARGIN_X / WIDTH), (1 - divider / HEIGHT,) * 2,
                          transform=fig.transFigure, color=GRID, lw=0.65))
    draw_admission(fig, PANELS["b"][1])
    left, top, _, height = PANELS["c"][1]
    draw_stress_ranges(fig, (left, top, WATER_CURVE_WIDTH, height), water_ranges, WATER_LOCATIONS,
                       "Treated-water supply loss (%)", label_size=7, plot_top=17.0)
    draw_pressure_comparison(fig, (left + WATER_CURVE_WIDTH + GUTTER, top, PRESSURE_WIDTH, height),
                             water_pressure, WATER_PRESSURE_PAIRS, "Added DC water / 10% loss (%)",
                             heading="Core vs non-core")
    draw_pressure_comparison(fig, PANELS["d"][1], power_pressure, POWER_PRESSURE_PAIRS,
                             "Added DC use / 10% loss (%)")
    for letter in ("b", "c", "d"):
        title, (left, top, _, _) = PANELS[letter]
        text(fig, left + 1.4, top + 4.5, letter, size=11, weight="bold", color="black")
        text(fig, left + 7.5, top + 4.7, title, size=8, weight="bold")
    return fig


def draw_power_stress_supplement(ranges, locations):
    width, height = 96, 63
    fig = plt.figure(figsize=(width / 25.4, height / 25.4), facecolor="white")
    fig.text(3 / width, 1 - 6 / height, POWER_STRESS_TITLE, va="center", size=9.4, weight="bold")
    draw_stress_ranges(fig, (3, 2, width - 6, 59), ranges, locations, "Available power loss (%)")
    return fig


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path,
                        help="Stage the main and supplementary figures and data in this directory.")
    output = parser.parse_args().out.resolve()
    supplement = output / POWER_STRESS_SUPPLEMENT.name
    output.mkdir(parents=True, exist_ok=True)
    projects = {case: list(provider_project_rows(city, providers, annual,
                                                BANGKOK_FRINGE if case == BANGKOK else None))
                for case, (city, providers, annual, _) in PROVIDER_CASES.items()}
    expansion = {case: sum(row["water_change_MLD"] for row in entries) for case, entries in projects.items()}
    bangkok = reliability.Case(BANGKOK, "FY2024", sum(MWA_PLANT_CAPACITY.values()),
                               MWA_FY2024_PRODUCTION_ML / MWA_FY2024_DAYS, expansion[BANGKOK],
                               "ML/day", "%", REFERENCE_SHOCK)
    rows = scenario_rows((chiba_case(expansion[CHIBA]), bangkok), expansion[BATAM])
    water_curves = list(stress_curve_rows(row for row in rows if row["panel"] == "c"))
    water_ranges = list(stress_range_rows(water_curves, WATER_LOCATIONS))
    pressure_scenarios = pressure_scenario_increments()
    water_pressure = list(water_pressure_rows(rows, pressure_scenarios))
    power_cases = list(power_stress_cases())
    power_locations = {(case["case"], case["capacity_reference"]): POWER_STYLES[case["case"]]
                       for case in power_cases}
    power_curves = list(stress_curve_rows(power_stress_rows(power_cases)))
    power_ranges = list(stress_range_rows(power_curves, power_locations))
    power_pressure = list(power_pressure_rows(pressure_scenarios))
    plt.rcParams.update({
        "font.family": "Liberation Sans", "font.size": 7, "text.color": INK,
        "axes.labelcolor": INK, "axes.linewidth": 0.5, "pdf.fonttype": 42,
        "svg.fonttype": "none", "svg.hashsalt": "fig5-resident-service", "savefig.bbox": None,
    })
    fig = draw(water_ranges, water_pressure, power_pressure)
    fig.savefig(output / "figure5.pdf", metadata={"Title": TITLE, "CreationDate": None, "ModDate": None})
    fig.savefig(output / "figure5.svg", metadata={"Title": TITLE, "Date": None})
    fig.savefig(output / "figure5_preview.png", dpi=200)
    plt.close(fig)
    with pymupdf.open(output / "figure5.pdf") as document:
        document[0].get_pixmap(dpi=600, alpha=False).save(output / "figure5.png")
    supplementary_fig = draw_power_stress_supplement(power_ranges, power_locations)
    supplementary_fig.savefig(supplement, metadata={"Title": POWER_STRESS_TITLE, "CreationDate": None, "ModDate": None})
    plt.close(supplementary_fig)

    write_rows(output / "scenario_plot_data.csv", rows)
    write_rows(output / "water_stress_curve_data.csv", water_curves)
    write_rows(output / "water_stress_range_data.csv", water_ranges)
    write_rows(output / "water_core_noncore_pressure.csv", water_pressure)
    write_rows(output / "power_stress_curve_data.csv", power_curves)
    write_rows(output / "power_stress_range_data.csv", power_ranges)
    write_rows(output / "power_core_noncore_pressure.csv", power_pressure)
    for case, entries in projects.items():
        write_rows(output / PROVIDER_CASES[case][3], entries)
    files = {
        WORKED, REGIONAL, REGIONAL.with_suffix(".py"), TOKYO_PHASES, BANGKOK_PHASES, BATAM_PHASES, WATER_PROVIDER_PHASES,
        Path(reliability.__file__), SINGAPORE_ANNUAL, JOHOR_PHASES, ADMIN_DEMAND,
        WATER_PRESSURE_BASELINES, POWER_PRESSURE_BASELINES, POWER_STRESS_BASELINES,
        ADMISSION_DATA, ADMISSION_SOURCE, Path(__file__).resolve(), HERE / "CAPTION.txt",
        HERE / "map_panel.py", HERE / "admission_panel.py",
        RANGE_DATA, *admission_range_inputs(), *map_input_paths(),
    }
    provenance = {
        "status": "current_main_text",
        "figure": 5,
        "title": TITLE,
        "version": "utility_constraints_20261202",
        "canvas_mm": [WIDTH, HEIGHT],
        "candidate_bundle": str(CANDIDATE.relative_to(PROJECT)),
        "data_bundle": str(HERE.relative_to(PROJECT)),
        "build_script": "paper_figures/scripts/compose_figure5.py",
        "caption_path": "paper_figures/captions/figure5.txt",
        "previous_edition": "paper_figures/archive/main_before_us_typography_20261203/main/figure5",
        "panels": {
            label: {"title": title, "placement_mm": box} for label, (title, box) in PANELS.items()
        },
        "admission_range": {"scenarios": SCENARIOS, "statistic": "min–max of 2030 joint-supply gaps",
                            "denominator": "fixed reference planned IT additions by partition"},
        "water_stress_curves": {"supply_loss_pct": [0, MAX_SUPPLY_LOSS], "reference_shock_pct": REFERENCE_SHOCK,
                                "rules": list(PROPORTIONAL_CURTAILMENT), "rows": len(water_curves)},
        "water_stress_ranges": {"statistic": "pointwise min–max across the three water scenarios",
                                "rows": len(water_ranges)},
        "water_core_noncore_pressure": {"statistic": "modelled 2026–2030 direct water increment as percent of a 10% loss of local reference flow",
                                       "range_scenarios": SCENARIOS, "range_statistic": "min–max with fixed baseline flow",
                                       "pairs": len(WATER_PRESSURE_PAIRS), "rows": len(water_pressure)},
        "power_stress_curves": {"supply_loss_pct": [0, MAX_SUPPLY_LOSS], "reference_shock_pct": REFERENCE_SHOCK,
                               "rules": list(PROPORTIONAL_CURTAILMENT), "rows": len(power_curves),
                               "cases": power_cases},
        "power_stress_ranges": {"statistic": "pointwise min–max across the three power scenarios",
                               "rows": len(power_ranges), "figure": "Supplementary Fig. S3"},
        "power_core_noncore_pressure": {"statistic": "modelled 2026–2030 facility electricity increment as percent of a 10% loss of local reference electricity use",
                                        "range_scenarios": SCENARIOS, "range_statistic": "min–max with fixed baseline electricity use",
                                        "pairs": len(POWER_PRESSURE_PAIRS), "rows": len(power_pressure)},
        "chiba_expansion": {"added_demand_MLD": expansion[CHIBA], "provider_ids": sorted(PROVIDER_CASES[CHIBA][1]),
                            "model_years": [2026, 2030], "projects": len(projects[CHIBA])},
        "bangkok_expansion": {"added_demand_MLD": expansion[BANGKOK],
                              "provider_ids": sorted(PROVIDER_CASES[BANGKOK][1]),
                              "added_demand_admin_groups": sorted(BANGKOK_FRINGE),
                              "model_years": [2026, 2030], "projects": len(projects[BANGKOK])},
        "bangkok_water_baseline": {"period": bangkok.date, "production_ML": MWA_FY2024_PRODUCTION_ML,
                                   "scope": "MWA network across Bangkok, Nonthaburi and Samut Prakan",
                                   "days": MWA_FY2024_DAYS, "capacity_by_plant_MLD": MWA_PLANT_CAPACITY,
                                   "capacity_source": f"{MWA_REPORT}#page=77",
                                   "production_source": f"{MWA_REPORT}#page=118",
                                   "scope_source": f"{MWA_REPORT}#page=149"},
        "batam_expansion": {"added_demand_MLD": expansion[BATAM], "model_years": [2026, 2030],
                            "projects": len(projects[BATAM]), "shared_supply_fraction_in_stress_case": 1.0,
                            "non_nongsa_kabil_increment_MLD": sum(r["water_change_MLD"] for r in projects[BATAM]
                                                                 if r["model_shared_system"] != "NONGSA_KABIL")},
        "batam_water_baseline": {"period": BATAM_REFERENCE, "effective_supply_Lps": BATAM_SUPPLY_LPS,
                                 "reported_average_demand_Lps": BATAM_DEMAND_LPS, "source": BATAM_REPORT},
        "scenario_rows": {panel: sum(row["panel"] == panel for row in rows) for panel in COMPARISONS},
        "paths_relative_to": "data_center",
        "inputs_sha256": {
            str(path.relative_to(PROJECT)): sha256(path.read_bytes()).hexdigest() for path in sorted(files)
        },
        "approved_exports_sha256": {
            str(path.relative_to(PROJECT)): sha256(path.read_bytes()).hexdigest()
            for path in sorted((HERE / "exports").glob("figure5*"))
        },
        "previous_draft": str((PREVIOUS / "figure5.pdf").relative_to(PROJECT)),
        "supplementary_figure_s2": str(SUPPLEMENT.relative_to(PROJECT)),
        "supplementary_figure_s3": str(POWER_STRESS_SUPPLEMENT.relative_to(PROJECT)),
    }
    (output / "SOURCE.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n",
                                        encoding="utf-8")


if __name__ == "__main__":
    main()
