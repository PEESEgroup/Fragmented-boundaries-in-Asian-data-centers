"""Derived history and deployment assumptions for the spillover total curves.

Reported stock and native phase dates are immutable inputs. Assumed release
years apply only to the disjoint unscheduled phase pool, never campus totals.
"""
from pathlib import Path

import numpy as np
import pandas as pd


def history(root, baselines, config):
    """Keep reported stock separate from authorized Batam plotting estimates."""
    source = 'data/p06/cw_h1_2026/APAC_Data_Centre_H1_2026_Update.pdf'
    values = {'bangkok': ([58, 105, 113], '23'),
              'tokyo': ([1028, 1136, 1179], '7'),
              'singapore': ([973, 1016, 1043], '9'),
              'johor': ([94, 401, 897], '17')}
    rows = []
    for city, (capacities, page) in values.items():
        for year, capacity in zip([2023, 2024, 2025], capacities):
            rows.append(dict(city=city, region=city if city in ['bangkok', 'tokyo'] else 'corridor',
                year=year + .99, period=f'{year}-12-31', capacity_MW=capacity,
                source_path=source, printed_pages=page, status='reported',
                period_is_proxy=False, date_basis='annual retrospective chart; year-end plotting position'))
    batam_path = Path(root) / 'cities/batam/data/batam_history_v1/cw_historical_path.csv'
    batam = pd.read_csv(batam_path).query("period == '2025 YE proxy'").iloc[0]
    rows.append(dict(city='batam', region='corridor', year=2025.99, period='2025-12-31',
        capacity_MW=float(batam.operational_MW), source_path=source, printed_pages='3',
        status='reported_retrospective_period_proxy', period_is_proxy=True,
        date_basis='43 MW predecessor disclosed in H1 2026; YE 2025 inferred, not independently verified'))
    for r in baselines.itertuples():
        rows.append(dict(city=r.city, region=r.region, year=r.anchor_year, period='2026-06-30',
            capacity_MW=r.operating_IT_MW, source_path=r.source_path, printed_pages=r.printed_pages,
            status='reported', period_is_proxy=False, date_basis='H1 2026 report period; midpoint plotting position'))
    estimate = config['curve_batam_history_estimate']
    low, high = estimate['2023_visual_range_MW']
    capacity_2023 = (low + high) / 2
    capacity_2025 = float(batam.operational_MW)
    for year, capacity, status, basis in [
        (2023, capacity_2023, 'visual_read_estimate',
         'Maybank Fig62 2023 Live bar approximately 30–35 MW; midpoint; YE plotting position is a proxy'),
        (2024, (capacity_2023 + capacity_2025) / 2, 'linear_interpolation_estimate',
         'Linear interpolation between 2023 visual midpoint and 2025 reported predecessor with YE period proxy; cross-report scope comparability unverified')]:
        rows.append(dict(city='batam', region='corridor', year=year + .99,
            period=f'{year}-12-31', capacity_MW=capacity,
            source_path=estimate['source_path'] + ('; ' + source if year == 2024 else ''),
            printed_pages='37 Fig62' + ('; 3' if year == 2024 else ''),
            status=status, period_is_proxy=True, date_basis=basis))
    frame = pd.DataFrame(rows)
    frame['capacity_is_estimate'] = frame.status.isin(['visual_read_estimate', 'linear_interpolation_estimate'])
    frame['used_in_full_region_total'] = True
    return frame


