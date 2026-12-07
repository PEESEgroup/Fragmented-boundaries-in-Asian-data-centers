"""Compact Figure 3 water-complaint and electricity reliability panels."""

import csv
from pathlib import Path


PAPER = Path(__file__).resolve().parents[4]
WATER_SOURCE = (
    PAPER / "archive/figure3f_before_date_removal_bold_first_20261119"
    / "main/figure3/figure3f_complaint_rates.csv"
)
POWER_SOURCE = PAPER / "candidates/figure3fg_dc_concentration_20261119/power_observations.csv"
INK, SUBTLE, RULE = "#273843", "#50616D", "#D8DFE1"
BLUE, GREY, AVERAGE = "#24668F", "#9EAFB9", "#AA5028"
REGIONS = ("SJB", "Bangkok–EEC", "Greater Tokyo")
POWER_FIELDS = ("SAIDI_min_per_customer_year", "SAIFI_interruptions_per_customer_year")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def canvas(fig, width):
    actual_width, actual_height = fig.get_size_inches() * 25.4
    assert abs(actual_width - width) < 0.001 and abs(actual_height - 94) < 0.001
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(94, 0))
    ax.set_axis_off()
    return ax


def text(ax, x, y, label, *, size=7, align="left", bold=False, colour=INK):
    ax.text(x, y, label, ha=align, va="center", fontsize=size, fontfamily="Liberation Sans",
            fontweight="bold" if bold else "normal", color=colour)


def scale(left, right, value, maximum):
    return left + (right - left) * value / maximum


def axis(ax, left, right, ticks, start, end):
    ax.plot([left, right], [end, end], color=SUBTLE, lw=0.5, zorder=1)
    for tick in ticks:
        x = scale(left, right, tick, ticks[-1])
        ax.plot([x, x], [start, end], color=RULE, lw=0.45, zorder=1)
        ax.plot([x, x], [end, end + 0.55], color=SUBTLE, lw=0.5, zorder=1)
        text(ax, x, end + 2.0, f"{tick:g}", size=6.3, align="center", colour=SUBTLE)


def horizontal_bar(ax, y, value, maximum, left, right, colour):
    assert 0 <= value <= maximum
    end = scale(left, right, value, maximum)
    ax.plot([left, end], [y, y], color=colour, lw=2.9, solid_capstyle="butt", zorder=2)


def draw_panel_f(fig):
    """Retain 12 area rates on separate scales and all 3 original benchmarks."""
    rows = read_csv(WATER_SOURCE)
    assert len(rows) == 15
    ax = canvas(fig, 68)
    blocks = (
        (10.6, (0, 3.5, 7), "Outage complaints per 1,000 residents", "Johor average"),
        (35.0, (0, 5, 10), "Water-quantity complaints per 1,000 registered residents", "EEC average"),
        (62.2, (0, 0.75, 1.5), "Water-service complaints per 1,000 water accounts", "19-city avg. (FY23)"),
    )
    plot_left, plot_right = 23.2, 56.1
    for region, (heading, ticks, metric, benchmark_label) in zip(REGIONS, blocks, strict=True):
        local = [row for row in rows if row["region"] == region]
        benchmark, = (row for row in local if row["role"] == "average")
        assert benchmark["label"] == benchmark_label
        observed = [row for row in local if row["role"] != "average"]
        observed.sort(key=lambda row: row["role"] != "dc_concentration")
        benchmark_value = float(benchmark["rate"])
        text(ax, 1.6, heading, region, size=7.4, bold=True)
        text(ax, 66.0, heading, f"{benchmark_label} {benchmark_value:.2f}", size=6.3,
             align="right", colour=AVERAGE)
        text(ax, 1.6, heading + 3.25, metric, size=6.4, colour=SUBTLE)
        first_y = heading + 7.0
        last_y = first_y + 3.55 * (len(observed) - 1)
        end = last_y + 2.4
        axis(ax, plot_left, plot_right, ticks, first_y - 1.6, end)
        average_x = scale(plot_left, plot_right, benchmark_value, ticks[-1])
        ax.plot([average_x, average_x], [first_y - 1.6, end], color=AVERAGE,
                lw=0.75, ls=(0, (3, 2)), zorder=3)
        for index, row in enumerate(observed):
            y = first_y + 3.55 * index
            marked = row["role"] == "dc_concentration"
            value = float(row["rate"])
            prefix = "≈" if region == "Greater Tokyo" and row["role"] == "others" else ""
            text(ax, 1.6, y, row["label"], size=6.7, bold=marked)
            horizontal_bar(ax, y, value, ticks[-1], plot_left, plot_right, BLUE if marked else GREY)
            text(ax, 66.0, y, f"{prefix}{value:.2f}", size=6.7, align="right", bold=marked)
    return {"source": str(WATER_SOURCE.relative_to(PAPER)), "observations": 12, "benchmarks": 3}


