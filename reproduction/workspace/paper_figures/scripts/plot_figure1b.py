#!/usr/bin/env python3
"""Map adopted, spatially admitted capacity in three regions; compose Figure 1a–b.

Run: python paper_figures/scripts/plot_figure1b.py
Frozen inputs preserve the exact capacity perimeter of Figure 1a.
"""
from pathlib import Path
import json
import xml.etree.ElementTree as ET

from plot_figure1a import ROOT, DATA, OUT, LEFT_WIDTH_MM, cns, polygon_patch, digest
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, Wedge
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import shape, box
from shapely.ops import transform
import pymupdf

SIZE_PER_MW = 0.26
FIG_HEIGHT_MM = 94
MAP_BOTTOM_MM = 33.6
MAP_HEIGHT_MM = 53.2
REGIONS = {
    'REG_SJB': {'crs': 32648, 'bar_km': 20,
        'spatial_form': 'Cross-border region\nSingapore–Malaysia–Indonesia', 'labels': [
        ('Johor, Malaysia', 103.70, 1.93), ('Singapore', 103.68, 1.29), ('Batam,\nIndonesia', 104.15, 1.035)]},
    'TH_BANGKOK': {'crs': 32647, 'bar_km': 40,
        'spatial_form': 'Within Bangkok–EEC, Thailand\nAcross provincial boundaries', 'labels': [
        ('Bangkok', 100.29, 13.75), ('Pathum Thani', 100.48, 14.30),
        ('Chachoengsao', 101.33, 13.81), ('Chonburi', 101.14, 13.31), ('Rayong', 101.57, 12.76)]},
    'JP_TOKYO': {'crs': 32654, 'bar_km': 20,
        'spatial_form': 'Within Greater Tokyo, Japan\nAcross prefectural boundaries', 'labels': [
        ('Saitama', 139.54, 36.04), ('Tokyo', 139.52, 35.51),
        ('Chiba', 140.24, 35.65), ('Kanagawa', 139.34, 35.33)]},
}
# Administrative label anchors are display positions for aggregate circles,
# never facility coordinates. They are deliberately separate from site inputs.
AREA_ANCHORS = {
    ('johor', 'Johor Bahru'): (103.74, 1.52),
    ('johor', 'Kulai'): (103.60, 1.67),
    ('singapore', 'Singapore'): (103.82, 1.35),
    ('batam', 'Nongsa'): (104.12, 1.17),
    ('batam', 'Batam Kota'): (104.05, 1.13),
    ('bangkok', 'Bangkok'): (100.50, 13.75),
    ('bangkok', 'Chachoengsao'): (101.08, 13.69),
    ('bangkok', 'Chonburi'): (101.15, 13.15),
    ('bangkok', 'Nakhon Pathom'): (100.06, 13.82),
    ('bangkok', 'Nonthaburi'): (100.45, 13.90),
    ('bangkok', 'Pathum Thani'): (100.53, 14.10),
    ('bangkok', 'Rayong'): (101.47, 12.85),
    ('bangkok', 'Samut Prakan'): (100.60, 13.55),
    ('tokyo', 'Chiba'): (140.10, 35.73),
    ('tokyo', 'Kanagawa'): (139.38, 35.45),
    ('tokyo', 'Saitama'): (139.60, 35.99),
    ('tokyo', 'Tokyo'): (139.54, 35.70),
}
ADMIN_INPUTS = {
    'johor': ('johor_admin_phase_snapshot.csv', 'assigned_district'),
    'batam': ('batam_admin_phase_snapshot.csv', 'assigned_district'),
    'bangkok': ('bangkok_admin_phase_snapshot.csv', 'assigned_province'),
    'tokyo': ('tokyo_admin_phase_snapshot.csv', 'assigned_prefecture'),
}


def polygon_parts(geometry):
    if geometry.geom_type == 'Polygon':
        yield geometry
    elif hasattr(geometry, 'geoms'):
        for part in geometry.geoms:
            yield from polygon_parts(part)


