"""Draw the regional water comparisons and supplementary electricity figure."""

from pathlib import Path
from runpy import run_path


HERE = Path(__file__).resolve().parent
ORIGINAL = HERE / "inputs"
_service = run_path(str(ORIGINAL / "service_panels.py"))
read_csv = _service["read_csv"]
text = _service["text"]
scale = _service["scale"]
axis = _service["axis"]
horizontal_bar = _service["horizontal_bar"]
WATER_SOURCE = HERE / "water_complaints_plot_data.csv"
TOKYO_BENCHMARK_INPUTS = HERE / "greater_tokyo_benchmark_inputs.csv"
POWER_SOURCE = ORIGINAL / "SI_electricity_interruptions_data.csv"
ORIGINAL_WATER_SOURCE, ORIGINAL_POWER_SOURCE = _service["WATER_SOURCE"], _service["POWER_SOURCE"]
REGIONS, POWER_FIELDS = _service["REGIONS"], _service["POWER_FIELDS"]
BLUE, GREY, AVERAGE, SUBTLE = (_service[key] for key in ("BLUE", "GREY", "AVERAGE", "SUBTLE"))

POWER_SIZE = (52, 51.5)
WATER_TOPS = (0, 27.8, 58.8)
WATER_BLOCKS = (
    ((0, 3.5, 7), "Outage complaints per 1,000 residents"),
    ((0, 5, 10), "Water-quantity complaints per 1,000 registered residents"),
    ((0, 0.25, 0.5), "Water-service complaints per 1,000 accounts (FY2024)"),
)
POWER_BLOCKS = (
    (
        (("PLN Batam", "Batam"), ("Johor", "Johor"), ("Singapore", "Singapore")),
        (120, 3), 14.8,
    ),
    (
        (("MEA", "MEA"), ("PEA overall", "PEA overall")),
        (20, 1.2), 29.8,
    ),
    (
        (("Tokyo low-voltage", "Tokyo-area grid"),),
        (8, 0.1), 41.55,
    ),
)


def canvas(fig):
    width, height = fig.get_size_inches() * 25.4
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()
    return ax


def draw_water(fig):
    """Draw three stacked regional comparisons with a pooled comparison for four Tokyo-area utilities."""
    rows = read_csv(WATER_SOURCE)
    ax = canvas(fig)
    left, right = 1.6, fig.get_size_inches()[0] * 25.4 - 1.6
    plot_left, plot_right = 31.0, right - 10.4
    row_spacing = 4.8
    observations = 0
    benchmarks = {}
    for region, top, (ticks, metric) in zip(REGIONS, WATER_TOPS, WATER_BLOCKS, strict=True):
        local = [row for row in rows if row["region"] == region]
        observed = [row for row in local if row["role"] != "average"]
        observed.sort(key=lambda row: row["role"] != "dc_concentration")
        observations += len(observed)
        text(ax, left, top + 10.8, region, size=7.4, bold=True)
        text(ax, left, top + 14.1, metric, size=6.4, colour=SUBTLE)
        first = top + 19.5
        grid_top = first - 1.6
        baseline = first + row_spacing * (len(observed) - 1) + 2.6
        axis(ax, plot_left, plot_right, ticks, grid_top, baseline)
        benchmark, = (row for row in local if row["role"] == "average")
        benchmark_value = float(benchmark["rate"]) if benchmark["rate"] else None
        benchmarks[region] = {
            "coverage": benchmark["coverage"],
            "period": benchmark["period"],
            "rate": benchmark_value,
        }
        if benchmark_value is None:
            text(ax, right, top + 10.8, "Regional average unavailable",
                 size=6.3, align="right", colour=SUBTLE)
        else:
            approximate = "" if benchmark["complaints"] else "≈"
            text(ax, right, top + 10.8, f"{benchmark['label']} {approximate}{benchmark_value:.2f}",
                 size=6.3, align="right", colour=AVERAGE)
            average_x = scale(plot_left, plot_right, benchmark_value, ticks[-1])
            ax.plot([average_x, average_x], [grid_top, baseline], color=AVERAGE,
                    lw=0.75, ls=(0, (3, 2)), zorder=3)
        for index, row in enumerate(observed):
            y = first + row_spacing * index
            marked = row["role"] == "dc_concentration" or row["label"] == "Chiba Pref. Waterworks"
            value = float(row["rate"])
            text(ax, left, y, row["label"], size=6.7, bold=marked)
            horizontal_bar(ax, y, value, ticks[-1], plot_left, plot_right, BLUE if marked else GREY)
            approximate = "≈" if row["role"] == "estimated_others" else ""
            text(ax, right, y, f"{approximate}{value:.2f}", size=6.7, align="right", bold=marked)
    assert observations == 10 and set(benchmarks) == set(REGIONS)
    return {"observations": observations,
            "benchmarks": sum(record["rate"] is not None for record in benchmarks.values()),
            "regional_offsets_mm": {region: [left, top] for region, top in zip(REGIONS, WATER_TOPS, strict=True)},
            "greater_tokyo_scope": "FY2024 retail service areas of Chiba Prefectural Waterworks, Tokyo Waterworks and four pooled providers in Kanagawa and Saitama",
            "greater_tokyo_comparison_benchmark": benchmarks["Greater Tokyo"]}


def draw_power(fig):
    """Compare six networks with two horizontal bar charts in each region."""
    records = {row["series"]: row for row in read_csv(POWER_SOURCE)}
    ax = canvas(fig)
    plots = ((18.4, 26.0, 34.0), (35.4, 44.0, 50.4))
    for (start, stop, _), label in zip(plots, ("Minutes", "Cuts"), strict=True):
        text(ax, (start + stop) / 2, 12.9, label, size=6.7, align="center", bold=True)
    text(ax, 1.6, 9.1, "Per customer per year", size=6.4, colour=SUBTLE)
    selected = []
    for region, (series, maxima, heading_y) in zip(REGIONS, POWER_BLOCKS, strict=True):
        text(ax, 1.6, heading_y, region, size=7, bold=True)
        first_y, row_spacing = heading_y + 3, 3.05
        baseline = first_y + row_spacing * (len(series) - 1) + 1.10
        for (start, stop, _), maximum in zip(plots, maxima, strict=True):
            axis(ax, start, stop, (0, maximum), first_y - 1.4, baseline)
        for index, (name, label) in enumerate(series):
            row = records[name]
            assert row["region"] == region
            y = first_y + row_spacing * index
            marked = name == "PLN Batam"
            text(ax, 1.6, y, label, size=6.6, bold=marked)
            for (start, stop, number), maximum, field in zip(plots, maxima, POWER_FIELDS, strict=True):
                value = float(row[field])
                assert 0 <= value <= maximum
                width = scale(start, stop, value, maximum) - start
                ax.barh(y, width, left=start, height=1.1, color=BLUE if marked else GREY,
                        linewidth=0, zorder=2)
                text(ax, number, y, f"{value:g}", size=6.4, align="right", bold=marked)
            selected.append(row)
    assert len(selected) == len(records) == 6
    return {
        "observations": len(selected),
        "metrics": len(POWER_FIELDS),
        "metric_maxima_by_region": dict(zip(REGIONS, (block[1] for block in POWER_BLOCKS), strict=True)),
        "reported_periods": {row["series"]: row["period"] for row in selected},
    }
