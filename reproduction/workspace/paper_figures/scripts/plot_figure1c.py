#!/usr/bin/env python3
"""Draw three regional phase trajectories to 2030 and compose Figure 1a–c.

Reuses the earlier Slow / Reference / Accelerated release rules with the
adopted capacity perimeter used by panels a–b. No resource model is rerun.
"""
from pathlib import Path
import datetime as dt
import json
import xml.etree.ElementTree as ET

from plot_figure1a import ROOT, DATA, OUT, LEFT_WIDTH_MM, cns, digest
from _figure1_phase_timing import deployment
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd
import pymupdf

REGIONS = ['REG_SJB', 'TH_BANGKOK', 'JP_TOKYO']
REGION_LABELS = {'REG_SJB': 'Singapore–Johor–Batam', 'TH_BANGKOK': 'Bangkok–EEC', 'JP_TOKYO': 'Greater Tokyo'}
PATHS = ['slow', 'reference', 'accelerated']
PATH_STYLES = {'slow': (0, (1, 1.5)), 'reference': (0, (4, 2)), 'accelerated': (0, (4, 1.5, 1, 1.5))}
REGION_FOR_CITY = {'singapore': 'REG_SJB', 'johor': 'REG_SJB', 'batam': 'REG_SJB',
                   'bangkok': 'TH_BANGKOK', 'tokyo': 'JP_TOKYO'}
AS_OF = dt.date(2026, 10, 15)
ANCHOR_X = 2026 + (AS_OF - dt.date(2026, 1, 1)).days / 365
# Use a consistent December-end position strictly within its calendar year.
YEAR_X = {year: year + 0.999 for year in range(2023, 2031)}
WIDTH_MM = LEFT_WIDTH_MM / 2
HEIGHT_MM = 83
PLOT_HEIGHT_MM = 16
ROW_STEP_MM = 21
COMPONENTS = [('core', 'operating'), ('core', 'future'), ('noncore', 'operating'), ('noncore', 'future')]


