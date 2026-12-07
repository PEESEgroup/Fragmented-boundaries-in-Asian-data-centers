#!/usr/bin/env python3
"""Selected operator-brand portfolios across the adopted core/non-core boundary.

No parent-investor consolidation, equity allocation, migration or causal flow.
Run from the workspace: python paper_figures/scripts/plot_figure1d.py
"""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from plot_figure1a import ROOT, DATA, OUT, WORK, LEFT_WIDTH_MM, cns, digest
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd
import pymupdf

WIDTH_MM = LEFT_WIDTH_MM / 2
HEIGHT_MM = 94
GAP_MM = 4
STAGES = ['operating', 'construction', 'planned']
REGIONS = ['REG_SJB', 'TH_BANGKOK', 'JP_TOKYO']
LABELS = ['Singapore–Johor–Batam', 'Bangkok–EEC', 'Greater Tokyo']


def prepare_data():
    config = json.loads((DATA / 'figure1d_operator_mapping.json').read_text())
    phases = pd.read_csv(DATA / 'phase_capacity_input_snapshot.csv')
    phases = phases[phases.included_in_three_stage_comparison].copy()
    assert phases.phase_id.is_unique
    relations = {city: pd.read_csv(DATA / f'{city}_company_relations_snapshot.csv')
                 for city in ['singapore', 'johor', 'batam', 'bangkok', 'tokyo']}
    selected, summaries, audit = [], [], []
    for region in REGIONS:
        assert len(config['operators'][region]) == 2, region
        seen = set()
        for order, operator in enumerate(config['operators'][region]):
            subset = phases[phases.comparison_region_id.eq(region)
                            & phases.operator.isin(operator['aliases'])].copy()
            assert len(subset), operator
            assert not seen.intersection(subset.phase_id)
            seen.update(subset.phase_id)
            assert set(subset.administrative_core_zone) == {'core', 'noncore'}
            # A current core operating reference, not a claim about historic ownership.
            assert subset.loc[subset.administrative_core_zone.eq('core')
                              & subset.stage.eq('operating'), 'capacity_MW'].sum() > 0
            subset['operator_brand'] = operator['label']
            subset['display_order'] = order
            selected.append(subset)
            locations = [('singapore', 'Singapore'), ('johor', 'Johor'), ('batam', 'Batam')] if region == 'REG_SJB' else [('core', 'Core'), ('noncore', 'Non-core')]
            for location, display in locations:
                mask = subset.city.eq(location) if region == 'REG_SJB' else subset.administrative_core_zone.eq(location)
                group = subset[mask]
                for stage in STAGES:
                    rows = group[group.stage.eq(stage)]
                    summaries.append({'region': region, 'operator_brand': operator['label'],
                                      'display_order': order, 'location': location,
                                      'location_label': display, 'stage': stage,
                                      'capacity_mw': rows.capacity_MW.sum(),
                                      'phase_ids': ';'.join(rows.phase_id),
                                      'project_ids': ';'.join(sorted(set(rows.project_id))),
                                      'zero_basis': '' if len(rows) else 'no included capacity in selected snapshot; not an exhaustive absence claim'})
            for (city, project_id), rows in subset.groupby(['city', 'project_id']):
                available = relations[city]
                if city == 'batam':
                    eligible = available.relation_type.isin(['developer_operator', 'project_company_operator', 'campus_developer'])
                else:
                    eligible = available.relation_type.str.contains('operator|brand_name_change', regex=True, na=False)
                matching = available[available.project_id.eq(project_id) & eligible].copy()
                assert len(matching), (city, project_id, 'no operator relationship')
                matching['city'] = city
                matching['operator_brand'] = operator['label']
                matching['capacity_phase_ids'] = ';'.join(rows.phase_id)
                audit.append(matching)
    selected = pd.concat(selected, ignore_index=True)
    assert selected.phase_id.is_unique
    summary = pd.DataFrame(summaries)
    np.testing.assert_allclose(summary.capacity_mw.sum(), selected.capacity_MW.sum(), rtol=1e-12)
    expected = selected.groupby('comparison_region_id').capacity_MW.sum()
    actual = summary.groupby('region').capacity_mw.sum()
    np.testing.assert_allclose(actual.reindex(expected.index), expected)
    selected.to_csv(DATA / 'figure1d_selected_phases.csv', index=False)
    summary.to_csv(DATA / 'figure1d_operator_capacity.csv', index=False)
    pd.concat(audit, ignore_index=True).to_csv(DATA / 'figure1d_relationship_audit.csv', index=False)
    # Report the selected subset, without interpreting it as full operator coverage.
    coverage = phases.groupby('comparison_region_id').agg(all_capacity_mw=('capacity_MW', 'sum'), all_projects=('project_id', 'nunique'))
    included = selected.groupby('comparison_region_id').agg(selected_capacity_mw=('capacity_MW', 'sum'), selected_projects=('project_id', 'nunique'))
    coverage = coverage.join(included)
    coverage.to_csv(DATA / 'figure1d_selected_subset_coverage.csv')
    return config, summary, coverage


