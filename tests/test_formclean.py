"""End-to-end and unit tests for FormClean."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import openpyxl
import pandas as pd
from PIL import Image
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.detect import build_categorical_normalizer, detect_column_profile
from tests.fixtures.generate_fixtures import write_fixtures

FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures"
MESSY_CSV = FIXTURES_DIR / "messy_survey.csv"
MESSY_XLSX = FIXTURES_DIR / "messy_survey.xlsx"


@pytest.fixture(scope="session", autouse=True)
def ensure_fixtures() -> None:
    write_fixtures()


def test_zero_hardcoded_column_names_detection() -> None:
    """Opaque headers (Q1..Q7) must still auto-detect every semantic column type accurately."""
    df = pd.DataFrame(
        {
            "Q1": ["2026-12-01 09:00:00", "2026-12-02 10:15:00", "2026-12-03 11:30:00", "2026-12-04 12:45:00", "2026-12-05 14:00:00"],
            "Q2": [1, 2, 3, 4, 5],
            "Q3": ["1 - Strongly Disagree", "3 - Neutral", "4 - Agree", "5 - Strongly Agree", "4 - Agree"],
            "Q4": ["Strongly Disagree", "Disagree", "Neutral", "Agree", "Strongly Agree"],
            "Q5": ["Python, SQL", "Python, Excel", "SQL, Excel", "Python, R", "Excel, R"],
            "Q6": ["Undergraduate", "Graduate", "Undergraduate", "Faculty", "Graduate"],
            "Q7": [12, 18, 25, 31, 40],
            "Q8": [
                "Need faster reporting workflow for quarterly research summaries.",
                "Automated cleaning avoids mistakes when merging multiple survey sheets.",
                "Charts should wrap long question prompts cleanly without clipping.",
                "Exporting directly to 300 DPI PNG saves manual PowerPoint adjustments.",
                "Consistent capitalization across respondent answers is very useful.",
            ],
        }
    )

    assert detect_column_profile("Q1", df["Q1"]).detected_type == "timestamp"
    assert detect_column_profile("Q2", df["Q2"]).detected_type == "likert_5"
    assert detect_column_profile("Q3", df["Q3"]).detected_type == "likert_5"
    assert detect_column_profile("Q4", df["Q4"]).detected_type == "likert_5"
    assert detect_column_profile("Q5", df["Q5"]).detected_type == "multi_choice"
    assert detect_column_profile("Q6", df["Q6"]).detected_type == "single_choice"
    assert detect_column_profile("Q7", df["Q7"]).detected_type == "numeric"
    assert detect_column_profile("Q8", df["Q8"]).detected_type == "free_text"


def test_categorical_normalizer_typo_guards() -> None:
    """Typo collapsing fixes misspellings without merging distinct code or numbered labels."""
    values = (
        ["Undergraduate"] * 12
        + ["undergraduate", "UNDERGRADUATE", "Undergradute"]
        + ["Option A"] * 6
        + ["Option B"]
        + ["Year 1"] * 6
        + ["Year 2"]
    )
    mapping, _ = build_categorical_normalizer(values)

    assert mapping["undergraduate"] == "Undergraduate"
    assert mapping["UNDERGRADUATE"] == "Undergraduate"
    assert mapping["Undergradute"] == "Undergraduate"
    assert mapping["Option A"] == "Option A"
    assert mapping["Option B"] == "Option B"
    assert mapping["Year 1"] == "Year 1"
    assert mapping["Year 2"] == "Year 2"


def test_end_to_end_pipeline_csv_cli(tmp_path: Path) -> None:
    """Run full CLI pipeline on messy CSV and verify cleaned files, stats JSON, and 300 DPI PNGs."""
    out_dir = tmp_path / "csv_run"
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "run_pipeline.py"),
        "--input",
        str(MESSY_CSV),
        "--output-dir",
        str(out_dir),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"CLI failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"

    cleaned_csv = out_dir / "cleaned_data.csv"
    cleaned_xlsx = out_dir / "cleaned_data.xlsx"
    summary_json = out_dir / "summary.json"
    charts_dir = out_dir / "charts"
    manifest_json = charts_dir / "charts_manifest.json"

    for artifact in (cleaned_csv, cleaned_xlsx, summary_json, manifest_json):
        assert artifact.exists(), f"Missing expected artifact: {artifact}"
        assert artifact.stat().st_size > 0, f"Artifact is empty: {artifact}"

    summary = json.loads(summary_json.read_text(encoding="utf-8"))
    meta = summary["metadata"]
    assert meta["raw_rows"] == 47
    assert meta["empty_rows_removed"] == 1
    assert meta["exact_duplicates_removed"] == 2
    assert meta["content_duplicates_removed"] == 2
    assert meta["cleaned_rows"] == 42

    col_types = {c["name"]: c["detected_type"] for c in summary["columns"]}
    assert col_types["Submitted On"] == "timestamp"
    assert col_types["Academic Role"] == "single_choice"
    assert col_types["Primary Research Tools Used (Select all that apply)"] == "multi_choice"
    assert col_types["Weekly Hours Spent on Data Analysis"] == "numeric"
    assert col_types["The new onboarding workshop clearly explained the research workflow"] == "likert_5"
    assert col_types["I feel confident cleaning survey exports without manual spreadsheet fixes"] == "likert_5"
    assert col_types["How satisfied are you with the current analytics documentation?"] == "likert_5"
    assert col_types["What single improvement would save you the most time each week?"] == "free_text"

    # Verify typo and casing merges actually occurred in cleaned CSV.
    cleaned_df = pd.read_csv(cleaned_csv)
    assert len(cleaned_df) == 42
    roles = set(cleaned_df["Academic Role"].dropna().tolist())
    assert roles == {"Undergraduate", "Graduate Student", "Faculty / Lecturer", "Research Assistant"}
    assert not any("Pyhton" in str(v) for v in cleaned_df["Primary Research Tools Used (Select all that apply)"].dropna())

    # Verify workbook contains both Cleaned Data and Summary Stats sheets.
    wb = openpyxl.load_workbook(cleaned_xlsx)
    assert wb.sheetnames == ["Cleaned Data", "Summary Stats"]
    assert wb["Cleaned Data"].max_row == 43  # 1 header + 42 rows

    # Verify every PNG listed in manifest exists, opens via Pillow, and meets 300 DPI dimensions.
    manifest = json.loads(manifest_json.read_text(encoding="utf-8"))
    assert len(manifest) >= 7
    chart_types = {entry["chart_type"] for entry in manifest}
    assert {"likert_overview", "likert_item", "single_choice", "multi_choice", "numeric_histogram", "response_timeline"} <= chart_types

    for entry in manifest:
        png_path = Path(entry["file"])
        assert png_path.exists()
        assert png_path.stat().st_size > 10_000
        with Image.open(png_path) as img:
            assert img.format == "PNG"
            w, h = img.size
            assert w >= 1800 and h >= 900
            assert w == entry["width_px"] and h == entry["height_px"]


def test_end_to_end_pipeline_xlsx_input(tmp_path: Path) -> None:
    """Verify Excel .xlsx exports produce identical cleaned row counts and valid charts."""
    out_dir = tmp_path / "xlsx_run"
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "run_pipeline.py"),
        "--input",
        str(MESSY_XLSX),
        "--output-dir",
        str(out_dir),
        "--no-per-item-likert",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"XLSX CLI failed:\n{proc.stderr}"

    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["metadata"]["cleaned_rows"] == 42
    manifest = json.loads((out_dir / "charts" / "charts_manifest.json").read_text(encoding="utf-8"))
    assert any(e["chart_type"] == "likert_overview" for e in manifest)
    assert not any(e["chart_type"] == "likert_item" for e in manifest)


def test_standalone_clean_and_chart_scripts(tmp_path: Path) -> None:
    """Verify scripts/clean.py and scripts/chart.py work independently in sequence."""
    clean_dir = tmp_path / "step_clean"
    charts_dir = tmp_path / "step_charts"

    p1 = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "clean.py"),
            "--input",
            str(PROJECT_ROOT / "examples" / "sample_survey.csv"),
            "--output-dir",
            str(clean_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p1.returncode == 0, p1.stderr

    p2 = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "chart.py"),
            "--summary",
            str(clean_dir / "summary.json"),
            "--data",
            str(clean_dir / "cleaned_data.csv"),
            "--output-dir",
            str(charts_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p2.returncode == 0, p2.stderr
    pngs = list(charts_dir.glob("*.png"))
    assert len(pngs) >= 5
    for p in pngs:
        assert p.stat().st_size > 10_000