def prepare_data():
    phases = pd.read_csv(DATA / 'phase_capacity_input_snapshot.csv')
    phases = phases[phases.included_in_three_stage_comparison].copy()
    assert phases.phase_id.is_unique
    assert phases.administrative_core_zone.isin(['core', 'noncore']).all()
    phases['region'] = phases.comparison_region_id
    phases['zone'] = phases.administrative_core_zone
    config = json.loads((DATA / 'phase_curve_config_snapshot.json').read_text())
    assert config['horizon'] == 2030
    releases = deployment(phases[phases.stage.isin(['construction', 'planned'])], config)
    # Preserve every phase's original capacity in each timing path, including
    # the portion left unrealised or scheduled beyond the horizon.
    for path in PATHS:
        actual = releases[releases.scenario.eq(path)].groupby('phase_id').capacity_MW.sum()
        expected = phases[phases.stage.isin(['construction', 'planned'])].set_index('phase_id').capacity_MW
        np.testing.assert_allclose(actual.reindex(expected.index), expected, rtol=1e-12)
    releases.to_csv(DATA / 'figure1c_phase_releases.csv', index=False)

    history = pd.read_csv(DATA / 'capacity_history_input_snapshot.csv')
    operating_ids = set(phases.loc[phases.stage.eq('operating'), 'project_id'])
    history['included_in_panel_c'] = history.project_id.isin(operating_ids)
    history['event_date'] = pd.to_datetime(history.nominal_event_date)
    history['region'] = history.city.map(REGION_FOR_CITY)
    history['zone'] = history.administrative_core_zone
    history.to_csv(DATA / 'figure1c_history_disposition.csv', index=False)
    h = history[history.included_in_panel_c]
    base = phases[phases.stage.eq('operating')].groupby(['region', 'zone']).capacity_MW.sum()
    rows = []
    for region in REGIONS:
        for year in [2023, 2024, 2025]:
            chosen = h[h.region.eq(region) & h.event_date.le(f'{year}-12-31')]
            for zone in ['core', 'noncore']:
                rows.append({'region': region, 'scenario': 'historical', 'period': str(year),
                             'year': year, 'x': YEAR_X[year], 'zone': zone, 'component': 'operating',
                             'capacity_mw': chosen.loc[chosen.zone.eq(zone), 'incremental_IT_MW'].sum(),
                             'basis': 'adopted_nominal_history_current_operating_project_perimeter'})
        historical_at_snapshot = h[h.region.eq(region) & h.event_date.le(str(AS_OF))]
        for zone in ['core', 'noncore']:
            amount = historical_at_snapshot.loc[historical_at_snapshot.zone.eq(zone), 'incremental_IT_MW'].sum()
            np.testing.assert_allclose(amount, base.get((region, zone), 0.0), rtol=1e-12)
            rows.append({'region': region, 'scenario': 'historical', 'period': str(AS_OF),
                         'year': 2026, 'x': ANCHOR_X, 'zone': zone, 'component': 'operating',
                         'capacity_mw': amount, 'basis': 'adopted_history_reconciled_to_current_operating_snapshot'})
        for path in PATHS:
            for period, year, x in [('2026-10-15', 2026, ANCHOR_X),
                                    *[(f'{year}-12-31', year, YEAR_X[year]) for year in range(2026, 2031)]]:
                r = releases[releases.region.eq(region) & releases.scenario.eq(path) & releases.year.le(year)]
                if period == '2026-10-15':
                    r = r.iloc[0:0]
                for zone in ['core', 'noncore']:
                    rows.append({'region': region, 'scenario': path, 'period': period,
                                 'year': year, 'x': x, 'zone': zone, 'component': 'operating',
                                 'capacity_mw': base.get((region, zone), 0.0),
                                 'basis': 'fixed_adopted_operating_reference_at_snapshot'})
                    rows.append({'region': region, 'scenario': path, 'period': period,
                                 'year': year, 'x': x, 'zone': zone, 'component': 'future',
                                 'capacity_mw': r.loc[r.zone.eq(zone), 'capacity_MW'].sum(),
                                 'basis': 'cumulative_conditional_phase_releases_after_snapshot'})
    series = pd.DataFrame(rows)
    series.to_csv(DATA / 'figure1c_capacity_series.csv', index=False)
    totals = series.groupby(['region', 'scenario', 'period', 'year', 'x'], as_index=False).capacity_mw.sum()
    totals.to_csv(DATA / 'figure1c_path_totals.csv', index=False)
    reference = pd.read_csv(DATA / 'capacity_input_snapshot.csv').set_index('market_id')
    for region in REGIONS:
        np.testing.assert_allclose(sum(base.get((region, z), 0) for z in ['core', 'noncore']),
                                   reference.loc[region, 'Operational_MW'], rtol=1e-12)
        for path in PATHS:
            vals = totals[totals.region.eq(region) & totals.scenario.eq(path)].sort_values('x').capacity_mw
            assert np.diff(vals).min() >= -1e-8
            assert vals.max() <= reference.loc[region, 'Total_MW'] + 1e-7
    # Audit that the retained history closes to the full operating snapshot.
    audit = []
    for city, region in REGION_FOR_CITY.items():
        historical_at_cutoff = h.loc[h.city.eq(city) & h.event_date.le(str(AS_OF)), 'incremental_IT_MW'].sum()
        snapshot = phases.loc[phases.city.eq(city) & phases.stage.eq('operating'), 'capacity_MW'].sum()
        audit.append({'city': city, 'region': region, 'history_sum_at_cutoff_mw': historical_at_cutoff,
                      'snapshot_operating_mw': snapshot, 'snapshot_minus_history_mw': snapshot - historical_at_cutoff,
                      'treatment': 'History and snapshot reconcile; dated nominal reconstruction joins the snapshot without a scope jump'})
    pd.DataFrame(audit).to_csv(DATA / 'figure1c_history_snapshot_audit.csv', index=False)
    # Subdivide the existing SJB components by city without changing any path,
    # phase, capacity or date. City rows must recombine to the previous series.
    city_rows = []
    periods = series[series.region.eq('REG_SJB')][['scenario', 'period', 'year', 'x']].drop_duplicates()
    for row in periods.itertuples():
        for city, zone in [('singapore', 'core'), ('johor', 'noncore'), ('batam', 'noncore')]:
            common = {'region': 'REG_SJB', 'city': city, 'zone': zone, 'scenario': row.scenario,
                      'period': row.period, 'year': row.year, 'x': row.x}
            if row.scenario == 'historical':
                cutoff = str(AS_OF) if row.period == str(AS_OF) else f'{row.year}-12-31'
                amount = h.loc[h.city.eq(city) & h.event_date.le(cutoff), 'incremental_IT_MW'].sum()
                city_rows.append({**common, 'component': 'operating', 'capacity_mw': amount})
            else:
                baseline = phases.loc[phases.city.eq(city) & phases.stage.eq('operating'), 'capacity_MW'].sum()
                city_rows.append({**common, 'component': 'operating', 'capacity_mw': baseline})
                future = releases[releases.city.eq(city) & releases.scenario.eq(row.scenario) & releases.year.le(row.year)]
                amount = 0.0 if row.period == str(AS_OF) else future.capacity_MW.sum()
                city_rows.append({**common, 'component': 'future', 'capacity_mw': amount})
    city_series = pd.DataFrame(city_rows)
    keys = ['scenario', 'period', 'year', 'x', 'zone', 'component']
    original = series[series.region.eq('REG_SJB')].set_index(keys).capacity_mw.sort_index()
    recombined = city_series.groupby(keys).capacity_mw.sum().sort_index()
    assert original.index.equals(recombined.index)
    np.testing.assert_allclose(recombined, original, rtol=1e-12, atol=1e-8)
    city_series.to_csv(DATA / 'figure1c_sjb_city_series.csv', index=False)
    return series, totals, releases, config, city_series