def compose():
    """Arrange a/c above b/d with a 2:1 column ratio at physical size."""
    letters = ['a', 'b', 'c', 'd']
    docs = [pymupdf.open(OUT / f'figure1{letter}.pdf') for letter in letters]
    left_width = docs[0][0].rect.width
    right_width = docs[2][0].rect.width
    for letter, doc in zip(letters, docs):
        assert len(doc) == 1, f'Panel {letter} must contain one page'
        expected_width = left_width if letter in 'ab' else right_width
        assert abs(doc[0].rect.width - expected_width) < 0.001, f'Panel {letter} width differs'
    assert abs(left_width - 2 * right_width) < 0.001, 'Column widths must be 2:1'
    assert abs(docs[0][0].rect.height - docs[2][0].rect.height) < 0.001, 'Panels a/c must have equal heights'
    assert abs(docs[1][0].rect.height - docs[3][0].rect.height) < 0.001, 'Panels b/d must have equal heights'
    gap = GAP_MM * 72 / 25.4
    first_row_height = max(docs[i][0].rect.height for i in [0, 2])
    second_row_height = max(docs[i][0].rect.height for i in [1, 3])
    width = left_width + gap + right_width
    height = first_row_height + gap + second_row_height
    positions = [(0, 0), (0, first_row_height + gap),
                 (left_width + gap, 0),
                 (left_width + gap, first_row_height + gap)]
    result = pymupdf.open()
    page = result.new_page(width=width, height=height)
    for doc, (x, y) in zip(docs, positions):
        h = doc[0].rect.height
        page.show_pdf_page(pymupdf.Rect(x, y, x + doc[0].rect.width, y + h), doc, 0)
    result.save(OUT / 'figure1abcd.pdf', garbage=4, deflate=True)
    for dpi, name in [(600, 'figure1abcd.png'), (180, 'figure1abcd_preview.png')]:
        page.get_pixmap(dpi=dpi, alpha=False).save(OUT / name)
    ns = 'http://www.w3.org/2000/svg'
    ET.register_namespace('', ns)
    svg = ET.Element(f'{{{ns}}}svg', {'width': f'{width}pt', 'height': f'{height}pt',
                                    'viewBox': f'0 0 {width} {height}', 'version': '1.1'})
    for letter, doc, (x, y) in zip(letters, docs, positions):
        child = ET.parse(OUT / f'figure1{letter}.svg').getroot()
        svg_width = float(child.attrib['width'].removesuffix('pt'))
        svg_height = float(child.attrib['height'].removesuffix('pt'))
        assert abs(svg_width - doc[0].rect.width) < 0.001, f'Panel {letter} SVG width differs'
        assert abs(svg_height - doc[0].rect.height) < 0.001, f'Panel {letter} SVG/PDF height differs'
        ids = {node.attrib['id']: f'{letter}_{node.attrib["id"]}' for node in child.iter() if 'id' in node.attrib}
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
        child.set('x', str(x))
        child.set('y', str(y))
        child.set('width', str(doc[0].rect.width))
        child.set('height', str(doc[0].rect.height))
        svg.append(child)
    ET.ElementTree(svg).write(OUT / 'figure1abcd.svg', encoding='utf-8', xml_declaration=True)
    for doc in docs:
        doc.close()
    result.close()
    return [round(width * 25.4 / 72, 3), round(height * 25.4 / 72, 3)]


