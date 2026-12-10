[English](README.md) | [Bahasa Indonesia](README.id.md)

# FormClean

FormClean is an AI agent skill and Python CLI toolkit that turns messy Google Forms exports (`.csv` or `.xlsx`) into cleaned spreadsheets, structured summary statistics, and 300 DPI PNG charts ready to drop into research reports, theses, or slide decks.

## What it does

- Detects every column type strictly from cell values, with zero hardcoded column names: timestamps, email identifiers, numeric/prefixed/verbal Likert scales (1-5 and 1-7, English and Indonesian), single choice, comma/semicolon checkbox multi-choice, numeric values, and open-ended free text.
- Cleans messy exports automatically by trimming whitespace and invisible characters, standardizing missing tokens (`""`, `"-"`, `"N/A"`, `"null"`), removing blank rows, and dropping both exact duplicates and accidental double submissions.
- Normalizes inconsistent capitalization and collapses rare spelling typos (such as `Undergradute` into `Undergraduate`, or `Pyhton` into `Python`) using Damerau-Levenshtein matching, while protecting distinct numbered or coded labels like `Year 1` vs `Year 2` and `Option A` vs `Option B`.
- Exports cleaned data to UTF-8 CSV (`cleaned_data.csv`), a formatted two-sheet Excel workbook (`cleaned_data.xlsx` with `Cleaned Data` and `Summary Stats`), and an audit-ready JSON report (`summary.json`).
- Renders 300 DPI PNG charts with wrapped titles, wrapped axis labels, dynamic figure heights, and non-overlapping legends: combined 100% stacked Likert overview, per-item Likert distributions, single-choice and multi-choice horizontal bars, numeric histograms, and daily submission timelines.

## Project structure

```text
formclean/
├── SKILL.md                           # Coding-agent instructions and runbook
├── README.md                          # English documentation
├── README.id.md                       # Indonesian documentation
├── requirements.txt                   # Python dependencies
├── scripts/
│   ├── detect.py                      # Value-based column auto-detector and text normalizer
│   ├── clean.py                       # Cleaning engine, stats calculator, CSV/XLSX exporter
│   ├── chart.py                       # 300 DPI publication-ready PNG chart generator
│   └── run_pipeline.py                # One-command end-to-end pipeline CLI
├── references/
│   └── schema-and-heuristics.md       # Detection thresholds and summary.json schema
├── examples/
│   └── sample_survey.csv              # Small realistic Google Forms sample
└── tests/
    ├── fixtures/
    │   ├── generate_fixtures.py       # Synthetic messy survey generator
    │   ├── messy_survey.csv           # Generated messy CSV test fixture
    │   └── messy_survey.xlsx          # Generated messy XLSX test fixture
    └── test_formclean.py              # Unit and end-to-end CLI test suite
```

## Installation

Python 3.10+ is required.

```bash
pip install -r requirements.txt
```

## Quick start

Run the full pipeline on the included example file:

```bash
python scripts/run_pipeline.py --input examples/sample_survey.csv --output-dir output/sample
```

Or run on any Google Forms `.csv` or `.xlsx` export:

```bash
python scripts/run_pipeline.py --input path/to/your_responses.xlsx --output-dir output/report
```

After running, `output/report/` contains:

- `cleaned_data.csv` (cleaned UTF-8 table with numeric Likert columns and standardized categories)
- `cleaned_data.xlsx` (styled Excel file with `Cleaned Data` and `Summary Stats` sheets)
- `summary.json` (row counts, every casing/typo merge logged, per-column statistics, and chart manifest)
- `charts/*.png` (300 DPI PNG charts plus `charts/charts_manifest.json`)

## CLI options

`scripts/run_pipeline.py` accepts these flags:

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--input` | required | Path to raw `.csv` or `.xlsx` Google Forms export |
| `--output-dir` | required | Output folder for cleaned data, JSON, and PNG charts |
| `--sheet` | first sheet | Excel sheet name or 0-based sheet index |
| `--format` | `both` | Cleaned spreadsheet output: `both`, `csv`, or `xlsx` |
| `--dedupe-mode` | `auto` | Duplicate removal strategy: `auto`, `exact`, `content`, or `none` |
| `--keep` | `first` | Retain `first` or `last` occurrence of duplicate rows |
| `--dpi` | `300` | Resolution in DPI for exported PNG charts |
| `--no-per-item-likert` | off | Export only the combined Likert overview chart |
| `--max-categories` | `12` | Group rare tail categories into `Other` beyond this limit |
| `--missing-token` | none | Extra case-insensitive text to treat as missing (repeatable) |
| `--no-charts` | off | Clean data and write `summary.json` without rendering PNGs |

You can also invoke cleaning and chart rendering separately:

```bash
python scripts/clean.py --input examples/sample_survey.csv --output-dir output/step
python scripts/chart.py --summary output/step/summary.json --data output/step/cleaned_data.csv --output-dir output/step/charts
```

## Running tests

Generate the synthetic messy fixtures and run the test suite:

```bash
python tests/fixtures/generate_fixtures.py
python -m pytest -v
```

The test suite checks opaque-header column detection (`Q1` through `Q8`), typo-merging guards, CSV and XLSX CLI execution, Excel sheet structure, and PNG file existence, format, and 300 DPI pixel dimensions.

## Using as an AI agent skill

Copy the `formclean/` folder into your workspace `.agents/skills/formclean/` directory (or global `~/.gemini/config/skills/formclean/`). Coding agents read `SKILL.md` automatically when asked to clean survey exports or generate research charts.
