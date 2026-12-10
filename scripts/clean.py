"""Clean Google Forms CSV/XLSX exports and compute structured summary statistics."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

try:
    from scripts.detect import (
        ColumnProfile,
        DEFAULT_MISSING_TOKENS,
        build_categorical_normalizer,
        clean_header_names,
        clean_text_cell,
        detect_column_profile,
        parse_likert_value,
    )
except ImportError:
    from detect import (
        ColumnProfile,
        DEFAULT_MISSING_TOKENS,
        build_categorical_normalizer,
        clean_header_names,
        clean_text_cell,
        detect_column_profile,
        parse_likert_value,
    )

WORD_RE = re.compile(r"[A-Za-z0-9\u00C0-\u024F]{3,}")
STOP_WORDS = frozenset(
    {
        "the", "and", "for", "that", "this", "with", "from", "have", "has", "was",
        "were", "are", "but", "not", "you", "your", "our", "their", "they", "can",
        "would", "could", "should", "very", "more", "most", "some", "into", "about",
        "also", "just", "than", "then", "when", "what", "which", "who", "how", "all",
        "yang", "dan", "untuk", "dengan", "dari", "pada", "adalah", "ini", "itu",
        "atau", "juga", "lebih", "sangat", "bisa", "akan", "sudah", "belum", "tidak",
        "ada", "karena", "agar", "saat", "dalam", "kami", "saya", "kita",
    }
)


def load_raw_table(input_path: Path, sheet: str | int | None = None) -> pd.DataFrame:
    """Load CSV or XLSX while keeping raw values intact for custom cleaning."""
    suffix = input_path.suffix.lower()
    if suffix == ".csv":
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                return pd.read_csv(
                    input_path,
                    dtype=object,
                    keep_default_na=False,
                    encoding=encoding,
                )
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Could not decode CSV file with supported encodings: {input_path}")
    if suffix in (".xlsx", ".xls"):
        sheet_arg = 0 if sheet is None else sheet
        return pd.read_excel(
            input_path,
            sheet_name=sheet_arg,
            dtype=object,
            keep_default_na=False,
            engine="openpyxl",
        )
    raise ValueError(f"Unsupported input format '{suffix}'. Expected .csv or .xlsx.")


def _parse_numeric_strict(val: Any) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    text = str(val).strip().replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def _round_or_none(val: Any, digits: int = 2) -> float | None:
    if val is None or pd.isna(val):
        return None
    return round(float(val), digits)


def _summarize_column(
    df: pd.DataFrame,
    profile: ColumnProfile,
) -> dict[str, Any]:
    col = profile.name
    series = df[col]
    total_rows = len(df)
    non_null = series.dropna()
    non_null_count = int(len(non_null))
    missing_count = int(total_rows - non_null_count)
    missing_pct = round((missing_count / total_rows * 100.0), 2) if total_rows else 0.0

    summary: dict[str, Any] = {
        "name": col,
        "detected_type": profile.detected_type,
        "non_null_count": non_null_count,
        "missing_count": missing_count,
        "missing_pct": missing_pct,
        "unique_count": int(non_null.nunique(dropna=True)),
        "stats": {},
    }

    if non_null_count == 0:
        return summary

    if profile.detected_type in ("likert_5", "likert_7"):
        nums = pd.to_numeric(non_null, errors="coerce").dropna()
        scale_min = profile.scale_min or 1
        scale_max = profile.scale_max or 5
        counts = Counter(int(x) for x in nums.tolist())
        n_valid = len(nums)
        distribution: dict[str, dict[str, Any]] = {}
        for point in range(scale_min, scale_max + 1):
            cnt = counts.get(point, 0)
            distribution[str(point)] = {
                "count": cnt,
                "pct": round((cnt / n_valid * 100.0), 2) if n_valid else 0.0,
            }

        top2_points = {scale_max - 1, scale_max}
        bottom2_points = {scale_min, scale_min + 1}
        mid_point = (scale_min + scale_max) // 2

        top2_cnt = sum(counts.get(p, 0) for p in top2_points)
        bottom2_cnt = sum(counts.get(p, 0) for p in bottom2_points)
        neutral_cnt = counts.get(mid_point, 0)

        q25 = float(nums.quantile(0.25))
        q75 = float(nums.quantile(0.75))
        summary["stats"] = {
            "scale_min": scale_min,
            "scale_max": scale_max,
            "mean": _round_or_none(nums.mean()),
            "std": _round_or_none(nums.std(ddof=1)) if n_valid > 1 else 0.0,
            "median": _round_or_none(nums.median()),
            "q25": round(q25, 2),
            "q75": round(q75, 2),
            "iqr": round(q75 - q25, 2),
            "min": int(nums.min()),
            "max": int(nums.max()),
            "top2_box_pct": round((top2_cnt / n_valid * 100.0), 2) if n_valid else 0.0,
            "bottom2_box_pct": round((bottom2_cnt / n_valid * 100.0), 2) if n_valid else 0.0,
            "neutral_pct": round((neutral_cnt / n_valid * 100.0), 2) if n_valid else 0.0,
            "distribution": distribution,
            "labels": profile.likert_labels,
        }
    elif profile.detected_type == "single_choice":
        counts = Counter(str(v) for v in non_null.tolist())
        ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        categories = [
            {
                "label": label,
                "count": cnt,
                "pct": round((cnt / non_null_count * 100.0), 2),
            }
            for label, cnt in ordered
        ]
        summary["stats"] = {
            "mode": ordered[0][0] if ordered else None,
            "categories": categories,
        }
    elif profile.detected_type == "multi_choice":
        token_counts: Counter[str] = Counter()
        selections_per_row: list[int] = []
        for raw_cell in non_null.tolist():
            tokens = [t.strip() for t in str(raw_cell).split(",") if t.strip()]
            selections_per_row.append(len(tokens))
            for tok in tokens:
                token_counts[tok] += 1

        total_selections = sum(token_counts.values())
        ordered = sorted(token_counts.items(), key=lambda item: (-item[1], item[0]))
        options = [
            {
                "label": label,
                "count": cnt,
                "pct_of_respondents": round((cnt / non_null_count * 100.0), 2),
                "pct_of_selections": round((cnt / total_selections * 100.0), 2) if total_selections else 0.0,
            }
            for label, cnt in ordered
        ]
        summary["unique_count"] = len(token_counts)
        summary["stats"] = {
            "respondents_answered": non_null_count,
            "total_selections": total_selections,
            "avg_selections_per_respondent": round(total_selections / non_null_count, 2),
            "options": options,
        }
    elif profile.detected_type == "numeric":
        nums = pd.to_numeric(non_null, errors="coerce").dropna()
        q25 = float(nums.quantile(0.25))
        q75 = float(nums.quantile(0.75))
        summary["stats"] = {
            "mean": _round_or_none(nums.mean()),
            "std": _round_or_none(nums.std(ddof=1)) if len(nums) > 1 else 0.0,
            "median": _round_or_none(nums.median()),
            "min": _round_or_none(nums.min()),
            "max": _round_or_none(nums.max()),
            "q25": round(q25, 2),
            "q75": round(q75, 2),
            "iqr": round(q75 - q25, 2),
        }
    elif profile.detected_type == "timestamp":
        parsed = pd.to_datetime(non_null, format="mixed", errors="coerce").dropna()
        if len(parsed) > 0:
            earliest = parsed.min()
            latest = parsed.max()
            daily = Counter(ts.strftime("%Y-%m-%d") for ts in parsed.tolist())
            summary["stats"] = {
                "earliest": earliest.strftime("%Y-%m-%d %H:%M:%S"),
                "latest": latest.strftime("%Y-%m-%d %H:%M:%S"),
                "span_days": int((latest.normalize() - earliest.normalize()).days) + 1,
                "daily_counts": dict(sorted(daily.items())),
            }
    elif profile.detected_type == "identifier":
        counts = Counter(str(v) for v in non_null.tolist())
        dup_ids = sum(1 for c in counts.values() if c > 1)
        summary["stats"] = {
            "unique_identifiers": len(counts),
            "repeated_identifiers": dup_ids,
        }
    else:
        texts = [str(v) for v in non_null.tolist()]
        char_lens = [len(t) for t in texts]
        word_lens = [len(t.split()) for t in texts]
        word_counts: Counter[str] = Counter()
        for t in texts:
            for w in WORD_RE.findall(t.lower()):
                if w not in STOP_WORDS:
                    word_counts[w] += 1
        summary["stats"] = {
            "avg_char_length": round(sum(char_lens) / len(char_lens), 1),
            "avg_word_count": round(sum(word_lens) / len(word_lens), 1),
            "top_words": [
                {"word": w, "count": c} for w, c in word_counts.most_common(10)
            ],
        }

    return summary


def export_styled_xlsx(df: pd.DataFrame, summary: dict[str, Any], output_path: Path) -> None:
    """Write a publication-ready workbook with Cleaned Data and Summary Stats sheets."""
    wb = openpyxl.Workbook()
    ws_data = wb.active
    ws_data.title = "Cleaned Data"

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="1E293B")
    alt_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    headers = list(df.columns)
    ws_data.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws_data.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    for row_idx, record in enumerate(df.itertuples(index=False, name=None), start=2):
        cleaned_row = [None if pd.isna(v) else v for v in record]
        ws_data.append(cleaned_row)
        for col_idx in range(1, len(headers) + 1):
            cell = ws_data.cell(row=row_idx, column=col_idx)
            cell.font = body_font
            if row_idx % 2 == 1:
                cell.fill = alt_fill

    ws_data.freeze_panes = "A2"
    ws_data.auto_filter.ref = f"A1:{get_column_letter(max(1, len(headers)))}{max(1, len(df) + 1)}"

    for col_idx, header in enumerate(headers, start=1):
        col_values = [str(header)] + [
            "" if pd.isna(v) else str(v) for v in df[header].tolist()[:200]
        ]
        width = min(48, max(12, max(len(s) for s in col_values) + 3))
        ws_data.column_dimensions[get_column_letter(col_idx)].width = width

    ws_sum = wb.create_sheet(title="Summary Stats")
    sum_headers = ["Column", "Detected Type", "Valid (n)", "Missing (n)", "Missing (%)", "Key Summary"]
    ws_sum.append(sum_headers)
    for col_idx in range(1, len(sum_headers) + 1):
        cell = ws_sum.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for row_idx, col_info in enumerate(summary.get("columns", []), start=2):
        ctype = col_info["detected_type"]
        st = col_info.get("stats", {})
        if ctype in ("likert_5", "likert_7") and "mean" in st:
            key_text = f"Mean={st['mean']}, SD={st['std']}, Median={st['median']}, Top-2={st['top2_box_pct']}%"
        elif ctype == "single_choice" and st.get("categories"):
            top = st["categories"][0]
            key_text = f"Top: {top['label']} ({top['count']}, {top['pct']}%)"
        elif ctype == "multi_choice" and st.get("options"):
            top = st["options"][0]
            key_text = f"Top: {top['label']} ({top['count']}, {top['pct_of_respondents']}% of resp.)"
        elif ctype == "numeric" and "mean" in st:
            key_text = f"Mean={st['mean']}, Median={st['median']}, Min={st['min']}, Max={st['max']}"
        elif ctype == "timestamp" and "earliest" in st:
            key_text = f"{st['earliest']} to {st['latest']} ({st['span_days']}d)"
        elif ctype == "free_text" and "avg_word_count" in st:
            key_text = f"Avg {st['avg_word_count']} words, {st['avg_char_length']} chars"
        else:
            key_text = f"{col_info['unique_count']} unique values"

        ws_sum.append(
            [
                col_info["name"],
                ctype,
                col_info["non_null_count"],
                col_info["missing_count"],
                col_info["missing_pct"],
                key_text,
            ]
        )
        for col_idx in range(1, len(sum_headers) + 1):
            ws_sum.cell(row=row_idx, column=col_idx).font = body_font

    ws_sum.freeze_panes = "A2"
    widths = [42, 16, 12, 12, 12, 52]
    for col_idx, w in enumerate(widths, start=1):
        ws_sum.column_dimensions[get_column_letter(col_idx)].width = w

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)


def clean_survey(
    input_path: Path,
    output_dir: Path,
    sheet: str | int | None = None,
    export_format: str = "both",
    dedupe_mode: str = "auto",
    keep: str = "first",
    extra_missing_tokens: list[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any], dict[str, str]]:
    """Run full cleaning pipeline and write cleaned data files plus summary.json."""
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_df = load_raw_table(input_path, sheet=sheet)
    raw_row_count = int(len(raw_df))

    clean_headers, header_changes = clean_header_names(list(raw_df.columns))
    df = raw_df.copy()
    df.columns = clean_headers

    missing_tokens = set(DEFAULT_MISSING_TOKENS)
    if extra_missing_tokens:
        missing_tokens.update(t.strip().lower() for t in extra_missing_tokens if t.strip())
    missing_frozen = frozenset(missing_tokens)

    whitespace_cells_trimmed = 0
    missing_values_standardized = 0

    for col in df.columns:
        cleaned_col: list[Any] = []
        for raw_val in df[col].tolist():
            cleaned_val = clean_text_cell(raw_val, missing_tokens=missing_frozen)
            if isinstance(raw_val, str):
                if cleaned_val is None and raw_val != "":
                    missing_values_standardized += 1
                elif isinstance(cleaned_val, str) and cleaned_val != raw_val:
                    whitespace_cells_trimmed += 1
            cleaned_col.append(cleaned_val)
        df[col] = pd.Series(cleaned_col, dtype=object)

    before_empty = len(df)
    df = df.dropna(how="all").reset_index(drop=True)
    empty_rows_removed = int(before_empty - len(df))

    profiles: dict[str, ColumnProfile] = {}
    for col in df.columns:
        profiles[col] = detect_column_profile(col, df[col])

    normalization_merges: dict[str, list[dict[str, Any]]] = {}
    likert_parsed: dict[str, dict[str, Any]] = {}

    for col in df.columns:
        profile = profiles[col]
        ctype = profile.detected_type

        if ctype == "timestamp":
            parsed_dt = pd.to_datetime(df[col], format="mixed", errors="coerce")
            formatted = [
                ts.strftime("%Y-%m-%d %H:%M:%S") if pd.notna(ts) else raw
                for ts, raw in zip(parsed_dt.tolist(), df[col].tolist())
            ]
            df[col] = pd.Series(formatted, dtype=object)

        elif ctype == "identifier":
            df[col] = pd.Series(
                [str(v).strip().lower() if pd.notna(v) else None for v in df[col].tolist()],
                dtype=object,
            )

        elif ctype in ("likert_5", "likert_7"):
            scores = [parse_likert_value(v, profile) for v in df[col].tolist()]
            df[col] = pd.Series(scores, dtype="Int64")
            likert_parsed[col] = {
                "scale_min": profile.scale_min,
                "scale_max": profile.scale_max,
                "mode": profile.likert_mode,
                "labels": profile.likert_labels,
            }

        elif ctype == "numeric":
            nums = [_parse_numeric_strict(v) for v in df[col].tolist()]
            non_null_nums = [x for x in nums if x is not None]
            if non_null_nums and all(float(x).is_integer() for x in non_null_nums):
                df[col] = pd.Series([int(x) if x is not None else None for x in nums], dtype="Int64")
            else:
                df[col] = pd.Series(nums, dtype="Float64")

        elif ctype == "single_choice":
            str_vals = [str(v) for v in df[col].dropna().tolist()]
            mapping, merges = build_categorical_normalizer(str_vals)
            if merges:
                normalization_merges[col] = merges
            df[col] = pd.Series(
                [mapping.get(str(v), str(v)) if pd.notna(v) else None for v in df[col].tolist()],
                dtype=object,
            )

        elif ctype == "multi_choice":
            delim = profile.delimiter or ","
            all_tokens: list[str] = []
            row_token_lists: list[list[str] | None] = []
            for v in df[col].tolist():
                if pd.isna(v):
                    row_token_lists.append(None)
                    continue
                parts = [p.strip() for p in str(v).split(delim) if p.strip()]
                row_token_lists.append(parts)
                all_tokens.extend(parts)

            mapping, merges = build_categorical_normalizer(all_tokens)
            if merges:
                normalization_merges[col] = merges

            rebuilt: list[str | None] = []
            for parts in row_token_lists:
                if parts is None:
                    rebuilt.append(None)
                    continue
                deduped: list[str] = []
                seen_toks: set[str] = set()
                for tok in parts:
                    canon = mapping.get(tok, tok)
                    if canon not in seen_toks:
                        seen_toks.add(canon)
                        deduped.append(canon)
                rebuilt.append(", ".join(deduped) if deduped else None)
            df[col] = pd.Series(rebuilt, dtype=object)

    # Deduplication runs after normalization so whitespace/casing duplicates are caught.
    exact_duplicates_removed = 0
    content_duplicates_removed = 0
    if dedupe_mode != "none":
        before_exact = len(df)
        df = df.drop_duplicates(keep=keep).reset_index(drop=True)
        exact_duplicates_removed = int(before_exact - len(df))

        non_ts_cols = [c for c, p in profiles.items() if p.detected_type != "timestamp"]
        has_identifier = any(p.detected_type == "identifier" for p in profiles.values())
        run_content_dedupe = dedupe_mode == "content" or (
            dedupe_mode == "auto" and non_ts_cols and (has_identifier or len(non_ts_cols) >= 4)
        )
        if run_content_dedupe and len(non_ts_cols) < len(df.columns):
            before_content = len(df)
            df = df.drop_duplicates(subset=non_ts_cols, keep=keep).reset_index(drop=True)
            content_duplicates_removed = int(before_content - len(df))

    column_summaries = [_summarize_column(df, profiles[col]) for col in df.columns]

    likert_groups: dict[str, list[dict[str, Any]]] = {}
    for col_sum in column_summaries:
        if col_sum["detected_type"] in ("likert_5", "likert_7") and col_sum["stats"]:
            scale_key = f"{col_sum['stats']['scale_min']}-{col_sum['stats']['scale_max']}"
            likert_groups.setdefault(scale_key, []).append(
                {
                    "column": col_sum["name"],
                    "mean": col_sum["stats"]["mean"],
                    "std": col_sum["stats"]["std"],
                    "median": col_sum["stats"]["median"],
                    "top2_box_pct": col_sum["stats"]["top2_box_pct"],
                    "bottom2_box_pct": col_sum["stats"]["bottom2_box_pct"],
                    "non_null_count": col_sum["non_null_count"],
                }
            )
    for scale_key, items in likert_groups.items():
        items.sort(key=lambda x: (-(x["mean"] or 0.0), x["column"]))

    written_files: dict[str, str] = {}
    if export_format in ("both", "csv"):
        csv_path = output_dir / "cleaned_data.csv"
        df.to_csv(csv_path, index=False, encoding="utf-8")
        written_files["cleaned_csv"] = str(csv_path.resolve())

    summary: dict[str, Any] = {
        "metadata": {
            "source_file": str(input_path.resolve()),
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "raw_rows": raw_row_count,
            "empty_rows_removed": empty_rows_removed,
            "exact_duplicates_removed": exact_duplicates_removed,
            "content_duplicates_removed": content_duplicates_removed,
            "cleaned_rows": int(len(df)),
            "column_count": int(len(df.columns)),
            "dedupe_mode": dedupe_mode,
        },
        "cleaning_report": {
            "headers_cleaned": header_changes,
            "whitespace_cells_trimmed": whitespace_cells_trimmed,
            "missing_values_standardized": missing_values_standardized,
            "normalization_merges": normalization_merges,
            "likert_parsed": likert_parsed,
        },
        "columns": column_summaries,
        "likert_overview": likert_groups,
    }

    if export_format in ("both", "xlsx"):
        xlsx_path = output_dir / "cleaned_data.xlsx"
        export_styled_xlsx(df, summary, xlsx_path)
        written_files["cleaned_xlsx"] = str(xlsx_path.resolve())

    summary_path = output_dir / "summary.json"
    summary["metadata"]["outputs"] = written_files
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    written_files["summary_json"] = str(summary_path.resolve())

    return df, summary, written_files


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clean a Google Forms CSV/XLSX export and compute summary statistics."
    )
    parser.add_argument("--input", required=True, type=Path, help="Path to raw .csv or .xlsx export")
    parser.add_argument("--output-dir", required=True, type=Path, help="Directory for cleaned files and summary.json")
    parser.add_argument("--sheet", default=None, help="Optional Excel sheet name or 0-based index")
    parser.add_argument("--format", choices=("both", "csv", "xlsx"), default="both", help="Cleaned data output format")
    parser.add_argument(
        "--dedupe-mode",
        choices=("auto", "exact", "content", "none"),
        default="auto",
        help="Duplicate removal strategy",
    )
    parser.add_argument("--keep", choices=("first", "last"), default="first", help="Which duplicate row to retain")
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

    _, summary, files = clean_survey(
        input_path=args.input,
        output_dir=args.output_dir,
        sheet=sheet_arg,
        export_format=args.format,
        dedupe_mode=args.dedupe_mode,
        keep=args.keep,
        extra_missing_tokens=args.missing_token,
    )
    meta = summary["metadata"]
    print(
        f"Cleaned {meta['raw_rows']} -> {meta['cleaned_rows']} rows "
        f"(exact dupes: {meta['exact_duplicates_removed']}, content dupes: {meta['content_duplicates_removed']}, "
        f"empty: {meta['empty_rows_removed']})."
    )
    for key, path in files.items():
        print(f"  {key}: {path}")


if __name__ == "__main__":
    main()