def compose():
    docs = [pymupdf.open(OUT / f'figure1{letter}.pdf') for letter in ['a', 'b', 'c']]
    width = docs[0][0].rect.width
    height = sum(doc[0].rect.height for doc in docs)
    result = pymupdf.open()
    page = result.new_page(width=width, height=height)
    y = 0
    for doc in docs:
        h = doc[0].rect.height
        page.show_pdf_page(pymupdf.Rect(0, y, doc[0].rect.width, y + h), doc, 0)
        y += h
    result.save(OUT / 'figure1abc.pdf', garbage=4, deflate=True)
    page.get_pixmap(dpi=600, alpha=False).save(OUT / 'figure1abc.png')
    page.get_pixmap(dpi=180, alpha=False).save(OUT / 'figure1abc_preview.png')
    ns = 'http://www.w3.org/2000/svg'
    ET.register_namespace('', ns)
    svg = ET.Element(f'{{{ns}}}svg', {'width': f'{width}pt', 'height': f'{height}pt',
                                    'viewBox': f'0 0 {width} {height}', 'version': '1.1'})
    y = 0
    for letter in ['a', 'b', 'c']:
        child = ET.parse(OUT / f'figure1{letter}.svg').getroot()
        ids = {n.attrib['id']: f'{letter}_{n.attrib["id"]}' for n in child.iter() if 'id' in n.attrib}
        for node in child.iter():
            for key, value in list(node.attrib.items()):
                if key == 'id':
                    node.set(key, ids[value])
                else:
                    for old, new in ids.items():
                        value = value.replace(f'url(#{old})', f'url(#{new})')
                        if value == f'#{old}':
                            value = f'#{new}'
                    node.set(key, value)
        child.set('x', '0')
        child.set('y', str(y))
        svg.append(child)
        y += float(child.attrib['height'].removesuffix('pt'))
    ET.ElementTree(svg).write(OUT / 'figure1abc.svg', encoding='utf-8', xml_declaration=True)
    for doc in docs:
        doc.close()
    result.close()