def prepare_data():
    phases = pd.read_csv(DATA / 'phase_capacity_input_snapshot.csv')
    sites = pd.read_csv(DATA / 'sites_input_snapshot.csv')
    assert phases.phase_id.is_unique
    assert not sites.duplicated(['city', 'site_id']).any()
    columns = ['city', 'site_id', 'canonical_site_id', 'site_name', 'longitude', 'latitude',
               'admission_by_use', 'location_grade', 'spatial_scope_type']
    phases = phases.merge(sites[columns], on=['city', 'site_id'], how='left',
                          validate='many_to_one', suffixes=('_phase', '_site'), indicator=True)
    assert phases['_merge'].eq('both').all()

    def disposition(row):
        if not row.included_in_three_stage_comparison:
            return 'excluded_from_panel_a_total'
        if row.spatial_scope_type_phase != 'site_or_identity_candidate':
            return 'unsplit_multi_site_or_portfolio'
        if pd.isna(row.longitude_site) or pd.isna(row.latitude_site):
            return 'no_adopted_point'
        admission = json.loads(row.admission_by_use)
        if admission.get('map_display', {}).get('admitted') is not True:
            return 'map_display_not_admitted'
        return 'mapped_approximate_public_location'

    phases['map_disposition'] = phases.apply(disposition, axis=1)
    phases['mapped'] = phases.map_disposition.eq('mapped_approximate_public_location')
    area_lookup = {}
    for city, (filename, field) in ADMIN_INPUTS.items():
        admin = pd.read_csv(DATA / filename)
        assert admin.phase_id.is_unique
        for row in admin.itertuples():
            area_lookup[(city, row.phase_id)] = getattr(row, field)
    phases['local_area'] = [area_lookup.get((r.city, r.phase_id), np.nan) for r in phases.itertuples()]
    phases.loc[phases.city.eq('singapore'), 'local_area'] = 'Singapore'
    phases['location_class'] = np.where(phases.mapped, 'site_reference',
                                        np.where(phases.local_area.notna(), 'area_only', 'region_only'))
    phases.loc[~phases.included_in_three_stage_comparison, 'location_class'] = 'excluded_from_panel_a'
    phases.to_csv(DATA / 'figure1b_phase_disposition.csv', index=False)
    mapped = phases[phases.mapped]
    assert phases.loc[phases.included_in_three_stage_comparison, 'administrative_core_zone'].isin(['core', 'noncore']).all()
    points = mapped.groupby(['comparison_region_id', 'city', 'site_id', 'administrative_core_zone'], as_index=False).agg(
        site_name=('site_name', 'first'), longitude=('longitude_site', 'first'),
        latitude=('latitude_site', 'first'), total_mw=('capacity_MW', 'sum'),
        phase_ids=('phase_id', lambda x: ';'.join(x)), project_ids=('project_id', lambda x: ';'.join(sorted(set(x)))),
        location_grade=('location_grade_site', 'first'),
        map_admission=('admission_by_use', 'first'))
    for stage in ['operating', 'construction', 'planned']:
        totals = mapped[mapped.stage.eq(stage)].groupby(['comparison_region_id', 'city', 'site_id', 'administrative_core_zone']).capacity_MW.sum()
        points[f'{stage}_mw'] = [totals.get((r.comparison_region_id, r.city, r.site_id, r.administrative_core_zone), 0.0) for r in points.itertuples()]
    points['circle_area_pt2'] = points.total_mw * SIZE_PER_MW
    points.to_csv(DATA / 'figure1b_mapped_sites.csv', index=False)

    area_phases = phases[phases.location_class.eq('area_only')]
    areas = area_phases.groupby(['comparison_region_id', 'city', 'local_area', 'administrative_core_zone'], as_index=False).agg(
        total_mw=('capacity_MW', 'sum'), phase_ids=('phase_id', lambda x: ';'.join(x)),
        project_ids=('project_id', lambda x: ';'.join(sorted(set(x)))))
    areas['longitude'] = [AREA_ANCHORS[(r.city, r.local_area)][0] for r in areas.itertuples()]
    areas['latitude'] = [AREA_ANCHORS[(r.city, r.local_area)][1] for r in areas.itertuples()]
    tokyo_core = areas.city.eq('tokyo') & areas.local_area.eq('Tokyo') & areas.administrative_core_zone.eq('core')
    areas.loc[tokyo_core, ['longitude', 'latitude']] = [139.76, 35.68]
    for stage in ['operating', 'construction', 'planned']:
        totals = area_phases[area_phases.stage.eq(stage)].groupby(['comparison_region_id', 'city', 'local_area', 'administrative_core_zone']).capacity_MW.sum()
        areas[f'{stage}_mw'] = [totals.get((r.comparison_region_id, r.city, r.local_area, r.administrative_core_zone), 0.0) for r in areas.itertuples()]
    areas['circle_area_pt2'] = areas.total_mw * SIZE_PER_MW
    areas['anchor_basis'] = 'Manually specified approximate administrative label anchor; not a facility or centroid'
    areas.to_csv(DATA / 'figure1b_area_aggregates.csv', index=False)

    reference = pd.read_csv(DATA / 'capacity_input_snapshot.csv').set_index('market_id')
    coverage = []
    for region in REGIONS:
        group = phases[phases.comparison_region_id.eq(region) & phases.included_in_three_stage_comparison]
        shown = points[points.comparison_region_id.eq(region)]
        total = group.capacity_MW.sum()
        located = group.loc[group.mapped, 'capacity_MW'].sum()
        area_only = group.loc[group.location_class.eq('area_only'), 'capacity_MW'].sum()
        region_only = group.loc[group.location_class.eq('region_only'), 'capacity_MW'].sum()
        np.testing.assert_allclose(located + area_only + region_only, total, rtol=1e-12)
        np.testing.assert_allclose(areas.loc[areas.comparison_region_id.eq(region), 'total_mw'].sum(), area_only, rtol=1e-12)
        np.testing.assert_allclose(total, reference.loc[region, 'Total_MW'], rtol=1e-12)
        np.testing.assert_allclose(shown.total_mw.sum(), located, rtol=1e-12)
        for stage, column in [('operating', 'Operational_MW'), ('construction', 'Under_construction_MW'), ('planned', 'Planned_MW')]:
            np.testing.assert_allclose(group.loc[group.stage.eq(stage), 'capacity_MW'].sum(), reference.loc[region, column], rtol=1e-12)
        coverage.append({'region': region, 'total_mw': total, 'site_reference_mw': located,
                         'area_only_mw': area_only, 'region_only_mw': region_only,
                         'site_reference_percent': 100 * located / total,
                         'area_only_percent': 100 * area_only / total,
                         'subregional_display_percent': 100 * (located + area_only) / total,
                         'mapped_site_records': len(shown),
                         'mapped_phases': int(group.mapped.sum()), 'included_phases': len(group)})
    coverage = pd.DataFrame(coverage).set_index('region')
    coverage.to_csv(DATA / 'figure1b_coverage.csv')
    core_stage = phases[phases.included_in_three_stage_comparison].groupby(['comparison_region_id', 'administrative_core_zone', 'stage'], as_index=False).agg(
        capacity_mw=('capacity_MW', 'sum'), phase_ids=('phase_id', lambda x: ';'.join(x)))
    core_stage.to_csv(DATA / 'figure1b_core_stage_capacity.csv', index=False)
    return points, areas, coverage, core_stage


