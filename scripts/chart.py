"""Render publication-ready 300 DPI PNG charts from FormClean summary and cleaned data."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import textwrap
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import pandas as pd
from PIL import Image

INK_PRIMARY = "#0F172A"
INK_MUTED = "#475569"
GRID_COLOR = "#E2E8F0"
SPINE_COLOR = "#CBD5E1"
BAR_TOP = "#1E3A8A"
BAR_DEFAULT = "#3B82F6"
BAR_MULTI_TOP = "#0F766E"
BAR_MULTI_DEFAULT = "#14B8A6"
HIST_COLOR = "#2563EB"
MEAN_COLOR = "#DC2626"
MEDIAN_COLOR = "#0F766E"

LIKERT_5_PALETTE = {
    1: ("#B91C1C", "#FFFFFF"),
    2: ("#F97316", "#0F172A"),
    3: ("#CBD5E1", "#0F172A"),
    4: ("#38BDF8", "#0F172A"),
    5: ("#1D4ED8", "#FFFFFF"),
}

LIKERT_7_PALETTE = {
    1: ("#991B1B", "#FFFFFF"),
    2: ("#DC2626", "#FFFFFF"),
    3: ("#FB923C", "#0F172A"),
    4: ("#CBD5E1", "#0F172A"),
    5: ("#7DD3FC", "#0F172A"),
    6: ("#2563EB", "#FFFFFF"),
    7: ("#1E3A8A", "#FFFFFF"),
}


def _configure_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
            "axes.edgecolor": SPINE_COLOR,
            "axes.linewidth": 0.8,
            "axes.titlecolor": INK_PRIMARY,
            "axes.labelcolor": INK_PRIMARY,
            "xtick.color": INK_MUTED,
            "ytick.color": INK_PRIMARY,
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
            "font.size": 10,
        }
    )


def _slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    if not slug:
        slug = "column"
    return slug[:max_len].rstrip("_")


def _wrap(text: str, width: int) -> str:
    return textwrap.fill(str(text), width=width, break_long_words=True, break_on_hyphens=False)


def _clean_axes(ax: plt.Axes, grid_axis: str = "x") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID_COLOR, linestyle="-", linewidth=0.75, zorder=0)
    ax.set_axisbelow(True)


def _save_figure(fig: plt.Figure, out_path: Path, dpi: int) -> dict[str, Any]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        out_path,
        dpi=dpi,
        bbox_inches="tight",
        pad_inches=0.28,
        facecolor="#FFFFFF",
    )
    plt.close(fig)

    with Image.open(out_path) as img:
        width_px, height_px = img.size

    return {
        "file": str(out_path.resolve()),
        "filename": out_path.name,
        "width_px": width_px,
        "height_px": height_px,
        "dpi": dpi,
        "size_bytes": out_path.stat().st_size,
    }


def _render_likert_overview(
    likert_cols: list[dict[str, Any]],
    scale_min: int,
    scale_max: int,
    out_path: Path,
    dpi: int,
) -> dict[str, Any]:
    sorted_cols = sorted(
        likert_cols,
        key=lambda c: (-(c["stats"].get("mean") or 0.0), c["name"]),
    )
    palette = LIKERT_5_PALETTE if scale_max <= 5 else LIKERT_7_PALETTE
    points = list(range(scale_min, scale_max + 1))

    # Only show verbal legend labels when all labeled items share the same scale wording.
    label_sets = [
        {k: v for k, v in (c["stats"].get("labels") or {}).items() if k.isdigit()}
        for c in sorted_cols
        if c["stats"].get("labels")
    ]
    merged_labels: dict[int, str] = {}
    if label_sets:
        first_norm = {k: v.lower() for k, v in label_sets[0].items()}
        all_consistent = all(
            {k: v.lower() for k, v in ls.items()} == first_norm for ls in label_sets[1:]
        )
        if all_consistent:
            merged_labels = {int(k): v for k, v in label_sets[0].items()}
    if not merged_labels:
        merged_labels = {scale_min: "Lowest", scale_max: "Highest"}

    wrapped_names = [_wrap(c["name"], width=34) for c in sorted_cols]
    max_lines = max(w.count("\n") + 1 for w in wrapped_names)
    max_chars = max(max(len(line) for line in w.split("\n")) for w in wrapped_names)

    n_items = len(sorted_cols)
    row_h = max(0.58, 0.25 * max_lines + 0.34)
    fig_h = max(4.2, n_items * row_h + 2.15)
    fig_w = max(9.6, min(13.2, 6.8 + max_chars * 0.085))

    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    y_pos = list(range(n_items))
    lefts = [0.0] * n_items

    for pt in points:
        fill_hex, text_hex = palette.get(pt, ("#64748B", "#FFFFFF"))
        widths = [
            float(c["stats"]["distribution"].get(str(pt), {}).get("pct", 0.0))
            for c in sorted_cols
        ]
        lbl_text = f"{pt}: {merged_labels[pt]}" if pt in merged_labels else f"{pt}"
        if len(lbl_text) > 22:
            lbl_text = lbl_text[:20].rstrip() + "..."

        bars = ax.barh(
            y_pos,
            widths,
            left=lefts,
            height=0.62,
            color=fill_hex,
            edgecolor="#FFFFFF",
            linewidth=0.8,
            label=lbl_text,
            zorder=3,
        )
        for idx, (bar, w) in enumerate(zip(bars, widths)):
            if w >= 8.0:
                ax.text(
                    lefts[idx] + w / 2.0,
                    bar.get_y() + bar.get_height() / 2.0,
                    f"{w:.0f}%",
                    ha="center",
                    va="center",
                    fontsize=8.5,
                    fontweight="bold",
                    color=text_hex,
                    zorder=4,
                )
        lefts = [l + w for l, w in zip(lefts, widths)]

    # Place mean and SD summary cleanly in reserved right margin past 100%.
    for idx, col in enumerate(sorted_cols):
        st = col["stats"]
        ax.text(
            102.0,
            idx,
            f"M = {st['mean']:.2f} (SD = {st['std']:.2f})",
            ha="left",
            va="center",
            fontsize=9,
            color=INK_PRIMARY,
            fontweight="medium",
        )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(wrapped_names, fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 129)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xticklabels(["0%", "20%", "40%", "60%", "80%", "100%"], fontsize=9)
    ax.set_xlabel("Percentage of valid responses", fontsize=9.5, labelpad=8)
    _clean_axes(ax, grid_axis="x")

    # Legend sits cleanly above the plot area, below the figure header.
    legend_cols = min(len(points), 5 if scale_max <= 5 else 4)
    ax.legend(
        loc="lower center",
        bbox_to_anchor=(0.42, 1.02),
        ncol=legend_cols,
        frameon=False,
        fontsize=8.5,
        handlelength=1.2,
        columnspacing=1.1,
    )

    sample_ns = sorted({c["non_null_count"] for c in sorted_cols})
    n_desc = f"n = {sample_ns[0]}" if len(sample_ns) == 1 else f"n = {sample_ns[0]}–{sample_ns[-1]}"
    title_y = 1.15 if len(points) <= 5 else 1.21
    ax.text(
        0.0,
        title_y,
        f"Likert Scale Overview ({scale_min}–{scale_max} Scale)",
        transform=ax.transAxes,
        fontsize=13,
        fontweight="bold",
        color=INK_PRIMARY,
        ha="left",
        va="bottom",
    )
    ax.text(
        0.0,
        title_y - 0.055,
        f"Items ranked by mean score (descending) | {n_desc} valid responses",
        transform=ax.transAxes,
        fontsize=9.5,
        color=INK_MUTED,
        ha="left",
        va="bottom",
    )

    info = _save_figure(fig, out_path, dpi)
    info.update(
        {
            "chart_type": "likert_overview",
            "columns": [c["name"] for c in sorted_cols],
            "scale": f"{scale_min}-{scale_max}",
        }
    )
    return info


def _render_likert_item(
    col_sum: dict[str, Any],
    out_path: Path,
    dpi: int,
) -> dict[str, Any]:
    st = col_sum["stats"]
    scale_min = int(st["scale_min"])
    scale_max = int(st["scale_max"])
    points = list(range(scale_min, scale_max + 1))
    palette = LIKERT_5_PALETTE if scale_max <= 5 else LIKERT_7_PALETTE
    labels_map = st.get("labels") or {}

    counts = [int(st["distribution"].get(str(p), {}).get("count", 0)) for p in points]
    pcts = [float(st["distribution"].get(str(p), {}).get("pct", 0.0)) for p in points]
    colors = [palette.get(p, ("#3B82F6", "#FFFFFF"))[0] for p in points]

    x_labels = []
    for p in points:
        lbl = labels_map.get(str(p))
        x_labels.append(f"{p}\n{_wrap(lbl, 14)}" if lbl else str(p))

    title_wrapped = _wrap(col_sum["name"], width=58)
    title_lines = title_wrapped.count("\n") + 1
    fig_h = 4.9 + 0.28 * (title_lines - 1)
    fig, ax = plt.subplots(figsize=(8.6, fig_h))

    x_pos = list(range(len(points)))
    bars = ax.bar(x_pos, counts, width=0.58, color=colors, edgecolor="#FFFFFF", linewidth=0.8, zorder=3)

    max_count = max(counts) if counts else 1
    y_top = max(5, math.ceil(max_count * 1.32))
    ax.set_ylim(0, y_top)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))

    for bar, cnt, pct in zip(bars, counts, pcts):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            cnt + y_top * 0.025,
            f"{cnt}\n({pct:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=8.8,
            color=INK_PRIMARY,
            fontweight="medium",
        )

    mean_val = st.get("mean")
    if mean_val is not None:
        mean_x = float(mean_val) - scale_min
        ax.axvline(mean_x, color=MEAN_COLOR, linestyle="--", linewidth=1.4, zorder=4)
        ax.text(
            mean_x,
            y_top * 0.96,
            f"Mean {mean_val:.2f}",
            ha="center",
            va="top",
            fontsize=8.5,
            fontweight="bold",
            color=MEAN_COLOR,
            bbox={"boxstyle": "round,pad=0.22", "facecolor": "#FEF2F2", "edgecolor": "#FECACA", "linewidth": 0.8},
            zorder=5,
        )

    ax.set_xticks(x_pos)
    ax.set_xticklabels(x_labels, fontsize=9)
    ax.set_ylabel("Number of responses", fontsize=9.5, labelpad=8)
    _clean_axes(ax, grid_axis="y")

    subtitle = (
        f"Mean = {st['mean']:.2f} | SD = {st['std']:.2f} | Median = {st['median']:.1f} | "
        f"Top-2 Box = {st['top2_box_pct']:.1f}% | n = {col_sum['non_null_count']} "
        f"(missing = {col_sum['missing_count']})"
    )
    ax.set_title(title_wrapped, loc="left", fontsize=12.5, fontweight="bold", pad=26, color=INK_PRIMARY)
    ax.text(0.0, 1.03, subtitle, transform=ax.transAxes, fontsize=8.8, color=INK_MUTED, ha="left", va="bottom")

    info = _save_figure(fig, out_path, dpi)
    info.update({"chart_type": "likert_item", "columns": [col_sum["name"]]})
    return info


def _render_horizontal_bar(
    title: str,
    subtitle: str,
    items: list[tuple[str, int, float]],
    x_label: str,
    top_color: str,
    default_color: str,
    out_path: Path,
    dpi: int,
    chart_type: str,
    col_name: str,
    max_categories: int = 12,
) -> dict[str, Any]:
    display_items = list(items)
    if len(display_items) > max_categories:
        kept = display_items[: max_categories - 1]
        tail = display_items[max_categories - 1 :]
        other_cnt = sum(x[1] for x in tail)
        other_pct = sum(x[2] for x in tail)
        kept.append((f"Other ({len(tail)} categories)", other_cnt, other_pct))
        display_items = kept

    wrapped_labels = [_wrap(label, width=30) for label, _, _ in display_items]
    counts = [cnt for _, cnt, _ in display_items]
    pcts = [pct for _, _, pct in display_items]

    max_lines = max(w.count("\n") + 1 for w in wrapped_labels)
    max_chars = max(max(len(line) for line in w.split("\n")) for w in wrapped_labels)
    title_wrapped = _wrap(title, width=58)
    title_lines = title_wrapped.count("\n") + 1

    n_bars = len(display_items)
    row_h = max(0.50, 0.24 * max_lines + 0.28)
    fig_h = max(3.8, n_bars * row_h + 1.6 + 0.30 * (title_lines - 1))
    fig_w = max(8.6, min(12.6, 6.2 + max_chars * 0.08))

    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    y_pos = list(range(n_bars))
    bar_colors = [top_color if i == 0 else default_color for i in range(n_bars)]

    bars = ax.barh(y_pos, counts, height=0.62, color=bar_colors, edgecolor="#FFFFFF", linewidth=0.7, zorder=3)
    max_cnt = max(counts) if counts else 1
    x_max = max(5.0, max_cnt * 1.28)
    ax.set_xlim(0, x_max)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))

    for bar, cnt, pct in zip(bars, counts, pcts):
        ax.text(
            cnt + x_max * 0.016,
            bar.get_y() + bar.get_height() / 2.0,
            f"{cnt} ({pct:.1f}%)",
            ha="left",
            va="center",
            fontsize=9,
            color=INK_PRIMARY,
            fontweight="medium",
        )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(wrapped_labels, fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlabel(x_label, fontsize=9.5, labelpad=8)
    _clean_axes(ax, grid_axis="x")

    ax.set_title(title_wrapped, loc="left", fontsize=12.5, fontweight="bold", pad=26, color=INK_PRIMARY)
    ax.text(0.0, 1.03, subtitle, transform=ax.transAxes, fontsize=9, color=INK_MUTED, ha="left", va="bottom")

    info = _save_figure(fig, out_path, dpi)
    info.update({"chart_type": chart_type, "columns": [col_name]})
    return info


def _render_numeric_hist(
    col_sum: dict[str, Any],
    series: pd.Series,
    out_path: Path,
    dpi: int,
) -> dict[str, Any]:
    nums = pd.to_numeric(series, errors="coerce").dropna()
    st = col_sum["stats"]
    title_wrapped = _wrap(col_sum["name"], width=58)
    title_lines = title_wrapped.count("\n") + 1

    fig, ax = plt.subplots(figsize=(8.6, 4.9 + 0.28 * (title_lines - 1)))
    n_bins = min(15, max(5, int(round(math.sqrt(len(nums)))) + 1))
    ax.hist(nums, bins=n_bins, color=HIST_COLOR, alpha=0.82, edgecolor="#FFFFFF", linewidth=1.0, zorder=3)

    if st.get("mean") is not None:
        ax.axvline(st["mean"], color=MEAN_COLOR, linestyle="--", linewidth=1.5, label=f"Mean ({st['mean']:.2f})", zorder=4)
    if st.get("median") is not None:
        ax.axvline(st["median"], color=MEDIAN_COLOR, linestyle="-.", linewidth=1.5, label=f"Median ({st['median']:.2f})", zorder=4)

    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_xlabel("Value", fontsize=9.5, labelpad=8)
    ax.set_ylabel("Number of responses", fontsize=9.5, labelpad=8)
    _clean_axes(ax, grid_axis="y")
    ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=2, frameon=False, fontsize=8.8)

    subtitle = (
        f"Mean = {st['mean']:.2f} | SD = {st['std']:.2f} | Median = {st['median']:.2f} | "
        f"Range = {st['min']}–{st['max']} | n = {col_sum['non_null_count']}"
    )
    ax.text(
        0.0,
        1.17,
        title_wrapped,
        transform=ax.transAxes,
        fontsize=12.5,
        fontweight="bold",
        color=INK_PRIMARY,
        ha="left",
        va="bottom",
    )
    ax.text(
        0.0,
        1.10,
        subtitle,
        transform=ax.transAxes,
        fontsize=8.8,
        color=INK_MUTED,
        ha="left",
        va="bottom",
    )

    info = _save_figure(fig, out_path, dpi)
    info.update({"chart_type": "numeric_histogram", "columns": [col_sum["name"]]})
    return info


def _render_timeline(
    col_sum: dict[str, Any],
    out_path: Path,
    dpi: int,
) -> dict[str, Any] | None:
    daily = col_sum["stats"].get("daily_counts") or {}
    if len(daily) < 2:
        return None

    dates = list(daily.keys())
    counts = [int(daily[d]) for d in dates]

    fig_w = max(8.6, min(12.5, 5.5 + len(dates) * 0.45))
    fig, ax = plt.subplots(figsize=(fig_w, 4.7))
    x_pos = list(range(len(dates)))
    bars = ax.bar(x_pos, counts, width=0.62, color=BAR_TOP, edgecolor="#FFFFFF", linewidth=0.7, zorder=3)

    max_cnt = max(counts) if counts else 1
    y_top = max(4, math.ceil(max_cnt * 1.22))
    ax.set_ylim(0, y_top)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))

    if len(dates) <= 25:
        for bar, cnt in zip(bars, counts):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                cnt + y_top * 0.025,
                str(cnt),
                ha="center",
                va="bottom",
                fontsize=8.5,
                color=INK_PRIMARY,
            )

    step = max(1, math.ceil(len(dates) / 14))
    tick_indices = list(range(0, len(dates), step))
    ax.set_xticks(tick_indices)
    ax.set_xticklabels([dates[i] for i in tick_indices], rotation=35, ha="right", fontsize=8.8)
    ax.set_ylabel("Submissions", fontsize=9.5, labelpad=8)
    _clean_axes(ax, grid_axis="y")

    st = col_sum["stats"]
    subtitle = (
        f"Total valid submissions = {col_sum['non_null_count']} | "
        f"Span = {st['earliest'][:10]} to {st['latest'][:10]} ({st['span_days']} days)"
    )
    ax.set_title("Daily Submission Timeline", loc="left", fontsize=12.5, fontweight="bold", pad=26, color=INK_PRIMARY)
    ax.text(0.0, 1.03, subtitle, transform=ax.transAxes, fontsize=9, color=INK_MUTED, ha="left", va="bottom")

    info = _save_figure(fig, out_path, dpi)
    info.update({"chart_type": "response_timeline", "columns": [col_sum["name"]]})
    return info


def generate_charts(
    summary: dict[str, Any],
    cleaned_df: pd.DataFrame,
    charts_dir: Path,
    dpi: int = 300,
    include_per_item_likert: bool = True,
    max_categories: int = 12,
) -> list[dict[str, Any]]:
    """Generate all applicable publication-ready PNG charts and return manifest entries."""
    _configure_style()
    charts_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict[str, Any]] = []
    chart_idx = 1

    columns = summary.get("columns", [])

    # Group Likert items by scale bounds so shared scales get a combined overview chart.
    likert_by_scale: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for col in columns:
        if col["detected_type"] in ("likert_5", "likert_7") and col.get("stats"):
            st = col["stats"]
            key = (int(st["scale_min"]), int(st["scale_max"]))
            likert_by_scale.setdefault(key, []).append(col)

    for (s_min, s_max), group in sorted(likert_by_scale.items()):
        if len(group) >= 2:
            out_path = charts_dir / f"{chart_idx:02d}_likert_{s_min}_{s_max}_overview.png"
            manifest.append(_render_likert_overview(group, s_min, s_max, out_path, dpi))
            chart_idx += 1

    for col in columns:
        ctype = col["detected_type"]
        st = col.get("stats") or {}
        if col["non_null_count"] == 0 or not st:
            continue
        slug = _slugify(col["name"])

        if ctype in ("likert_5", "likert_7") and include_per_item_likert:
            out_path = charts_dir / f"{chart_idx:02d}_likert_{slug}.png"
            manifest.append(_render_likert_item(col, out_path, dpi))
            chart_idx += 1

        elif ctype == "single_choice" and st.get("categories"):
            items = [(c["label"], int(c["count"]), float(c["pct"])) for c in st["categories"]]
            subtitle = f"Single choice | n = {col['non_null_count']} valid responses (missing = {col['missing_count']})"
            out_path = charts_dir / f"{chart_idx:02d}_single_{slug}.png"
            manifest.append(
                _render_horizontal_bar(
                    title=col["name"],
                    subtitle=subtitle,
                    items=items,
                    x_label="Number of respondents",
                    top_color=BAR_TOP,
                    default_color=BAR_DEFAULT,
                    out_path=out_path,
                    dpi=dpi,
                    chart_type="single_choice",
                    col_name=col["name"],
                    max_categories=max_categories,
                )
            )
            chart_idx += 1

        elif ctype == "multi_choice" and st.get("options"):
            items = [
                (opt["label"], int(opt["count"]), float(opt["pct_of_respondents"]))
                for opt in st["options"]
            ]
            subtitle = (
                f"Multiple selections allowed (% of respondents) | n = {st['respondents_answered']} | "
                f"Avg {st['avg_selections_per_respondent']:.2f} selections/respondent"
            )
            out_path = charts_dir / f"{chart_idx:02d}_multi_{slug}.png"
            manifest.append(
                _render_horizontal_bar(
                    title=col["name"],
                    subtitle=subtitle,
                    items=items,
                    x_label="Respondents selecting option",
                    top_color=BAR_MULTI_TOP,
                    default_color=BAR_MULTI_DEFAULT,
                    out_path=out_path,
                    dpi=dpi,
                    chart_type="multi_choice",
                    col_name=col["name"],
                    max_categories=max_categories,
                )
            )
            chart_idx += 1

        elif ctype == "numeric" and col["name"] in cleaned_df.columns:
            out_path = charts_dir / f"{chart_idx:02d}_numeric_{slug}.png"
            manifest.append(_render_numeric_hist(col, cleaned_df[col["name"]], out_path, dpi))
            chart_idx += 1

        elif ctype == "timestamp":
            out_path = charts_dir / f"{chart_idx:02d}_timeline_{slug}.png"
            info = _render_timeline(col, out_path, dpi)
            if info is not None:
                manifest.append(info)
                chart_idx += 1

    manifest_path = charts_dir / "charts_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render 300 DPI PNG charts from FormClean summary.json and cleaned_data.csv."
    )
    parser.add_argument("--summary", required=True, type=Path, help="Path to summary.json produced by clean.py")
    parser.add_argument("--data", required=True, type=Path, help="Path to cleaned_data.csv produced by clean.py")
    parser.add_argument("--output-dir", required=True, type=Path, help="Directory to write PNG charts")
    parser.add_argument("--dpi", type=int, default=300, help="Output PNG resolution in DPI (default: 300)")
    parser.add_argument(
        "--no-per-item-likert",
        action="store_true",
        help="Only render the combined Likert overview chart, skipping individual Likert item charts",
    )
    parser.add_argument(
        "--max-categories",
        type=int,
        default=12,
        help="Maximum categories per bar chart before grouping tail into Other",
    )
    args = parser.parse_args()

    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    cleaned_df = pd.read_csv(args.data, encoding="utf-8")
    manifest = generate_charts(
        summary=summary,
        cleaned_df=cleaned_df,
        charts_dir=args.output_dir,
        dpi=args.dpi,
        include_per_item_likert=not args.no_per_item_likert,
        max_categories=args.max_categories,
    )
    print(f"Generated {len(manifest)} charts in {args.output_dir.resolve()}:")
    for entry in manifest:
        print(f"  {entry['filename']} ({entry['width_px']}x{entry['height_px']} px, {entry['size_bytes']} bytes)")


if __name__ == "__main__":
    main()
