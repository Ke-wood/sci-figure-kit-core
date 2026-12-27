"""Special-case figures rebuilt from raw observations and saved statistics."""
from __future__ import annotations

import csv
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection


PRIMARY = "#0072B2"
SECONDARY = "#D55E00"
THEME = (PRIMARY, SECONDARY)

LINE_COLOR = "#4B5563"
AXIS_COLOR = "#374151"
GRID_COLOR = "#E5E7EB"
ZERO_COLOR = "#6B7280"
TEXT_COLOR = "#111827"

FIGURE_WIDTH_MM = 183.0
FIGURE_HEIGHT_MM = 104.0
DPI = 300

_RANK_TITLES = {
    "kruskal": "Kruskal–Wallis test",
    "wilcoxon": "Wilcoxon signed-rank test",
    "friedman": "Friedman test",
}


def _finite(value, field):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} 不是有效数字") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} 不是有限数字")
    return number


def _integer_text(value):
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return format(number, ".4g")


def _number_text(value, digits=3):
    number = float(value)
    if number == 0.0:
        number = 0.0
    return format(number, f".{digits}g")


def _p_text(value):
    p = float(value)
    if p < 0.001:
        return "p < 0.001"
    return f"p = {p:.3f}"


def _condition_names(request, stats):
    for key in ("source_columns", "columns"):
        columns = request.get(key) if isinstance(request, dict) else None
        if isinstance(columns, (list, tuple)) and len(columns) >= 2:
            first, second = str(columns[-2]), str(columns[-1])
            if first and second:
                return first, second
    first = (stats.get("original_first_label")
             or stats.get("first_label")
             or "Before")
    second = (stats.get("original_second_label")
              or stats.get("second_label")
              or "After")
    return str(first), str(second)


def _equal_value_offsets(values, max_half_span=0.12):
    positions = {}
    for index, value in enumerate(values):
        positions.setdefault(float(value), []).append(index)
    offsets = np.zeros(len(values), dtype=float)
    for indices in positions.values():
        if len(indices) < 2:
            continue
        half_span = min(max_half_span, 0.024 * (len(indices) - 1))
        offsets[indices] = np.linspace(-half_span, half_span, len(indices))
    return offsets


def _padded_limits(values, fraction):
    low = float(np.min(values))
    high = float(np.max(values))
    span = high - low
    scale = max(1.0, abs(low), abs(high))
    if not math.isfinite(span) or span <= 0.0:
        padding = max(0.5, scale * 0.05)
    else:
        padding = max(span * fraction, np.finfo(float).eps * scale)
    return low - padding, high + padding


