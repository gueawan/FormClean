---
name: formclean
description: >-
  Clean messy Google Forms CSV or XLSX exports, auto-detect column types
  (Likert 1-5/1-7 scales, single/multiple choice, numeric, timestamps,
  identifiers, free text), compute summary statistics JSON, and export
  publication-ready 300 DPI PNG charts. Use this skill when the user wants
  to clean questionnaire responses, summarize survey results, or generate
  report-ready charts from a Google Forms spreadsheet.
---

# FormClean

Run deterministic Python scripts to clean Google Forms exports (`.csv` or `.xlsx`), compute audit-ready summary statistics, and generate 300 DPI PNG charts with wrapped labels and collision-free margins.

## Prerequisites

Install dependencies if missing:

```bash
pip install -r requirements.txt
```

## Standard Workflow

1. **Run the full pipeline** using [run_pipeline.py](./scripts/run_pipeline.py):

```bash
python scripts/run_pipeline.py --input path/to/responses.csv --output-dir output/
```

Useful flags:
- `--sheet <name_or_index>`: select a specific Excel sheet (default: first sheet)
- `--format both|csv|xlsx`: control cleaned spreadsheet export (default: `both`)
- `--dedupe-mode auto|exact|content|none`: control duplicate removal (default: `auto`)
- `--keep first|last`: choose which duplicate submission to retain (default: `first`)
- `--dpi <int>`: set PNG output resolution (default: `300`)
- `--no-per-item-likert`: generate only the combined Likert overview chart
- `--max-categories <int>`: group long categorical tails into `Other` (default: `12`)
- `--missing-token <text>`: add a custom case-insensitive missing value marker (repeatable)
- `--no-charts`: skip PNG generation and output cleaned files plus `summary.json`

2. **Run stages separately** when re-rendering charts or inspecting cleaning alone:
   - Cleaning and stats only: [clean.py](./scripts/clean.py)
     ```bash
     python scripts/clean.py --input path/to/responses.csv --output-dir output/
     ```
   - Charts from an existing run: [chart.py](./scripts/chart.py)
     ```bash
     python scripts/chart.py --summary output/summary.json --data output/cleaned_data.csv --output-dir output/charts/
     ```

3. **Verify outputs before reporting back**:
   - Confirm `output/cleaned_data.csv`, `output/cleaned_data.xlsx`, `output/summary.json`, and `output/charts/charts_manifest.json` exist and are non-empty.
   - Read `output/summary.json` to inspect `metadata` (raw vs cleaned row counts, duplicates removed), `cleaning_report.normalization_merges` (casing and typo fixes), and `columns` (auto-detected types and stats).
   - Check `output/charts/charts_manifest.json` to verify all generated `.png` paths, pixel dimensions, and byte sizes.
   - Visually inspect generated PNGs when reporting on a new dataset to confirm labels and legends fit cleanly.

## Column Detection and Output Schema

Column classification reads cell values only and never relies on hardcoded column names. For detection thresholds, typo-merging guards, and the full `summary.json` structure, read [schema-and-heuristics.md](./references/schema-and-heuristics.md).

## Verification Suite

Run the built-in tests to verify the installation and scripts:

```bash
python -m pytest -v
```
