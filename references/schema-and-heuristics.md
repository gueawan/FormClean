# FormClean Schema and Detection Heuristics

Reference for column auto-detection, deterministic normalization, and the `summary.json` output schema.

## Column Auto-Detection Order

`scripts/detect.py` classifies every column from its non-null cell values without checking header names:

1. **`timestamp`**: Native datetime dtype or >= 80% of string values match date/time patterns and parse cleanly (pure numbers are excluded).
2. **`identifier`**: >= 80% of non-null values match an email format (`user@domain.tld`).
3. **`likert_5` / `likert_7`**: Detected in three value formats (>= 85% match):
   - Pure integer scores in `1..5` (`likert_5`) or `1..7` (`likert_7`).
   - Number-prefixed text such as `5 - Strongly Agree` or `1: Sangat Tidak Setuju`.
   - Standard 5-point verbal scales in English or Indonesian (agreement, satisfaction, frequency, quality), tolerant of minor spelling typos.
4. **`numeric`**: >= 85% of non-null values parse as numbers outside Likert bounds.
5. **`multi_choice`**: Comma- or semicolon-delimited checkbox cells where >= 15% of rows (at least 2 rows) contain a delimiter, atomic tokens repeat across rows (`repeat_ratio >= 1.6`), unique tokens <= 25, and average token length <= 38 characters.
6. **`single_choice`**: Short categorical strings (avg length <= 60, max <= 120) with low cardinality (<= 15 unique values, or <= 25 unique values and unique ratio <= 0.45).
7. **`free_text`**: All remaining open-ended text columns.

## Deterministic Normalization Rules

- **Whitespace & invisible chars**: Removes zero-width characters (`\u200b`–`\u200d`, `\ufeff`, `\u00ad`), normalizes non-breaking spaces, trims edges, and collapses repeated internal whitespace.
- **Missing tokens**: Default missing tokens (case-insensitive) are `""`, `"-"`, `"--"`, `"---"`, `"n/a"`, `"na"`, `"null"`, `"nan"`, `"nil"`, `"#n/a"`, `"?"`. Valid choices like `"None"` or `"Tidak ada"` are preserved unless explicitly passed via `--missing-token`.
- **Casing & typos**:
  - Case-insensitive variants merge into the cleanest high-frequency casing (preserving known acronyms like `SQL`, `AI`, `UI/UX`, `SPSS`).
  - Rare spelling typos (`length >= 5`, Damerau-Levenshtein distance == 1 for adjacent transpositions/single edits, or `SequenceMatcher >= 0.86` with distance <= 2 for length >= 7) collapse into the dominant spelling.
  - Labels differing by digits (`Year 1` vs `Year 2`) or trailing code letters (`Option A` vs `Option B`) are never merged.
- **Deduplication (`--dedupe-mode`)**:
  - `auto` (default): Drops exact duplicate rows after normalization, plus rows identical across all non-timestamp columns when an identifier column exists or there are >= 4 non-timestamp columns.
  - `exact`: Drops only full-row duplicates.
  - `content`: Always drops both exact and non-timestamp content duplicates.
  - `none`: Keeps all rows.

## `summary.json` Top-Level Schema

```json
{
  "metadata": {
    "source_file": "...",
    "generated_at_utc": "2026-12-10T05:15:00Z",
    "raw_rows": 47,
    "empty_rows_removed": 1,
    "exact_duplicates_removed": 2,
    "content_duplicates_removed": 2,
    "cleaned_rows": 42,
    "column_count": 8,
    "dedupe_mode": "auto",
    "outputs": { "cleaned_csv": "...", "cleaned_xlsx": "...", "summary_json": "...", "charts_dir": "...", "charts_manifest": "..." }
  },
  "cleaning_report": {
    "headers_cleaned": [{"raw": "...", "clean": "..."}],
    "whitespace_cells_trimmed": 29,
    "missing_values_standardized": 6,
    "normalization_merges": {"Academic Role": [{"from": "Undergradute", "to": "Undergraduate", "count": 1, "reason": "typo"}]},
    "likert_parsed": {"...": {"scale_min": 1, "scale_max": 5, "mode": "prefixed", "labels": {"1": "Strongly Disagree"}}}
  },
  "columns": [
    {
      "name": "...",
      "detected_type": "likert_5",
      "non_null_count": 41,
      "missing_count": 1,
      "missing_pct": 2.38,
      "unique_count": 5,
      "stats": {}
    }
  ],
  "likert_overview": {
    "1-5": [{"column": "...", "mean": 4.02, "std": 0.91, "median": 4.0, "top2_box_pct": 75.61, "bottom2_box_pct": 9.76, "non_null_count": 41}]
  },
  "charts": [
    {"file": "...", "filename": "01_likert_1_5_overview.png", "width_px": 2880, "height_px": 1440, "dpi": 300, "size_bytes": 182340, "chart_type": "likert_overview", "columns": ["..."]}
  ]
}
```