def paired(request, audit):
    """Draw paired observations and the reported mean difference interval."""
    rows = request.get("rows") if isinstance(request, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("配对图需要原始配对观测")
    stats = audit.get("template_result") if isinstance(audit, dict) else None
    if not isinstance(stats, dict):
        raise ValueError("缺少已保存的配对统计结果")

    identifiers = []
    before = np.empty(len(rows), dtype=float)
    after = np.empty(len(rows), dtype=float)
    for index, row in enumerate(rows):
        if not isinstance(row, (list, tuple)) or len(row) < 3:
            raise ValueError("配对观测应为 id, before, after 三列")
        identifiers.append(str(row[0]))
        before[index] = _finite(row[1], "before")
        after[index] = _finite(row[2], "after")

    n = _integer_text(_finite(stats.get("n", len(rows)), "n"))
    mean_difference = _finite(stats.get("mean_difference"), "mean_difference")
    ci_lower = _finite(stats.get("ci_lower"), "ci_lower")
    ci_upper = _finite(stats.get("ci_upper"), "ci_upper")
    t_statistic = _finite(stats.get("t_statistic"), "t_statistic")
    degrees = _integer_text(_finite(stats.get("df"), "df"))
    p_value = _finite(stats.get("p_value"), "p_value")
    first_name, second_name = _condition_names(request, stats)
    difference_name = f"{second_name} - {first_name}"

    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Microsoft YaHei", "Noto Sans CJK SC", "DejaVu Sans"],
            "font.size": 8.0,
            "axes.labelsize": 8.5,
            "axes.titlesize": 9.0,
            "xtick.labelsize": 8.0,
            "ytick.labelsize": 8.0,
            "axes.edgecolor": AXIS_COLOR,
            "axes.labelcolor": TEXT_COLOR,
            "text.color": TEXT_COLOR,
            "xtick.color": AXIS_COLOR,
            "ytick.color": AXIS_COLOR,
            "axes.linewidth": 0.8,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "xtick.major.size": 2.8,
            "ytick.major.size": 2.8,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
            "axes.unicode_minus": False,
            "text.parse_math": False,
        }
    )

    figure, (pairs_axis, effect_axis) = plt.subplots(
        1,
        2,
        figsize=(FIGURE_WIDTH_MM / 25.4, FIGURE_HEIGHT_MM / 25.4),
        dpi=DPI,
        gridspec_kw={"width_ratios": [1.12, 1.0]},
    )
    figure.patch.set_facecolor("white")
    figure.subplots_adjust(
        left=0.075,
        right=0.98,
        top=0.90,
        bottom=0.255,
        wspace=0.28,
    )

    before_offsets = _equal_value_offsets(before)
    after_offsets = _equal_value_offsets(after)
    pair_segments = [
        [
            (float(before_offsets[index]), float(before[index])),
            (1.0 + float(after_offsets[index]), float(after[index])),
        ]
        for index in range(len(rows))
    ]
    pairs_axis.add_collection(
        LineCollection(
            pair_segments,
            colors=LINE_COLOR,
            linewidths=0.65,
            alpha=0.48,
            zorder=1,
        )
    )
    pairs_axis.scatter(
        before_offsets,
        before,
        s=24,
        marker="o",
        facecolors=PRIMARY,
        edgecolors="white",
        linewidths=0.45,
        zorder=3,
    )
    pairs_axis.scatter(
        1.0 + after_offsets,
        after,
        s=24,
        marker="o",
        facecolors=SECONDARY,
        edgecolors="white",
        linewidths=0.45,
        zorder=3,
    )

    combined = np.concatenate((before, after))
    pairs_axis.set_xlim(-0.28, 1.28)
    pairs_axis.set_ylim(*_padded_limits(combined, 0.08))
    pairs_axis.set_xticks([0.0, 1.0], [first_name, second_name])
    pairs_axis.set_ylabel("Measured value")
    pairs_axis.set_title(
        "A  Within-ID paired observations",
        loc="left",
        fontsize=9.0,
        fontweight="bold",
        pad=6.0,
    )
    pairs_axis.set_axisbelow(True)
    pairs_axis.grid(axis="y", color=GRID_COLOR, linewidth=0.45)
    pairs_axis.spines["top"].set_visible(False)
    pairs_axis.spines["right"].set_visible(False)

    effect_axis.set_axisbelow(True)
    effect_axis.grid(axis="y", color=GRID_COLOR, linewidth=0.45)
    effect_axis.axhline(0.0, color=ZERO_COLOR, linestyle="--", linewidth=0.85, zorder=1)
    effect_axis.errorbar(
        [1.0],
        [mean_difference],
        yerr=[
            [max(0.0, mean_difference - ci_lower)],
            [max(0.0, ci_upper - mean_difference)],
        ],
        fmt="D",
        color=SECONDARY,
        ecolor=SECONDARY,
        elinewidth=1.45,
        capsize=4.0,
        capthick=1.45,
        markersize=6.2,
        markerfacecolor=SECONDARY,
        markeredgecolor="white",
        markeredgewidth=0.65,
        zorder=4,
    )

    effect_values = np.asarray(
        [0.0, mean_difference, ci_lower, ci_upper],
        dtype=float,
    )
    effect_axis.set_xlim(0.55, 1.45)
    effect_axis.set_ylim(*_padded_limits(effect_values, 0.14))
    effect_axis.set_xticks([1.0], [difference_name])
    effect_axis.set_ylabel(f"Difference ({difference_name})")
    effect_axis.set_title(
        "B  Mean paired difference",
        loc="left",
        fontsize=9.0,
        fontweight="bold",
        pad=6.0,
    )
    effect_axis.spines["top"].set_visible(False)
    effect_axis.spines["right"].set_visible(False)

    figure.text(
        0.012,
        0.150,
        f"n = {n} pairs; lines connect the same ID; "
        f"difference = {difference_name}.",
        ha="left",
        va="bottom",
        fontsize=7.2,
        color=AXIS_COLOR,
    )
    figure.text(
        0.012,
        0.099,
        f"Mean difference = {_number_text(mean_difference, 4)} "
        f"(95% t CI {_number_text(ci_lower, 4)} to {_number_text(ci_upper, 4)}).",
        ha="left",
        va="bottom",
        fontsize=7.2,
        color=TEXT_COLOR,
    )
    figure.text(
        0.012,
        0.048,
        f"Paired t-test: t({degrees}) = {_number_text(t_statistic, 3)}, "
        f"{_p_text(p_value)}.",
        ha="left",
        va="bottom",
        fontsize=7.2,
        color=TEXT_COLOR,
    )
    return figure


