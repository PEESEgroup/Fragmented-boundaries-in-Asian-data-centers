"""Compute the Bangkok–EEC and Greater Tokyo supply-shock extension."""

import csv
from pathlib import Path


OUT = Path(__file__).resolve().parent
TOKYO_PHASES = OUT.parents[3] / "source_data/figure3/panel_b_20261103/inputs/tokyo_annual_phase.csv"
BANGKOK_PHASES = TOKYO_PHASES.with_name("bangkok_annual_phase.csv")
RESERVE_REFERENCE = 0.03


def phase_increments(path, columns, projects=None):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["scenario"] == "reference"
                and (projects is None or row["project_id"] in projects)]
    if projects is not None and any({r["project_id"] for r in rows if r["year"] == year} != projects
                                    for year in ("2026", "2030")):
        raise ValueError(f"Missing reference years for {sorted(projects)} in {path.name}")
    total = {
        (year, col): sum(float(r[col]) for r in rows if r["year"] == year)
        for year in ("2026", "2030") for col in columns
    }
    return [total["2030", col] - total["2026", col] for col in columns]


def system_rows():
    average, rated = phase_increments(TOKYO_PHASES, ("end_average_power_MW", "end_rated_power_MW"))
    for date, supply, base in [
        ("2025-08-05 14:00–15:00 JST", 63_630, 57_030),
        ("2026-07-22 14:00–15:00 JST", 58_270, 56_420),
    ]:
        for shock in (0, 1_200):
            for label, additional in [("baseline", 0), ("end_average_proxy", average),
                                      ("end_rated_proxy", rated)]:
                demand = base + additional
                balance = supply - shock - demand
                yield {
                    "system": "Tokyo power-system area", "basis": date, "unit": "MW",
                    "scenario": label, "base_demand": base, "supply_before_shock": supply,
                    "supply_loss": shock, "added_shared_demand": additional,
                    "system_balance": balance, "power_reserve_pct": 100 * balance / demand,
                    "supply_added_to_restore_3pct": max(0, RESERVE_REFERENCE * demand - balance),
                    "shock_at_zero_balance": supply - demand,
                    "proportional_household_unserved_pct": 100 * max(0, -balance) / demand,
                    "ideal_household_priority_unserved_pct": 0,
                }

    chiba_capacity, chiba_peak = 1266, 1019.459
    inzai_site_scale = 94.6 * 3.785411784 / 365  # US million gal to ML/day
    for loss_fraction in (0.0, 0.1, 0.2):
        for label, additional in [("baseline", 0), ("one_new_inzai_scale_site", inzai_site_scale)]:
            shock = chiba_capacity * loss_fraction
            demand = chiba_peak + additional
            balance = chiba_capacity - shock - demand
            yield {
                "system": "Chiba prefectural water utility", "basis": "FY2025", "unit": "ML/day",
                "scenario": label, "base_demand": chiba_peak, "supply_before_shock": chiba_capacity,
                "supply_loss": shock, "added_shared_demand": additional, "system_balance": balance,
                "shock_at_zero_balance": chiba_capacity - demand,
                "proportional_household_unserved_pct": 100 * max(0, -balance) / demand,
            }


def nava_nakorn_rows():
    capacity, utilization = 75.0, 0.8  # Nava Nakorn 2025 shareholder circular
    baseline = capacity * utilization
    model_increment, = phase_increments(BANGKOK_PHASES, ("annual_mean_water_MLD",), {"P071", "P074", "P087"})
    for shock in (0.0, 0.1 * capacity):
        for label, added in (("baseline", 0.0), ("reference_nava_portfolio", model_increment),
                             ("damac_request_low", 7.5), ("damac_request_high", 20.0)):
            demand = baseline + added
            balance = capacity - shock - demand
            yield {
                "system": "Nava Nakorn industrial water plant, Pathum Thani",
                "basis": "2025 circular capacity and utilization", "unit": "ML/day", "scenario": label,
                "base_demand": baseline, "supply_before_shock": capacity, "supply_loss": shock,
                "added_shared_demand": added, "system_balance": balance,
                "shock_at_zero_balance": capacity - demand,
                "plant_output_shortfall_pct": 100 * max(0, -balance) / demand,
            }


def required_headroom_rows():
    finished_water = 3_300 / 365  # ML per year to ML/day at contract ceiling
    bridge_model, = phase_increments(BANGKOK_PHASES, ("annual_mean_water_MLD",), {"P070"})
    eec_raw_baseline = 198_090 / 365  # ML per year distributed, including internal deliveries
    eec_household_raw = 0.31 * eec_raw_baseline  # East Water 2025 MD&A, p. 9
    shock = 0.1 * eec_raw_baseline
    cases = (("baseline", 0, 1.0), ("bdc_reference_100pct_recovery", bridge_model, 1.0),
             ("bdc_reference_90pct_recovery", bridge_model, 0.9),
             ("bdc_contract_ceiling_100pct_recovery", finished_water, 1.0),
             ("bdc_contract_ceiling_90pct_recovery", finished_water, 0.9))
    for label, site_demand, recovery in cases:
        additional = site_demand / recovery
        demand = eec_raw_baseline + additional
        shortfall = shock + additional
        yield {
            "system": "East Water EEC raw-water network", "basis": "CY2025 average distribution",
            "unit": "ML/day", "scenario": label, "base_demand": eec_raw_baseline,
            "supply_before_shock": eec_raw_baseline, "supply_loss": shock,
            "added_shared_demand": additional, "system_balance": -shortfall,
            "treatment_recovery": recovery,
            "household_segment_raw_water_unserved_proportional": eec_household_raw * shortfall / demand,
            "household_segment_raw_water_unserved_priority": 0,
        }

    for share in (0, 0.5, 1):
        for recovery in (1, 0.9):
            shared_raw_water = share * finished_water / recovery
            yield {
                "system": "Chonburi shared upstream raw-water interface",
                "basis": "BDC supply agreement and May 2026 commencement", "unit": "ML/day",
                "scenario": f"shared_feedwater_{share:.0%}_treatment_recovery_{recovery:.0%}",
                "added_shared_demand": shared_raw_water, "required_residual_headroom": shared_raw_water,
            }
    for dependent_draw in (0, 50, 100):
        yield {
            "system": "Chonburi shared grid interface",
            "basis": "NTT Bangkok4 100 MW PPA used as project-scale benchmark", "unit": "MW",
            "scenario": f"{dependent_draw}_MW_still_drawn_from_shared_grid",
            "added_shared_demand": dependent_draw, "required_residual_headroom": dependent_draw,
        }


def main():
    rows = [*system_rows(), *nava_nakorn_rows(), *required_headroom_rows()]
    fields = list(dict.fromkeys(field for row in rows for field in row))
    with (OUT / "regional_extension.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(
            {k: round(v, 8) if isinstance(v, float) else v for k, v in row.items()}
            for row in rows
        )


if __name__ == "__main__":
    main()
