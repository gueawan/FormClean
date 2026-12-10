"""One-command FormClean pipeline: raw Google Forms export -> cleaned data, stats JSON, and 300 DPI PNG charts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from scripts.chart import generate_charts
    from scripts.clean import clean_survey
except ImportError:
    from chart import generate_charts
    from clean import clean_survey


def run_pipeline(
    input_path: Path,
    output_dir: Path,
    sheet: str | int | None = None,
    export_format: str = "both",
    dedupe_mode: str = "auto",
    keep: str = "first",
    dpi: int = 300,
    include_per_item_likert: bool = True,
    max_categories: int = 12,
    render_charts: bool = True,
    extra_missing_tokens: list[str] | None = None,
) -> dict:
    """Execute cleaning, statistics computation, and chart rendering end to end."""
    cleaned_df, summary, written_files = clean_survey(
        input_path=input_path,
        output_dir=output_dir,
        sheet=sheet,
        export_format=export_format,
        dedupe_mode=dedupe_mode,
        keep=keep,
        extra_missing_tokens=extra_missing_tokens,
    )

    charts_manifest: list[dict] = []
    if render_charts:
        charts_dir = output_dir / "charts"
        charts_manifest = generate_charts(
            summary=summary,
            cleaned_df=cleaned_df,
            charts_dir=charts_dir,
            dpi=dpi,
            include_per_item_likert=include_per_item_likert,
            max_categories=max_categories,
        )
        written_files["charts_dir"] = str(charts_dir.resolve())
        written_files["charts_manifest"] = str((charts_dir / "charts_manifest.json").resolve())

        summary["charts"] = charts_manifest
        summary["metadata"]["outputs"] = written_files
        (output_dir / "summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    return {
        "metadata": summary["metadata"],
        "outputs": written_files,
        "charts_count": len(charts_manifest),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clean a Google Forms CSV/XLSX export, compute stats, and generate 300 DPI PNG charts."
    )
    parser.add_argument("--input", required=True, type=Path, help="Path to raw Google Forms .csv or .xlsx file")
    parser.add_argument("--output-dir", required=True, type=Path, help="Output directory for cleaned data, JSON, and charts")
    parser.add_argument("--sheet", default=None, help="Optional Excel sheet name or 0-based index")
    parser.add_argument("--format", choices=("both", "csv", "xlsx"), default="both", help="Cleaned data output format")
    parser.add_argument(
        "--dedupe-mode",
        choices=("auto", "exact", "content", "none"),
        default="auto",
        help="Duplicate removal mode (default: auto)",
    )
    parser.add_argument("--keep", choices=("first", "last"), default="first", help="Duplicate row to keep (default: first)")
    parser.add_argument("--dpi", type=int, default=300, help="PNG chart DPI (default: 300)")
    parser.add_argument(
        "--no-per-item-likert",
        action="store_true",
        help="Skip individual Likert item charts and render only the combined Likert overview",
    )
    parser.add_argument(
        "--max-categories",
        type=int,
        default=12,
        help="Max bars per categorical chart before grouping tail into Other",
    )
    parser.add_argument("--no-charts", action="store_true", help="Clean data and write summary.json without generating PNGs")
    parser.add_argument(
        "--missing-token",
        action="append",
        default=[],
        help="Additional case-insensitive string to treat as missing (repeatable)",
    )

    args = parser.parse_args()
    sheet_arg: str | int | None = args.sheet
    if isinstance(sheet_arg, str) and sheet_arg.isdigit():
        sheet_arg = int(sheet_arg)

    result = run_pipeline(
        input_path=args.input,
        output_dir=args.output_dir,
        sheet=sheet_arg,
        export_format=args.format,
        dedupe_mode=args.dedupe_mode,
        keep=args.keep,
        dpi=args.dpi,
        include_per_item_likert=not args.no_per_item_likert,
        max_categories=args.max_categories,
        render_charts=not args.no_charts,
        extra_missing_tokens=args.missing_token,
    )

    meta = result["metadata"]
    print(
        f"FormClean complete: {meta['raw_rows']} raw rows -> {meta['cleaned_rows']} clean rows "
        f"| {meta['column_count']} columns | {result['charts_count']} PNG charts"
    )
    for k, v in result["outputs"].items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
