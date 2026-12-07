#!/usr/bin/env python3
"""Render Figure 1a from frozen, existing seven-market capacity data.

Run from any directory: python paper_figures/scripts/plot_figure1a.py
This script does not refresh the research inventory or query live sources.
"""
from pathlib import Path
import hashlib
import json
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT.parent
DATA = Path(os.environ.get('DC_FIGURE1_DATA', ROOT / 'source_data/figure1'))
OUT = Path(os.environ.get('DC_FIGURE1_OUT', ROOT / 'main/figure1'))
LEFT_WIDTH_MM = float(os.environ.get('DC_FIGURE1_LEFT_WIDTH_MM', '183'))
os.environ.setdefault('MPLCONFIGDIR', str(ROOT / '.cache/matplotlib'))
sys.path.insert(0, str(WORK / 'asia_country_dc_20261016/.deps/cnsplots_0_8_0'))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path as MplPath
from matplotlib.ticker import MultipleLocator
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
import cnsplots as cns

# Illustrative city anchors, not facility locations or capacity-weighted centres.
ANCHORS = {
    'REG_SJB': (103.8198, 1.3521, 'Singapore city anchor for combined SJB region'),
    'TH_BANGKOK': (100.5018, 13.7563, 'Bangkok city anchor for BMR and EEC'),
    'JP_TOKYO': (139.6503, 35.6762, 'Tokyo city anchor for one metropolis and three prefectures'),
    'IN_MUMBAI': (72.8777, 19.0760, 'Mumbai city anchor for report market'),
    'ID_JAKARTA': (106.8456, -6.2088, 'Jakarta city anchor for report market'),
    'KR_SEOUL': (126.9780, 37.5665, 'Seoul city anchor for report market'),
    'IN_DELHI_NCR': (77.2090, 28.6139, 'Delhi city anchor for report market'),
}
STUDY = {'REG_SJB', 'TH_BANGKOK', 'JP_TOKYO'}
STAGES = ['Operational_MW', 'Under_construction_MW', 'Planned_MW']
PROJECTION = '+proj=laea +lat_0=20 +lon_0=108 +datum=WGS84 +units=m +no_defs'
SIZE_PER_MW = 0.060  # Matplotlib scatter area parameter, pt^2 per MW.


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def polygon_patch(polygon, **kwargs):
    vertices, codes = [], []
    for ring in [polygon.exterior, *polygon.interiors]:
        xy = np.asarray(ring.coords)
        vertices.extend(xy)
        codes.extend([MplPath.MOVETO] + [MplPath.LINETO] * (len(xy) - 2) + [MplPath.CLOSEPOLY])
    return PathPatch(MplPath(vertices, codes), **kwargs)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(DATA / 'capacity_input_snapshot.csv').sort_values('Total_MW', ascending=False).reset_index(drop=True)
    assert len(df) == 7 and df.market_id.is_unique
    assert set(df.market_id) == set(ANCHORS)
    assert df[STAGES].notna().all().all() and (df[STAGES] >= 0).all().all()
    np.testing.assert_allclose(df[STAGES].sum(axis=1), df.Total_MW, rtol=1e-12)
    df.insert(0, 'rank', np.arange(1, len(df) + 1))
    df['study_region'] = df.market_id.isin(STUDY)
    df['longitude'] = df.market_id.map(lambda key: ANCHORS[key][0])
    df['latitude'] = df.market_id.map(lambda key: ANCHORS[key][1])
    df['anchor_definition'] = df.market_id.map(lambda key: ANCHORS[key][2])
    df['circle_area_pt2'] = SIZE_PER_MW * df.Total_MW
    df.to_csv(DATA / 'figure1a_plot_data.csv', index=False, float_format='%.12g')

    assert cns.__version__ == '0.8.0'
    cns.settings.font_sans_serif = ('Liberation Sans', 'DejaVu Sans')
    cns.settings.title_fontsize = 7
    cns.settings.legend_fontsize = 7
    cns.settings.axes_linewidth = 0.5
    cns.settings.verbosity = 0
    fig = cns.figure(width=LEFT_WIDTH_MM, height=83, unit='mm', color_cycle='Nature')
    plt.rcParams.update({'svg.fonttype': 'none', 'pdf.fonttype': 42, 'axes.unicode_minus': False})
    palette = cns.palettes('Nature')
    # Related future stages share the Nature cyan hue; planned is a pale tint.
    future_rgb = np.asarray(matplotlib.colors.to_rgb(palette[1]))
    planned_colour = matplotlib.colors.to_hex(0.35 * future_rgb + 0.65)
    colours = [palette[3], palette[1], planned_colour]
    bubble_colour, highlight = palette[3], '#252525'
    rank_ax = fig.add_axes([0.174, 0.19, 0.305, 0.735])
    cns.setup_ax(rank_ax)
    rank_ax.spines[['top', 'right', 'left']].set_visible(False)
    rank_ax.tick_params(axis='y', length=0, pad=5, labelsize=7)
    rank_ax.tick_params(axis='x', labelsize=7, length=2.5)
    rank_ax.set_axisbelow(True)
    rank_ax.grid(axis='x', color='#e4e5e7', linewidth=0.4)
    y = np.arange(len(df))
    left = np.zeros(len(df))
    for column, colour in zip(STAGES, colours):
        rank_ax.barh(y, df[column] / 1000, left=left, height=0.55, color=colour, linewidth=0)
        left += df[column].to_numpy() / 1000
    labels = ['Singapore–Johor–\nBatam' if key == 'REG_SJB' else name for key, name in zip(df.market_id, df.Region)]
    rank_ax.set_yticks(y, labels)
    for label, is_study in zip(rank_ax.get_yticklabels(), df.study_region):
        label.set_fontweight('bold' if is_study else 'normal')
    rank_ax.set_ylim(len(df) - 0.48, -0.52)
    rank_ax.set_xlim(0, 15.8)
    rank_ax.set_xticks([0, 5, 10, 15])
    rank_ax.xaxis.set_minor_locator(MultipleLocator(2.5))
    rank_ax.set_xlabel('IT capacity (GW)', fontsize=7, labelpad=4)
    for index, row in df.iterrows():
        rank_ax.text(row.Total_MW / 1000 + 0.22, index, f'{row.Total_MW / 1000:.2f}', va='center', fontsize=7)

    # Both components belong to panel a; there is only one panel letter.
    fig.text(0.012, 0.947, 'a', fontsize=11, fontweight='bold')
    stage_handles = [Patch(facecolor=c, edgecolor='none', label=n) for c, n in zip(colours, ['Operational', 'Under construction', 'Planned'])]
    fig.legend(handles=stage_handles, loc='lower left', bbox_to_anchor=(0.045, 0.005), ncol=3,
               frameon=False, fontsize=7, handlelength=1.15, handletextpad=0.45, columnspacing=1.1)

    map_ax = fig.add_axes([0.512, 0.105, 0.478, 0.855])
    project = Transformer.from_crs('EPSG:4326', PROJECTION, always_xy=True).transform
    features = json.loads((DATA / 'asia_basemap.geojson').read_text())['features']
    for feature in features:
        geometry = transform(project, shape(feature['geometry']))
        polygons = list(geometry.geoms) if geometry.geom_type == 'MultiPolygon' else [geometry]
        for polygon in polygons:
            map_ax.add_patch(polygon_patch(polygon, facecolor='#eeefef', edgecolor='#c0c4c7', linewidth=0.32, zorder=1))
    # Equal projected x/y scale avoids stretching the map.
    map_ax.set_xlim(-4.05e6, 4.40e6)
    map_ax.set_ylim(-3.55e6, 3.22e6)
    map_ax.set_aspect('equal')
    map_ax.set_axis_off()
    x, yy = project(df.longitude.to_numpy(), df.latitude.to_numpy())
    df['projected_x_m'], df['projected_y_m'] = x, yy
    map_ax.scatter(x, yy, s=df.circle_area_pt2, facecolor=bubble_colour, alpha=0.65,
                   edgecolors='none', zorder=3)
    # A separate edge preserves exact proportional fill area for every region.
    study_mask = df.study_region.to_numpy()
    map_ax.scatter(x[study_mask], yy[study_mask], s=df.loc[study_mask, 'circle_area_pt2'],
                   facecolors='none', edgecolors=highlight, linewidths=0.9, zorder=4)
    placements = {
        'REG_SJB': (-12, 21, 'right', 'Singapore–Johor–\nBatam'),
        'TH_BANGKOK': (13, 9, 'left', 'Bangkok–EEC'),
        'JP_TOKYO': (-2, -22, 'right', 'Greater Tokyo'),
        'IN_MUMBAI': (-6, -18, 'left', 'Mumbai'),
        'ID_JAKARTA': (14, -8, 'left', 'Greater Jakarta'),
        'KR_SEOUL': (-12, 12, 'right', 'Greater Seoul'),
        'IN_DELHI_NCR': (-6, 12, 'left', 'Delhi NCR'),
    }
    annotation_artists = []
    for index, row in df.iterrows():
        dx, dy, align, label = placements[row.market_id]
        annotation_artists.append(map_ax.annotate(label, (x[index], yy[index]), xytext=(dx, dy),
            textcoords='offset points', ha=align, va='center', fontsize=7,
            fontweight='bold' if row.study_region else 'normal',
            arrowprops={'arrowstyle': '-', 'linewidth': 0.45, 'color': '#676d72', 'shrinkA': 2, 'shrinkB': np.sqrt(row.circle_area_pt2) / 2},
            zorder=5))
    # Size key uses the same scatter transform and area constant as the data.
    size_ax = fig.add_axes([0.548, 0.008, 0.315, 0.095])
    # Physical point coordinates keep symbol/text and entry gaps compact while
    # retaining exactly the same circle-area scale as the map.
    size_ax.set_xlim(0, fig.get_figwidth() * 72 * 0.315)
    size_ax.set_ylim(0, 1)
    size_ax.set_axis_off()
    for at, capacity in zip([4, 33, 70], [500, 2500, 10000]):
        size_ax.scatter([at], [0.63], s=SIZE_PER_MW * capacity, facecolors='none', edgecolors=bubble_colour, linewidths=0.55, clip_on=False)
        text_offset = np.sqrt(SIZE_PER_MW * capacity) / 2 + 2
        size_ax.text(at + text_offset, 0.63, f'{capacity / 1000:g}', fontsize=7, va='center')
    size_unit = size_ax.text(99, 0.63, 'GW', fontsize=7, va='center')
    study_handle = Line2D([], [], marker='o', markerfacecolor='none', markeredgecolor=highlight,
                          markeredgewidth=0.9, markersize=6, linestyle='none', label='Study regions')
    fig.legend(handles=[study_handle], loc='upper left', bbox_to_anchor=(0.533, 0.974),
               frameon=True, facecolor='white', edgecolor='none', framealpha=0.92,
               fontsize=7, handlelength=0.8, handletextpad=0.2, borderpad=0.2)

    # Confirm all essential text lies on the canvas at the fixed final size.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    # Centre the visible legend contents, including circles and unit text,
    # on the map rather than centring the wider invisible legend axes.
    key_left = size_ax.transData.transform((4, 0.63))[0] - (np.sqrt(SIZE_PER_MW * 500) / 2 + 0.275) * fig.dpi / 72
    key_right = size_unit.get_window_extent(renderer).x1
    map_centre = (map_ax.bbox.x0 + map_ax.bbox.x1) / 2
    key_position = size_ax.get_position()
    shift = (map_centre - (key_left + key_right) / 2) / fig.bbox.width
    size_ax.set_position([key_position.x0 + shift, key_position.y0, key_position.width, key_position.height])
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    checked_texts = [*rank_ax.get_yticklabels(), *rank_ax.get_xticklabels(), rank_ax.xaxis.label,
                     *rank_ax.texts, *map_ax.texts, *fig.texts, *size_ax.texts]
    for artist in checked_texts:
        extent = artist.get_window_extent(renderer)
        assert fig.bbox.contains(extent.x0, extent.y0) and fig.bbox.contains(extent.x1, extent.y1), f'Clipped text: {artist.get_text()}'
    for extension in ['pdf', 'svg', 'png']:
        cns.savefig(OUT / f'figure1a.{extension}', fig=fig, dpi=600, transparent=False, bbox_inches=None)
    fig.savefig(OUT / 'figure1a_preview.png', dpi=180, facecolor='white')
    plt.close(fig)
    np.testing.assert_allclose(df.circle_area_pt2 / df.Total_MW, SIZE_PER_MW)
    validation = {
        'figure_id': 'figure1', 'panel': 'a', 'rendered_on': '2026-10-21',
        'input_snapshot': 'existing seven-market comparison; no live update',
        'original_capacity_path': 'asia_country_dc_20261016/city_comparison/figure_data_nature_en.csv',
        'capacity_input_sha256': digest(DATA / 'capacity_input_snapshot.csv'),
        'basemap_sha256': digest(DATA / 'asia_basemap.geojson'),
        'basemap_origin': '.venv-gee/lib/python3.11/site-packages/pyogrio/tests/fixtures/naturalearth_lowres/naturalearth_lowres.shp',
        'basemap_description': 'Local Natural Earth low-resolution dataset, clipped to 62–154 E and 17 S–54 N; overview only',
        'map_projection': PROJECTION, 'map_anchor_basis': 'manually specified approximate representative city centres; not facility locations',
        'ranking_metric': 'Operational_MW + Under_construction_MW + Planned_MW',
        'circle_area_pt2_per_mw': SIZE_PER_MW, 'circle_area_scale': 'linear, zero intercept, no minimum size',
        'canvas_mm': [LEFT_WIDTH_MM, 83], 'png_dpi': 600, 'cnsplots_version': cns.__version__,
        'stage_colours': dict(zip(STAGES, colours)),
        'checks': {'seven_unique_markets': True, 'stage_sums_match_totals': True,
                   'circle_area_proportional_to_total': True, 'essential_text_inside_canvas': True,
                   'no_titles_or_notes_in_figure': True},
        'ranking': df[['rank', 'market_id', 'Region', 'Total_MW']].to_dict('records'),
        'output_sha256': {f'figure1a.{extension}': digest(OUT / f'figure1a.{extension}') for extension in ['pdf', 'svg', 'png']},
    }
    (DATA / 'figure1a_provenance.json').write_text(json.dumps(validation, indent=2, ensure_ascii=False) + '\n')
    print(f'Rendered Figure 1a: {OUT}; stage sums, circle scaling and text bounds checked.')


if __name__ == '__main__':
    main()