def noncore_addition_shares(series, sensitivity):
    """Compare added capacity, rather than the non-core share of total stock."""
    rows = []
    for region in REGIONS:
        regional = series[series.region.eq(region)]
        def stock(scenario, period):
            return regional[regional.scenario.eq(scenario) & regional.period.eq(period)].groupby('zone').capacity_mw.sum()
        baseline = stock('reference', str(AS_OF))
        for role, start_period, end_period, start, end in [
            ('historical_operating_growth', '2023-12-31', str(AS_OF), stock('historical', '2023'), baseline),
            ('reference_future_additions', str(AS_OF), '2030-12-31', baseline, stock('reference', '2030-12-31')),
        ]:
            additions = end - start
            total = additions.sum()
            outside = additions['noncore']
            assert total > 0 and 0 <= outside <= total
            lower = upper = 100 * outside / total
            timing_ambiguity = 0.0
            if region == 'TH_BANGKOK' and role == 'historical_operating_growth':
                timing = sensitivity[sensitivity.city.eq('bangkok') & sensitivity.period.eq('2023-12-31')].iloc[0]
                timing_ambiguity = timing.timing_upper_MW - timing.timing_lower_MW
                assert total > timing_ambiguity
                upper = 100 * outside / (total - timing_ambiguity)
            assert 0 <= lower <= upper <= 100
            label = f'{lower:.1f}–{upper:.1f}%' if upper - lower > 1e-8 else f'{lower:.1f}%'
            rows.append({'region': region, 'comparison': role, 'start_period': start_period,
                         'end_period': end_period, 'core_added_mw': additions['core'],
                         'noncore_added_mw': outside, 'total_added_mw_selected': total,
                         'start_core_timing_ambiguity_mw': timing_ambiguity,
                         'noncore_share_percent_lower': lower, 'noncore_share_percent_upper': upper,
                         'display_label': label,
                         'basis': 'adopted_nominal_operating_reference' if role == 'historical_operating_growth' else 'conditional_reference_release_path'})
    result = pd.DataFrame(rows)
    result.to_csv(DATA / 'figure1c_noncore_addition_shares.csv', index=False)
    return result