def compose():
    """Stack the two vector panels without rasterising their map geometry."""
    sources = [pymupdf.open(OUT / f'figure1{panel}.pdf') for panel in ['a', 'b']]
    combined = pymupdf.open()
    width = sources[0][0].rect.width
    height = sum(source[0].rect.height for source in sources)
    page = combined.new_page(width=width, height=height)
    y = 0
    for source in sources:
        h = source[0].rect.height
        page.show_pdf_page(pymupdf.Rect(0, y, width, y + h), source, 0)
        y += h
    combined.save(OUT / 'figure1ab.pdf', garbage=4, deflate=True)
    page.get_pixmap(dpi=600, alpha=False).save(OUT / 'figure1ab.png')
    page.get_pixmap(dpi=180, alpha=False).save(OUT / 'figure1ab_preview.png')
    # Prefix SVG IDs and references so independently generated clip paths do not collide.
    ns = 'http://www.w3.org/2000/svg'
    ET.register_namespace('', ns)
    svg = ET.Element(f'{{{ns}}}svg', {'width': f'{width}pt', 'height': f'{height}pt',
                                    'viewBox': f'0 0 {width} {height}', 'version': '1.1'})
    y = 0
    for letter in ['a', 'b']:
        child = ET.parse(OUT / f'figure1{letter}.svg').getroot()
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
        child.set('x', '0')
        child.set('y', str(y))
        svg.append(child)
        y += float(child.attrib['height'].removesuffix('pt'))
    ET.ElementTree(svg).write(OUT / 'figure1ab.svg', encoding='utf-8', xml_declaration=True)
    for source in sources:
        source.close()
    combined.close()