def _read_estimates(folder):
    root = Path(folder)
    path = root if root.name == "estimates.csv" and root.is_file() else root / "estimates.csv"
    if not path.is_file():
        raise ValueError(f"缺少估计结果文件: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        required = {"Group", "n", "median", "Q1", "Q3"}
        if not required <= set(fields):
            raise ValueError("estimates.csv 缺少 Group、n、median、Q1 或 Q3")
        rows = list(reader)
    if not rows:
        raise ValueError("estimates.csv 没有数据行")
    labels = []
    counts = np.empty(len(rows), dtype=float)
    centers = np.empty(len(rows), dtype=float)
    lows = np.empty(len(rows), dtype=float)
    highs = np.empty(len(rows), dtype=float)
    for index, row in enumerate(rows):
        labels.append(str(row["Group"]))
        counts[index] = _finite(row["n"], "n")
        centers[index] = _finite(row["median"], "median")
        lows[index] = _finite(row["Q1"], "Q1")
        highs[index] = _finite(row["Q3"], "Q3")
    return labels, counts, centers, lows, highs


def _rank_stat(audit, request):
    method = None
    if isinstance(request, dict):
        plan = request.get("plan")
        if isinstance(plan, dict):
            method = plan.get("method")
    title = audit.get("method") if isinstance(audit, dict) else None
    if not isinstance(title, str) or not title.strip():
        title = _RANK_TITLES.get(method, "Rank test")

    p_value = None
    if isinstance(audit, dict):
        diagnostics = audit.get("diagnostics")
        if isinstance(diagnostics, list):
            for record in reversed(diagnostics):
                if not isinstance(record, dict):
                    continue
                tests = record.get("rank_test")
                if isinstance(tests, list) and tests and isinstance(tests[0], dict):
                    if "p" in tests[0]:
                        p_value = _finite(tests[0]["p"], "rank P")
                        break
                elif isinstance(tests, dict) and "p" in tests:
                    p_value = _finite(tests["p"], "rank P")
                    break
        if p_value is None:
            for key in ("p_value", "p"):
                if key in audit:
                    p_value = _finite(audit[key], "rank P")
                    break
    if p_value is None:
        raise ValueError("audit 缺少秩检验 P 值")
    return title, p_value, method


def rank(request, audit, folder):
    """Draw raw rank-test observations over the saved median and quartiles."""
    if not isinstance(request, dict) or not isinstance(request.get("rows"), list):
        raise ValueError("秩检验图需要原始观测")
    rows = request["rows"]
    columns = request.get("columns") or []
    if not isinstance(columns, (list, tuple)):
        columns = []
    columns = [str(column) for column in columns]

    def column_index(name, fallback):
        try:
            return columns.index(name)
        except ValueError:
            return fallback

    group_index = column_index("Group", 0)
    response_index = column_index("Response", 1)
    subject_index = column_index("Subject", 2 if len(columns) > 2 else -1)

    labels, counts, centers, lows, highs = _read_estimates(folder)
    title, p_value, method = _rank_stat(audit, request)
    if method is None:
        method = "kruskal" if subject_index < 0 else (
            "friedman" if len(labels) > 2 else "wilcoxon"
        )
    paired = method != "kruskal"

    raw_groups = {label: [] for label in labels}
    subjects = {}
    for row in rows:
        if not isinstance(row, (list, tuple)):
            continue
        if max(group_index, response_index) >= len(row):
            raise ValueError("秩检验原始观测列数不足")
        group = str(row[group_index])
        response = _finite(row[response_index], "Response")
        if group not in raw_groups:
            continue
        raw_groups[group].append(response)
        if paired:
            if subject_index < 0 or subject_index >= len(row):
                raise ValueError("配对秩检验缺少 Subject 列")
            subject = str(row[subject_index])
            by_group = subjects.setdefault(subject, {})
            if group in by_group:
                raise ValueError("同一 Subject 在同一 Group 中有重复观测")
            by_group[group] = response

    if paired and not subjects:
        raise ValueError("配对秩检验缺少原始观测")

    plt.rcParams.update(
        {
            "font.sans-serif": ["Microsoft YaHei", "Noto Sans CJK SC", "DejaVu Sans"],
            "text.parse_math": False,
            "pdf.fonttype": 42,
            "svg.fonttype": "none",
            "font.size": 9,
        }
    )
    figure, axis = plt.subplots(
        figsize=(max(6.5, len(labels) * 0.76), 3.4),
        dpi=240,
        layout="constrained",
    )
    x = np.arange(len(labels))
    if paired:
        matrix = np.full((len(labels), len(subjects)), np.nan, dtype=float)
        for column, subject in enumerate(sorted(subjects)):
            by_group = subjects[subject]
            for row_index, label in enumerate(labels):
                if label in by_group:
                    matrix[row_index, column] = by_group[label]
        axis.plot(
            x,
            matrix,
            color=PRIMARY,
            alpha=0.35,
            marker=".",
            linewidth=0.8,
        )
    else:
        for index, label in enumerate(labels):
            values = np.asarray(raw_groups[label], dtype=float)
            if not len(values):
                continue
            positions = (
                index
                + np.linspace(-0.14, 0.14, len(values))[
                    np.random.default_rng(index).permutation(len(values))
                ]
            )
            axis.scatter(
                positions,
                values,
                s=13,
                color=PRIMARY,
                alpha=0.55,
            )

    axis.errorbar(
        x,
        centers,
        yerr=[centers - lows, highs - centers],
        fmt="o",
        color=SECONDARY,
        capsize=5,
    )
    group_counts = [
        len(raw_groups[label]) if raw_groups[label] else int(round(counts[index]))
        for index, label in enumerate(labels)
    ]
    axis.set_xticks(
        x,
        [f"{label}\n(n={count})" for label, count in zip(labels, group_counts)],
        rotation=35 if len(x) > 6 else 0,
    )
    axis.set_ylabel("Response")
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.set_title(
        "Median [Q1, Q3]    ·    " + title + f"    P = {p_value:.4g}",
        loc="left",
    )
    return figure


__all__ = ["paired", "rank"]