def main():
    config, summary, coverage = prepare_data()
    cns.settings.font_sans_serif = ('Liberation Sans', 'DejaVu Sans')
    cns.settings.legend_fontsize = 7
    cns.settings.axes_linewidth = 0.5
    cns.settings.verbosity = 0
    fig = cns.figure(width=WIDTH_MM, height=HEIGHT_MM, unit='mm', color_cycle='Nature')
    plt.rcParams.update({'svg.fonttype': 'none', 'pdf.fonttype': 42})
    cyan = cns.palettes('Nature')[1]
    colours = [cns.palettes('Nature')[3], cyan,
               mcolors.to_hex(0.35 * np.asarray(mcolors.to_rgb(cyan)) + 0.65)]
    from_top = lambda mm: 1 - mm / HEIGHT_MM
    fig.text(2.196 / WIDTH_MM, from_top(3.71), 'd', fontsize=11, fontweight='bold')
    ax = fig.add_axes([0.19, 14 / HEIGHT_MM, 0.75, 74 / HEIGHT_MM])
    cns.setup_ax(ax)
    ax.spines[['top', 'right', 'left']].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis='x', color='#e4e5e7', linewidth=0.35)
    ax.tick_params(axis='x', labelsize=7, length=2.5, pad=2)
    ax.tick_params(axis='y', labelsize=7, length=0, pad=3)
    largest = summary.groupby(['region', 'operator_brand', 'location']).capacity_mw.sum().max()
    ax.set_xlim(0, largest * 1.20)
    ticks, ticklabels = [], []
    cursor = 0.0
    for index, region in enumerate(REGIONS):
        regional = summary[summary.region.eq(region)]
        for order, operator in enumerate(config['operators'][region]):
            top = cursor
            if cursor > 0:
                ax.axhline(top - 0.65, color='#eef0f2', lw=0.5, zorder=0)
            ax.text(0, top, f"{operator['label']} · {LABELS[index]}", transform=ax.get_yaxis_transform(),
                    fontsize=7, fontweight='bold', ha='left', va='center')
            chosen = regional[regional.operator_brand.eq(operator['label'])]
            locations = chosen[['location', 'location_label']].drop_duplicates().to_records(index=False)
            ys = [top + step for step in range(1, len(locations) + 1)]
            for (location, label), y in zip(locations, ys):
                group = chosen[chosen.location.eq(location)].set_index('stage')
                offset = 0.0
                for stage, fill in zip(STAGES, colours):
                    amount = group.loc[stage, 'capacity_mw']
                    ax.barh(y, amount, left=offset, height=0.56, color=fill, linewidth=0)
                    offset += amount
                # A dash is the selected snapshot's lack of admitted capacity.
                display = f'{offset:.1f}' if offset > 0 else '–'
                ax.text(offset + largest * 0.015, y, display, fontsize=7, ha='left', va='center', color='#303438')
                ticks.append(y)
                ticklabels.append(label)
            cursor += len(locations) + 1.3
    ax.set_ylim(cursor - 0.5, -0.6)
    ax.set_yticks(ticks, ticklabels)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=4, steps=[1, 2, 2.5, 5, 10]))
    ax.set_xlabel('IT capacity (MW)', fontsize=7, labelpad=3)
    legend = fig.legend(handles=[Patch(facecolor=fill, label=label) for fill, label in zip(colours, ['Operational', 'Under construction', 'Planned'])],
                        loc='lower center', bbox_to_anchor=(0.52, 0.005), ncol=3,
                        frameon=False, fontsize=7, handlelength=1.1, handletextpad=0.4, columnspacing=0.9)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    texts = [*fig.texts, *legend.get_texts()]
    for ax in fig.axes:
        texts.extend([ax.title, ax.xaxis.label, *ax.texts, *ax.get_yticklabels()])
        texts.extend(label for value, label in zip(ax.get_xticks(), ax.get_xticklabels()) if 0 <= value <= ax.get_xlim()[1])
    for label in texts:
        bounds = label.get_window_extent(renderer)
        assert fig.bbox.contains(bounds.x0, bounds.y0) and fig.bbox.contains(bounds.x1, bounds.y1), label.get_text()
    for ext in ['pdf', 'svg', 'png']:
        cns.savefig(OUT / f'figure1d.{ext}', fig=fig, dpi=600, transparent=False, bbox_inches=None)
    with plt.rc_context({'savefig.bbox': None}):
        fig.savefig(OUT / 'figure1d_preview.png', dpi=180, facecolor='white')
    plt.close(fig)
    composite_canvas_mm = compose()
    provenance = {
        'panel': 'd', 'drawn_on': '2026-10-23', 'capacity_snapshot_as_of': '2026-10-15',
        'interpretation': 'Selected operator-brand co-presence across core and noncore; not migration, measured capital flows or a census of shared operators',
        'selection_and_aliases': config,
        'geography': 'Singapore core; Johor and Batam noncore. Bangkok entire BMA core. Tokyo 23 wards core. Same as panels a–c.',
        'aggregation': 'Sum included phase capacities once per selected operator brand, geography and stage; no equity allocation and no consolidation through investors',
        'zero_or_dash': 'No included capacity for this selected operator and location in the adopted snapshot, not proof of exhaustive absence',
        'timing': 'Current snapshot brand attribution; operator_at_event_verified is retained in phase audit; no claim of historical operator identity or temporal direction',
        'capacity': 'Same nominal IT reference/proxy as panels a–c; all future pool, including post-2030 references, not released 2030 scenarios or actual load',
        'selected_subset_coverage': coverage.reset_index().to_dict('records'),
        'canvas_mm': [WIDTH_MM, HEIGHT_MM], 'composite_canvas_mm': composite_canvas_mm,
        'regional_layout': 'one plot with a common MW axis; six operator blocks with region names appended',
        'axis_count': 1,
        'common_x_range_mw': [0, float(largest * 1.20)],
        'composition': {'grid': [['a', 'c'], ['b', 'd']], 'gap_mm': GAP_MM,
                        'column_width_ratio': [2, 1],
                        'matched_row_heights_mm': [83, 94],
                        'panel_scale': 1, 'alignment': 'top left within each grid cell'},
        'typography': {'font_family': 'Liberation Sans', 'text_pt': 7,
                       'panel_letter_pt': 11, 'axes_linewidth_pt': 0.5},
        'checks': {'each_selected_phase_counted_once': True, 'selected_brand_has_core_operating_and_noncore_capacity': True,
                   'selected_project_has_operator_relationship': True, 'selected_phase_and_display_sums_match': True, 'text_bounds_checked': True},
        'input_sha256': {name: digest(DATA / name) for name in ['phase_capacity_input_snapshot.csv', 'figure1d_operator_mapping.json',
                           *[f'{city}_company_relations_snapshot.csv' for city in ['singapore', 'johor', 'batam', 'bangkok', 'tokyo']]]},
        'script_sha256': digest(Path(__file__)),
        'output_sha256': {f'figure1{panel}.{ext}': digest(OUT / f'figure1{panel}.{ext}') for panel in ['d', 'abcd'] for ext in ['pdf', 'svg', 'png']},
    }
    (DATA / 'figure1d_provenance.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + '\n')
    print(coverage.to_string())
    print(f'Rendered Figure 1d and Figure 1a–d: {OUT}')


if __name__ == '__main__':
    main()