def draw_panel_g(fig):
    """Show the same latest six network observations and two metrics per network."""
    records = read_csv(POWER_SOURCE)
    ax = canvas(fig, 70)
    series = (
        (("PLN Batam", "Batam"), ("Johor", "Johor"), ("Singapore", "Singapore")),
        (("MEA", "MEA"), ("PEA overall", "PEA overall")),
        (("Tokyo low-voltage", "Tokyo-area grid"),),
    )
    blocks = (
        (17.6, (0, 60, 120), (0, 1.5, 3), "Batam grid, Johor state and Singapore’s national grid"),
        (44.0, (0, 10, 20), (0, 0.6, 1.2), "MEA covers Bangkok and two provinces\nPEA covers a wider network outside MEA"),
        (68.8, (0, 4, 8), (0, 0.05, 0.1), "Tokyo-area low-voltage network\nTokyo and nearby prefectures"),
    )
    plot = ((22.0, 39.1, 46.1), (48.9, 61.5, 68.4))
    for label, x in (("Minutes without power", 33.55), ("Power cuts", 58.45)):
        text(ax, x, 10.3, label, size=6.7, align="center", bold=True)
        text(ax, x, 13.4, "per customer per year", size=6.4, align="center", colour=SUBTLE)
    selected = []
    for region, names, (heading, duration_ticks, frequency_ticks, scope) in zip(
        REGIONS, series, blocks, strict=True
    ):
        text(ax, 1.6, heading, region, size=7.4, bold=True)
        first_y = heading + 4.2
        end = first_y + 4.25 * (len(names) - 1) + 2.5
        for (left, right, _), ticks in zip(plot, (duration_ticks, frequency_ticks), strict=True):
            axis(ax, left, right, ticks, first_y - 1.65, end)
        for index, (name, label) in enumerate(names):
            row = max((record for record in records if record["series"] == name),
                      key=lambda record: int(record["year"]))
            assert row["region"] == region
            y = first_y + 4.25 * index
            marked = name == "PLN Batam"
            text(ax, 1.6, y, label, size=6.7, bold=marked)
            for (left, right, number_x), ticks, field in zip(
                plot, (duration_ticks, frequency_ticks), POWER_FIELDS, strict=True
            ):
                value = float(row[field])
                horizontal_bar(ax, y, value, ticks[-1], left, right, BLUE if marked else GREY)
                text(ax, number_x, y, f"{value:g}", size=6.4, align="right", bold=marked)
            selected.append(row)
        for line, label in enumerate(scope.splitlines()):
            text(ax, 1.6, end + 6.6 + 3.05 * line, label, size=6.5, colour=SUBTLE)
    assert len(selected) == 6
    return {"source": str(POWER_SOURCE.relative_to(PAPER)), "observations": 6, "metrics": 2,
            "reported_periods": {row["series"]: row["period"] for row in selected}}