def main():
    points, areas, coverage, core_stage = prepare_data()
    cns.settings.font_sans_serif = ('Liberation Sans', 'DejaVu Sans')
    cns.settings.title_fontsize = 7
    cns.settings.legend_fontsize = 7
    cns.settings.axes_linewidth = 0.5
    cns.settings.verbosity = 0
    fig = cns.figure(width=LEFT_WIDTH_MM, height=FIG_HEIGHT_MM, unit='mm', color_cycle='Nature')
    plt.rcParams.update({'svg.fonttype': 'none', 'pdf.fonttype': 42})
    colour = cns.palettes('Nature')[3]
    future_colour = cns.palettes('Nature')[1]
    planned_colour = matplotlib.colors.to_hex(0.35 * np.asarray(matplotlib.colors.to_rgb(future_colour)) + 0.65)
    bar_stage_colours = {'operating': colour, 'construction': future_colour, 'planned': planned_colour}
    core_colour, noncore_colour = '#f2d3c2', '#e5e8eb'
    core_features = {f['properties']['region']: f for f in json.loads((DATA / 'figure1b_core_boundaries.geojson').read_text())['features']}
    metadata = json.loads((DATA / 'figure1b_basemap_sources.json').read_text())
    fig.text(0.012, 0.947, 'b', fontsize=11, fontweight='bold')
    for index, (region, config) in enumerate(REGIONS.items()):
        left = 0.055 + index * 0.316
        ax = fig.add_axes([left, MAP_BOTTOM_MM / FIG_HEIGHT_MM, 0.285, MAP_HEIGHT_MM / FIG_HEIGHT_MM])
        ax.set_title(config['spatial_form'], fontsize=7, pad=4, linespacing=1.15)
        tr = Transformer.from_crs(4326, config['crs'], always_xy=True).transform
        extent = metadata[region]['extent']
        projected_box = transform(tr, box(*extent))
        xmin, ymin, xmax, ymax = np.array(projected_box.bounds) / 1000
        # Pad geographic bounds to a shared physical frame without distorting
        # distances, so the three maps align along their upper and lower edges.
        aspect = (LEFT_WIDTH_MM * 0.285) / MAP_HEIGHT_MM
        centre_x, centre_y = (xmin + xmax) / 2, (ymin + ymax) / 2
        span_x = max(xmax - xmin, (ymax - ymin) * aspect)
        span_y = span_x / aspect
        xmin, xmax = centre_x - span_x / 2, centre_x + span_x / 2
        ymin, ymax = centre_y - span_y / 2, centre_y + span_y / 2
        for feature in json.loads((DATA / f'{region}_basemap.geojson').read_text())['features']:
            geometry = transform(lambda x, y, z=None: tuple(v / 1000 for v in tr(x, y)), shape(feature['geometry']))
            for polygon in polygon_parts(geometry):
                ax.add_patch(polygon_patch(polygon, facecolor=noncore_colour, edgecolor='#bac0c4', linewidth=0.38, zorder=1))
        core_geometry = transform(lambda x, y, z=None: tuple(v / 1000 for v in tr(x, y)), shape(core_features[region]['geometry']))
        for polygon in polygon_parts(core_geometry):
            ax.add_patch(polygon_patch(polygon, facecolor=core_colour, edgecolor='#bb9580', linewidth=0.5, zorder=2))
        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        ax.set_aspect('equal', adjustable='box')
        ax.set_facecolor('white')
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(True)
            spine.set_linewidth(0.4)
            spine.set_edgecolor('#c8cdd1')
        group = points[points.comparison_region_id.eq(region)].sort_values('total_mw', ascending=False)
        x, y = tr(group.longitude.to_numpy(), group.latitude.to_numpy())
        assert ((np.asarray(x) / 1000 >= xmin) & (np.asarray(x) / 1000 <= xmax)).all()
        assert ((np.asarray(y) / 1000 >= ymin) & (np.asarray(y) / 1000 <= ymax)).all()
        area_group = areas[areas.comparison_region_id.eq(region)].sort_values('total_mw', ascending=False)
        area_x, area_y = tr(area_group.longitude.to_numpy(), area_group.latitude.to_numpy())
        assert ((np.asarray(area_x) / 1000 >= xmin) & (np.asarray(area_x) / 1000 <= xmax)).all()
        assert ((np.asarray(area_y) / 1000 >= ymin) & (np.asarray(area_y) / 1000 <= ymax)).all()
        # Use one symbol style for both source-location supports. Stage alone
        # controls colour; each pie has a radius proportional to sqrt(capacity).
        symbols = pd.concat([group, area_group], ignore_index=True).sort_values('total_mw', ascending=False)
        km_per_pt = (xmax - xmin) / (ax.get_position().width * fig.get_figwidth() * 72)
        for symbol in symbols.itertuples():
            xx, yy = tr(symbol.longitude, symbol.latitude)
            radius = np.sqrt(symbol.total_mw * SIZE_PER_MW) / 2 * km_per_pt
            operating_angle = 360 * symbol.operating_mw / symbol.total_mw
            for start, end, fill in [(90, 90 + operating_angle, colour), (90 + operating_angle, 450, future_colour)]:
                if end > start + 1e-10:
                    ax.add_patch(Wedge((xx / 1000, yy / 1000), radius, start, end,
                                      facecolor=fill, edgecolor='white', linewidth=0.18, alpha=0.88, zorder=3))
        for label, lon, lat in config['labels']:
            xx, yy = tr(lon, lat)
            ax.text(xx / 1000, yy / 1000, label, fontsize=7, ha='center', va='center',
                    color='#303438', zorder=5,
                    bbox={'facecolor': 'white', 'alpha': 0.82, 'edgecolor': 'none', 'pad': 0.6})
        span_x, span_y = xmax - xmin, ymax - ymin
        x0, y0 = xmin + span_x * 0.065, ymin + span_y * 0.075
        length = config['bar_km']
        ax.plot([x0, x0 + length], [y0, y0], color='#333333', lw=0.9, zorder=6)
        ax.text(x0 + length / 2, y0 + span_y * 0.035, f'{length} km', fontsize=7,
                ha='center', va='bottom', zorder=6)
        ax.annotate('N', xy=(0.93, 0.84), xytext=(0.93, 0.94), xycoords='axes fraction',
                    ha='center', va='center', fontsize=7,
                    arrowprops={'arrowstyle': '<|-', 'lw': 0.55, 'color': '#666666'})
        bar = fig.add_axes([left + 0.065, 0.23, 0.21, 0.11])
        cns.setup_ax(bar)
        bar.spines[['top', 'right', 'left']].set_visible(False)
        bar.tick_params(axis='y', length=0, labelsize=7, pad=3)
        bar.tick_params(axis='x', labelsize=7, length=2, pad=2)
        bar.grid(axis='x', color='#e4e5e7', linewidth=0.35)
        bar.set_axisbelow(True)
        row = coverage.loc[region]
        regional = core_stage[core_stage.comparison_region_id.eq(region)]
        core_mw = regional.loc[regional.administrative_core_zone.eq('core'), 'capacity_mw'].sum()
        noncore_mw = regional.loc[regional.administrative_core_zone.eq('noncore'), 'capacity_mw'].sum()
        np.testing.assert_allclose(core_mw + noncore_mw, row.total_mw, rtol=1e-12)
        totals = []
        for y_position, zone in enumerate(['core', 'noncore']):
            offset = 0.0
            for stage, fill in bar_stage_colours.items():
                amount = regional.loc[regional.administrative_core_zone.eq(zone) & regional.stage.eq(stage), 'capacity_mw'].sum() / 1000
                bar.barh([y_position], [amount], left=[offset], height=0.55, color=fill, linewidth=0)
                offset += amount
            totals.append(offset)
        longest = max(totals)
        for y_position, total in enumerate(totals):
            bar.text(total + longest * 0.025, y_position, f'{total:.2f}', ha='left', va='center', fontsize=7)
        bar.set_xlim(0, longest * 1.32)
        bar.set_ylim(1.55, -0.55)
        bar.set_yticks([0, 1], ['Core', 'Non-core'])
        bar.xaxis.set_major_locator(MaxNLocator(nbins=4, steps=[1, 2, 2.5, 5, 10]))
        bar.set_xlabel('IT capacity (GW)', fontsize=7, labelpad=3)

    fig.legend(handles=[Patch(facecolor=bar_stage_colours[s], label=label) for s, label in
                        [('operating', 'Operational'), ('construction', 'Under construction'), ('planned', 'Planned')]],
               loc='lower left', bbox_to_anchor=(0.055, 0.065), frameon=False, ncol=3,
               fontsize=7, handlelength=1.1, handletextpad=0.4, columnspacing=0.9)
    fig.legend(handles=[Line2D([], [], marker='o', linestyle='none', markersize=5,
                              color=future_colour, label='Under construction / planned')],
               loc='lower left', bbox_to_anchor=(0.62, 0.065), frameon=False,
               fontsize=7, handlelength=1.1, handletextpad=0.4)
    fig.legend(handles=[Patch(facecolor=core_colour, label='Core'), Patch(facecolor=noncore_colour, label='Non-core')],
               loc='lower left', bbox_to_anchor=(0.14, 0.004), frameon=False, ncol=2,
               fontsize=7, handlelength=1.1, handletextpad=0.4, columnspacing=0.9)
    key = fig.add_axes([0.62, 0.012, 0.34, 0.08])
    key.set_xlim(0, fig.get_figwidth() * 72 * 0.34)
    key.set_ylim(0, 1)
    key.set_axis_off()
    for at, capacity in zip([5, 38, 81], [50, 200, 1000]):
        key.scatter([at], [0.40], s=SIZE_PER_MW * capacity, facecolor=colour, alpha=0.72,
                    linewidths=0.25, edgecolors='white', clip_on=False)
        key.text(at + np.sqrt(SIZE_PER_MW * capacity) / 2 + 3, 0.40, f'{capacity:,}', fontsize=7, va='center')
    key.text(112, 0.40, 'MW', fontsize=7, va='center')

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for ax in fig.axes:
        for text in [ax.title, *ax.texts]:
            if not text.get_text():
                continue
            bounds = text.get_window_extent(renderer)
            assert fig.bbox.contains(bounds.x0, bounds.y0) and fig.bbox.contains(bounds.x1, bounds.y1), f'Clipped: {text.get_text()}'
    for extension in ['pdf', 'svg', 'png']:
        cns.savefig(OUT / f'figure1b.{extension}', fig=fig, dpi=600, transparent=False, bbox_inches=None)
    with plt.rc_context({'savefig.bbox': None}):
        fig.savefig(OUT / 'figure1b_preview.png', dpi=180, facecolor='white')
    plt.close(fig)
    compose()
    provenance = {
        'panel': 'b', 'drawn_on': '2026-10-21', 'capacity_snapshot_as_of': '2026-10-15',
        'capacity_basis': 'Same adopted three-stage nominal IT references and exclusions as panel a',
        'location_basis': 'Best available of explicit map_display site reference, adopted administrative assignment, or regional membership only',
        'aggregation': 'Disjoint phase partition: site sums first; remaining known-area phases aggregated per city and area; remainder region-only',
        'exclusions': ['Not included in panel a capacity perimeter; all included capacity remains in one location class'],
        'circle_area_pt2_per_mw': SIZE_PER_MW,
        'circle_scale_note': 'Common linear area scale across all three b maps; differs from overview panel a',
        'visible_colour_encoding': {'Operational': 'operating', 'Under construction / planned': 'construction + planned'},
        'visible_geography_encoding': {'Core': core_colour, 'Non-core': noncore_colour},
        'spatial_form_labels': {region: config['spatial_form'] for region, config in REGIONS.items()},
        'spatial_form_label_authorization': 'User requested international versus within-region administrative boundary forms on 2026-10-23; concise geographic reading labels override the default against panel titles',
        'core_definitions': {region: f['properties']['core_definition'] for region, f in core_features.items()},
        'core_membership_source': 'administrative_core_zone from frozen adopted phase records; not reclassified from approximate points',
        'bar_definition': 'Two absolute-capacity stacked bars per region: core and non-core, split into operating, construction and planned; x axis in GW with independent regional ranges; labels are zone totals',
        'bar_stage_colours': bar_stage_colours,
        'area_anchor_note': 'Identical stage-coloured symbols are used for site references and administrative label aggregates; support distinctions remain in audit tables only',
        'core_stage_capacity': core_stage.drop(columns='phase_ids').to_dict('records'),
        'coverage': coverage.reset_index().to_dict('records'),
        'basemaps': metadata, 'regional_crs': {k: f'EPSG:{v["crs"]}' for k, v in REGIONS.items()},
        'canvas_mm': [LEFT_WIDTH_MM, FIG_HEIGHT_MM], 'composite_canvas_mm': [LEFT_WIDTH_MM, 83 + FIG_HEIGHT_MM],
        'checks': {'each_total_and_stage_matches_panel_a': True, 'mapped_points_reconcile_to_coverage': True,
                   'all_mapped_centres_inside_extent': True, 'all_text_inside_canvas': True},
        'input_sha256': {name: digest(DATA / name) for name in ['phase_capacity_input_snapshot.csv', 'sites_input_snapshot.csv',
                                                               *[item[0] for item in ADMIN_INPUTS.values()]]},
        'basemap_sha256': {f'{region}_basemap.geojson': digest(DATA / f'{region}_basemap.geojson') for region in REGIONS},
        'core_boundary_sha256': digest(DATA / 'figure1b_core_boundaries.geojson'),
        'output_sha256': {f'figure1{panel}.{ext}': digest(OUT / f'figure1{panel}.{ext}') for panel in ['b', 'ab'] for ext in ['pdf', 'svg', 'png']},
    }
    (DATA / 'figure1b_provenance.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + '\n')
    print(coverage.to_string())
    print(f'Rendered Figure 1b and composite Figure 1a–b: {OUT}')


if __name__ == '__main__':
    main()