def timing_config():
    return dict(
        curve_policy='CW_history_plus_dated_phases_plus_assumed_unscheduled_deployment',
        curve_fill_policy='one_colour_per_geography_no_stage_shading',
        curve_reference_scenario='reference',
        curve_axis_start_years={'corridor': 2023},
        curve_batam_history_estimate=dict(
            source_path='cities/batam/data/batam_history_v1/raw/Maybank_20240924.pdf',
            source_review='cities/batam/data/batam_2024_report_review_20261002/review.json#B24R04',
            **{'2023_visual_range_MW': [30, 35]},
            method='2023 visual-range midpoint; 2024 linear interpolation to 2025 43 MW predecessor',
            authorization='User requested 2023 curve start and permitted 2024 interpolation; midpoint selected by Codex',
            scope_caveat='Cross-report market coverage comparability is unverified; plotting estimates, not reported stock'),
        curve_assumptions=dict(
            construction_months={'slow': 30, 'reference': 18, 'accelerated': 12},
            construction_start=2026.5,
            planned_realization_fraction={'slow': .35, 'reference': .60, 'accelerated': .85},
            planned_reference_year_weights={'2028': .25, '2029': .35, '2030': .40},
            planned_year_shift={'slow': 1, 'reference': 0, 'accelerated': -1},
            remaining_capacity='retained outside the chart horizon; not silently commissioned',
            source_logic=['src/build_capacity_public_history.py residual construction timing',
                          'src/build_c06.py Johor planned-pool fraction/weights/year shifts'],
            transfer_role='common analytical timing sensitivity for all five cities, not verified local schedules',
            no_retirements=True))


def deployment(records, config):
    """Export annual releases and unreleased balances with source phase IDs."""
    a = config['curve_assumptions']
    rows = []
    horizon = int(config['horizon'])
    for r in records[records.role.isin(['addition', 'unscheduled'])].itertuples():
        for scenario in ['slow', 'reference', 'accelerated']:
            if r.role == 'addition':
                if not np.isfinite(r.model_year):
                    raise ValueError(f'Dated addition has no model year: {r.phase_id}')
                if getattr(r, 'realization_reference', 1) < 1:
                    year = max(2027, int(r.model_year) + a['planned_year_shift'][scenario])
                    releases = [(year, a['planned_realization_fraction'][scenario], 'adopted_phase_with_assumed_realization')]
                else:
                    releases = [(int(r.model_year), 1., 'adopted_dated_phase')]
            elif r.stage == 'construction':
                duration = a['construction_months'][scenario] / 12
                start = a['construction_start']
                releases = []
                for year in range(int(start), int(np.ceil(start + duration))):
                    overlap = max(0., min(year + 1, start + duration) - max(year, start))
                    if overlap:
                        releases.append((year, overlap / duration, 'assumed_uniform_construction_release'))
            elif r.stage == 'planned':
                releases = [(int(year) + a['planned_year_shift'][scenario],
                             weight * a['planned_realization_fraction'][scenario],
                             'assumed_planned_pool_release')
                            for year, weight in a['planned_reference_year_weights'].items()]
            else:
                releases = []
            released = 0.
            for year, fraction, basis in releases:
                earliest = getattr(r, 'earliest_release_year', float('nan'))
                if earliest is not None and np.isfinite(earliest):
                    year = max(year, int(earliest))
                if year > horizon:
                    continue
                amount = float(r.capacity_MW) * fraction
                released += amount
                rows.append(dict(region=r.region, city=r.city, zone=r.zone, stage=r.stage,
                    phase_id=r.phase_id, scenario=scenario, year=year, source_role=r.role,
                    source_capacity_MW=r.capacity_MW, capacity_MW=amount,
                    release_basis=basis, year_is_assumption=(r.role == 'unscheduled' or 'analyst' in str(r.date_role)),
                    source_date_role=r.date_role,
                    source_time=r.time, source_model_year=r.model_year))
            remainder = float(r.capacity_MW) - released
            if remainder > 1e-8:
                rows.append(dict(region=r.region, city=r.city, zone=r.zone, stage=r.stage,
                    phase_id=r.phase_id, scenario=scenario, year=None, source_role=r.role,
                    source_capacity_MW=r.capacity_MW, capacity_MW=remainder,
                    release_basis='not_released_by_horizon', year_is_assumption=(r.role == 'unscheduled' or 'analyst' in str(r.date_role)),
                    source_date_role=r.date_role,
                    source_time=r.time, source_model_year=r.model_year))
    return pd.DataFrame(rows)