def main():
    series, totals, releases, config, city_series = prepare_data()
    cns.settings.font_sans_serif = ('Liberation Sans', 'DejaVu Sans')
    cns.settings.title_fontsize = 7
    cns.settings.legend_fontsize = 7
    cns.settings.axes_linewidth = 0.5
    cns.settings.verbosity = 0
    fig = cns.figure(width=WIDTH_MM, height=HEIGHT_MM, unit='mm', color_cycle='Nature')
    plt.rcParams.update({'svg.fonttype': 'none', 'pdf.fonttype': 42, 'hatch.linewidth': 0.4})
    colours = {('core', 'operating'): '#d58f6a', ('core', 'future'): '#f2d3c2',
               ('noncore', 'operating'): cns.palettes('Nature')[3], ('noncore', 'future'): '#bfe7f0'}
    # Reflow the three regions vertically without scaling text or line widths.
    from_top = lambda mm: 1 - mm / HEIGHT_MM
    fig.text(2.196 / WIDTH_MM, from_top(3.71), 'c', fontsize=11, fontweight='bold')
    sensitivity = pd.read_csv(DATA / 'history_timing_sensitivity_snapshot.csv')
    addition_shares = noncore_addition_shares(series, sensitivity)
    main_axes = []
    for index, region in enumerate(REGIONS):
        # All three curves use the same physical width and shared date axis.
        width = 0.79
        left = 0.15
        row_top = index * ROW_STEP_MM
        ax = fig.add_axes([left, from_top(row_top + 5.5 + PLOT_HEIGHT_MM),
                           width, PLOT_HEIGHT_MM / HEIGHT_MM],
                          sharex=main_axes[0] if main_axes else None)
        main_axes.append(ax)
        cns.setup_ax(ax)
        ax.set_title(REGION_LABELS[region], fontsize=7, fontweight='bold', pad=3)
        ax.spines[['top', 'right']].set_visible(False)
        ax.tick_params(labelsize=7, length=2.5, pad=3)
        ax.tick_params(axis='x', labelbottom=index == len(REGIONS) - 1)
        ax.set_axisbelow(True)
        ax.grid(axis='y', color='#e2e5e7', linewidth=0.4)
        ax.axvspan(ANCHOR_X, YEAR_X[2030], color='#f7f8f8', zorder=0)
        ax.axvline(ANCHOR_X, color='#7a8389', linestyle=(0, (1, 2)), lw=0.6, zorder=2)
        historical = series[series.region.eq(region) & series.scenario.eq('historical')]
        if region == 'REG_SJB':
            plotted = city_series
            geography_column = 'city'
            geographies = ['singapore', 'johor', 'batam']
        else:
            plotted = series[series.region.eq(region)]
            geography_column = 'zone'
            geographies = ['core', 'noncore']
        zone_for = lambda geography: 'core' if geography in ['singapore', 'core'] else 'noncore'
        def fill_component(x, lower, upper, geography, component):
            is_batam = geography == 'batam'
            ax.fill_between(x, lower, upper, facecolor=colours[zone_for(geography), component],
                            edgecolor='#607681' if is_batam else 'white',
                            linewidth=0.25 if is_batam else 0.3,
                            hatch='......' if is_batam else None, zorder=1)
        hx = np.sort(historical.x.unique())
        bottom = np.zeros(len(hx))
        for geography in geographies:
            selected_history = plotted[plotted.scenario.eq('historical') & plotted[geography_column].eq(geography)]
            values = selected_history.sort_values('x').capacity_mw.to_numpy() / 1000
            fill_component(hx, bottom, bottom + values, geography, 'operating')
            bottom += values
        ax.plot(hx, bottom, color='#292f33', lw=0.9, marker='o', ms=2.2, zorder=5)
        selected = plotted[plotted.scenario.eq('reference')]
        xs = np.sort(selected.x.unique())
        bottom = np.zeros(len(xs))
        for geography in geographies:
            for component in ['operating', 'future']:
                values = selected[selected[geography_column].eq(geography) & selected.component.eq(component)].sort_values('x').capacity_mw.to_numpy() / 1000
                fill_component(xs, bottom, bottom + values, geography, component)
                bottom += values
        endpoint_labels = []
        for path in PATHS:
            selected = totals[totals.region.eq(region) & totals.scenario.eq(path)].sort_values('x')
            ax.plot(selected.x, selected.capacity_mw / 1000, color='#292f33',
                    linestyle=PATH_STYLES[path], lw=1.0 if path == 'reference' else 0.75, zorder=4)
            endpoint = selected.iloc[-1].capacity_mw / 1000
            endpoint_labels.append(endpoint)
        snapshot = totals[totals.region.eq(region) & totals.scenario.eq('reference') & totals.period.eq('2026-10-15')].iloc[0]
        ax.plot(ANCHOR_X, snapshot.capacity_mw / 1000, marker='o', color='#292f33', ms=2.8, zorder=6)
        if region == 'TH_BANGKOK':
            uncertainty = sensitivity[sensitivity.city.eq('bangkok') & sensitivity.period.eq('2023-12-31')].iloc[0]
            ax.errorbar(hx[0], historical[historical.year.eq(2023)].capacity_mw.sum() / 1000,
                        yerr=[[0], [(uncertainty.timing_upper_MW - uncertainty.timing_lower_MW) / 1000]],
                        fmt='none', color='#292f33', capsize=1.5, elinewidth=0.5, zorder=6)
        ymax = totals.loc[totals.region.eq(region), 'capacity_mw'].max() / 1000
        ax.set_ylim(0, ymax * 1.10)
        ax.set_xlim(YEAR_X[2023] - 0.20, YEAR_X[2030] + 0.30)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=3))
        # Separate the three endpoint values in physical points on the shorter
        # plots. Leaders retain the exact connection to the unchanged curves.
        plot_height_pt = PLOT_HEIGHT_MM * 72 / 25.4
        sorted_endpoints = sorted(endpoint_labels)
        label_positions = []
        for endpoint in sorted_endpoints:
            position = endpoint / (ymax * 1.10) * plot_height_pt
            label_positions.append(max(position, label_positions[-1] + 9 if label_positions else 4.5))
        for j in range(len(label_positions) - 1, -1, -1):
            ceiling = plot_height_pt - 4.5 if j == len(label_positions) - 1 else label_positions[j + 1] - 9
            label_positions[j] = min(label_positions[j], ceiling)
        for endpoint, position in zip(sorted_endpoints, label_positions):
            delta = position - endpoint / (ymax * 1.10) * plot_height_pt
            ax.annotate(f'{endpoint:.2f}', (YEAR_X[2030], endpoint), xytext=(-2, delta),
                        textcoords='offset points', ha='right', va='center', fontsize=7,
                        bbox={'facecolor': 'white', 'edgecolor': 'none', 'alpha': 0.85, 'pad': 0.4},
                        arrowprops={'arrowstyle': '-', 'color': '#68747e', 'lw': 0.4}, zorder=7)
        ax.set_xticks([YEAR_X[2023], ANCHOR_X, YEAR_X[2028], YEAR_X[2030]],
                      ['2023', 'OCT 2026', '2028', '2030'])
        if index == 0:
            ax.set_ylabel('IT capacity (GW)', fontsize=7, labelpad=4)
            if WIDTH_MM < 91.5:
                ax.yaxis.label.set_y(0.45)
        if region == 'REG_SJB':
            city_handles = [
                Patch(facecolor=colours['noncore', 'future'], edgecolor='#607681',
                      hatch='......', linewidth=0.25, label='Batam'),
                Patch(facecolor=colours['noncore', 'future'], label='Johor'),
                Patch(facecolor=colours['core', 'operating'], label='Singapore'),
            ]
            ax.legend(handles=city_handles, loc='upper left', bbox_to_anchor=(0.01, 1),
                      frameon=False, fontsize=7, handlelength=0.8, handletextpad=0.3,
                      borderaxespad=0.1, labelspacing=0.2)
    labels = {('core', 'operating'): 'Core · operational', ('core', 'future'): 'Core · future',
              ('noncore', 'operating'): 'Non-core · operational', ('noncore', 'future'): 'Non-core · future'}
    fill_handles = [Patch(facecolor=colours[k], label=labels[k]) for k in COMPONENTS]
    handles = [Line2D([], [], color='#292f33', linestyle=PATH_STYLES[path], lw=1,
                       label=path.capitalize()) for path in PATHS]
    handles.insert(0, Line2D([], [], color='#292f33', marker='o', ms=3, lw=1, label='History'))
    legend = fig.legend(handles=fill_handles + handles, loc='lower center',
                        bbox_to_anchor=(0.52, 0.003), ncol=3, frameon=False,
                        fontsize=7, handlelength=1.4, handletextpad=0.3,
                        columnspacing=0.5, borderaxespad=0.1)
    fig.canvas.draw()
    np.testing.assert_allclose([ax.get_position().width for ax in main_axes], 0.79)
    np.testing.assert_allclose([ax.get_xlim() for ax in main_axes],
                               [main_axes[0].get_xlim()] * 3)
    assert all(main_axes[0].get_shared_x_axes().joined(main_axes[0], ax) for ax in main_axes)
    renderer = fig.canvas.get_renderer()
    for text in [*fig.texts, *legend.get_texts()]:
        bounds = text.get_window_extent(renderer)
        assert fig.bbox.contains(bounds.x0, bounds.y0) and fig.bbox.contains(bounds.x1, bounds.y1), f'Clipped: {text.get_text()}'
    for ax in fig.axes:
        xmin, xmax = sorted(ax.get_xlim())
        ymin, ymax = sorted(ax.get_ylim())
        xlabels = [label for value, label in zip(ax.get_xticks(), ax.get_xticklabels()) if xmin <= value <= xmax]
        ylabels = [label for value, label in zip(ax.get_yticks(), ax.get_yticklabels()) if ymin <= value <= ymax]
        for text in [*xlabels, *ylabels, ax.xaxis.label, ax.yaxis.label, ax.title, *ax.texts]:
            if not text.get_visible() or not text.get_text():
                continue
            bounds = text.get_window_extent(renderer)
            assert fig.bbox.contains(bounds.x0, bounds.y0) and fig.bbox.contains(bounds.x1, bounds.y1), f'Clipped: {text.get_text()}'
    for ext in ['pdf', 'svg', 'png']:
        cns.savefig(OUT / f'figure1c.{ext}', fig=fig, dpi=600, transparent=False, bbox_inches=None)
    with plt.rc_context({'savefig.bbox': None}):
        fig.savefig(OUT / 'figure1c_preview.png', dpi=180, facecolor='white')
    plt.close(fig)
    compose()
    endpoints = totals[totals.period.eq('2030-12-31')]
    manifest = {
        'panel': 'c', 'rendered_on': '2026-10-23', 'region_order': REGIONS, 'region_labels': REGION_LABELS,
        'snapshot_date': str(AS_OF), 'horizon': 2030, 'paths': PATHS,
        'release_rules': config['curve_assumptions'],
        'release_function_source': 'sg_johor_agent_pack_v1.1/src/dc_capacity_curve.py; frozen as scripts/_figure1_phase_timing.py',
        'snapshot_operating_scope': 'Exact panel a/b adopted three-stage perimeter; operating reference is held fixed after snapshot',
        'future_scope': 'Cumulative released additions from construction and planned phases, not remaining pipeline or observed future RFS',
        'reference_fill': 'SJB: Singapore/Johor/Batam each split into operating/future; Bangkok and Tokyo: core/noncore each split into operating/future; reference timing path only',
        'sjb_display': 'City names and swatches inside the upper-left blank area; Johor and Batam retain separate layers, with Batam densely dotted.',
        'region_label_authorization': 'User requested explicit region names on 2026-10-23; compact names added above the three plots',
        'path_lines': 'Regional totals for Slow, Reference and Accelerated; deterministic timing/realisation sensitivities, not confidence intervals or supply-constrained admissions',
        'history': 'Adopted 2023–25 nominal reconstruction and Oct-2026 point restricted to current operating projects; BW unverified 24 MW excluded; historical sums close exactly to the operating snapshot by core/noncore',
        'historical_2023_Bangkok_sensitivity': 'P002 2 MW timing ambiguity retained as one-sided interval and in source table',
        'core_source': 'administrative_core_zone from adopted phase/history rows; same Singapore/BMA/23-wards definitions as panel b',
        'noncore_addition_share_definition': '100 * noncore added capacity / (core + noncore added capacity), comparing 2023 year-end to Oct-2026 operating reference, and Oct-2026 to 2030 reference-path stock',
        'noncore_addition_shares': addition_shares.to_dict('records'),
        'addition_share_display': 'Omitted at user request; calculations retained in figure1c_noncore_addition_shares.csv for audit only',
        'legend': {'bottom': [labels[k] for k in COMPONENTS] + ['History', 'Slow', 'Reference', 'Accelerated'],
                   'city_names': 'Inside SJB plot only; no duplicate Batam entry in bottom legend'},
        'canvas_mm': [WIDTH_MM, HEIGHT_MM], 'composite_canvas_mm': [LEFT_WIDTH_MM, 83 + 94 + HEIGHT_MM],
        'regional_layout': 'one column, three rows; SJB, Bangkok–EEC, Greater Tokyo from top to bottom',
        'curve_geometry': {'x_shared': True, 'width_mm': WIDTH_MM * 0.79,
                           'height_mm': PLOT_HEIGHT_MM, 'date_labels': 'bottom curve only'},
        'typography': {'font_family': 'Liberation Sans', 'text_pt': 7,
                       'panel_letter_pt': 11, 'axes_linewidth_pt': 0.5},
        'component_colours': {f'{z}_{c}': colours[z, c] for z, c in COMPONENTS},
        'checks': {'phase_capacity_conserved_in_each_path': True, 'snapshot_matches_panel_a_operational': True,
                   'curves_share_x_and_equal_widths': True,
                   'history_closes_to_snapshot_by_zone': True,
                   'sjb_city_series_recombines_to_original_zone_series': True,
                   'noncore_addition_shares_valid_and_timing_interval_retained': True,
                   'path_totals_monotonic_and_within_total_pool': True, 'text_bounds_checked': True},
        'endpoints_2030': endpoints.drop(columns='x').to_dict('records'),
        'input_sha256': {name: digest(DATA / name) for name in ['phase_capacity_input_snapshot.csv', 'capacity_history_input_snapshot.csv',
                                                               'history_timing_sensitivity_snapshot.csv', 'phase_curve_config_snapshot.json']},
        'timing_source_sha256': digest(ROOT / 'scripts/_figure1_phase_timing.py'),
        'output_sha256': {f'figure1{panel}.{ext}': digest(OUT / f'figure1{panel}.{ext}') for panel in ['c', 'abc'] for ext in ['pdf', 'svg', 'png']},
    }
    (DATA / 'figure1c_provenance.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print('2030 conditional capacity (MW):')
    print(endpoints.pivot(index='region', columns='scenario', values='capacity_mw').to_string())
    print(f'Rendered Figure 1c and Figure 1a–c: {OUT}')


if __name__ == '__main__':
    main()
