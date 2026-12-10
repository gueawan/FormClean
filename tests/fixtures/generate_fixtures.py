"""Deterministically generate messy Google Forms CSV and XLSX fixtures for testing."""

from __future__ import annotations

import csv
from pathlib import Path
import random

import openpyxl

FIXTURES_DIR = Path(__file__).resolve().parent


def build_messy_rows() -> tuple[list[str], list[list[str]]]:
    rng = random.Random(42)

    # Deliberately messy headers with extra whitespace and non-standard names.
    headers = [
        "  Submitted On  ",
        "Academic   Role ",
        "Primary Research Tools Used (Select all that apply) ",
        "Weekly Hours Spent on Data Analysis",
        "The new onboarding workshop clearly explained the research workflow",
        "I feel confident cleaning survey exports without manual spreadsheet fixes",
        "How satisfied are you with the current analytics documentation?",
        "What single improvement would save you the most time each week?",
    ]

    role_variants = [
        "Undergraduate", "undergraduate ", "  UNDERGRADUATE", "Undergraduate",
        "Graduate Student", "graduate student", "Graduate Student  ",
        "Faculty / Lecturer", "faculty / lecturer",
        "Research Assistant", "research assistant ",
    ]
    tool_pool = ["Python", "R", "SPSS", "Excel", "Google Sheets", "SQL", "Tableau"]
    tool_messy_map = {
        "Python": ["Python", "python ", " PYTHON", "Python"],
        "Excel": ["Excel", "excel", "EXCEL "],
        "Google Sheets": ["Google Sheets", "google sheets ", "Google sheets"],
        "SQL": ["SQL", "sql", "Sql "],
        "SPSS": ["SPSS", "spss"],
        "R": ["R", "r"],
        "Tableau": ["Tableau", "tableau "],
    }

    prefixed_labels = {
        1: "1 - Strongly Disagree",
        2: "2 - Disagree",
        3: "3 - Neutral",
        4: "4 - Agree",
        5: "5 - Strongly Agree",
    }
    verbal_labels = {
        1: "Very Dissatisfied",
        2: "Dissatisfied",
        3: "Neutral",
        4: "Satisfied",
        5: "Very Satisfied",
    }
    feedback_pool = [
        "Automate duplicate row cleanup and chart formatting for thesis chapters.",
        "Better examples for visualizing 5-point Likert items without overlapping labels.",
        "Faster export from Google Forms directly into clean Excel sheets and PNG figures.",
        "Provide clearer guidance on handling missing values and checkbox columns.",
        "Reduce repetitive manual re-labeling of capitalized survey responses in spreadsheets.",
        "Include summary tables with mean, standard deviation, and top-two box percentages.",
    ]

    rows: list[list[str]] = []
    for i in range(42):
        day = 1 + (i % 7)
        hour = 8 + (i % 11)
        minute = (i * 7) % 60
        ts = f"12/{day:02d}/2026 {hour:02d}:{minute:02d}:15"
        if i % 5 == 0:
            ts = f"  {ts}  "

        role = rng.choice(role_variants)
        # Inject two deliberate spelling typos into dominant role categories.
        if i == 9:
            role = "Undergradute "
        elif i == 23:
            role = "Graduat Student"

        chosen_tools = rng.sample(tool_pool, k=rng.randint(1, 3))
        rendered_tools = [rng.choice(tool_messy_map[t]) for t in chosen_tools]
        if i == 14:
            rendered_tools[0] = "Pyhton"
        tools_cell = ", ".join(rendered_tools)

        hours = str(rng.choice([2, 4, 5, 6, 8, 10, 12, 15, 18, 20]))
        if i % 8 == 0:
            hours = f" {hours} "

        likert_num = rng.choices([1, 2, 3, 4, 5], weights=[3, 7, 15, 40, 35], k=1)[0]
        likert_pref = rng.choices([1, 2, 3, 4, 5], weights=[5, 10, 20, 38, 27], k=1)[0]
        likert_verb = rng.choices([1, 2, 3, 4, 5], weights=[4, 8, 18, 42, 28], k=1)[0]

        likert_num_cell = f" {likert_num} " if i % 4 == 0 else str(likert_num)
        likert_pref_cell = prefixed_labels[likert_pref]
        if i == 11:
            likert_pref_cell = "  4 - agree "
        likert_verb_cell = verbal_labels[likert_verb]
        if i == 17:
            likert_verb_cell = "very satisfid"

        feedback = rng.choice(feedback_pool)
        if i % 3 == 0:
            feedback = f"  {feedback}   "

        # Inject realistic missing tokens across several rows.
        if i == 5:
            role = "N/A"
            likert_num_cell = ""
        elif i == 12:
            hours = "-"
            feedback = "   "
        elif i == 21:
            tools_cell = "na"
            likert_verb_cell = "null"
        elif i == 33:
            likert_pref_cell = ""

        rows.append(
            [
                ts,
                role,
                tools_cell,
                hours,
                likert_num_cell,
                likert_pref_cell,
                likert_verb_cell,
                feedback,
            ]
        )

    # Inject 2 exact duplicate rows (with trailing-space noise on one).
    rows.append(list(rows[2]))
    noisy_exact = [f" {cell} " if cell else "" for cell in rows[6]]
    rows.append(noisy_exact)

    # Inject 2 accidental double-submissions (different timestamp, identical answers).
    double_submit_1 = list(rows[3])
    double_submit_1[0] = "12/04/2026 11:21:42"
    rows.append(double_submit_1)

    double_submit_2 = list(rows[10])
    double_submit_2[0] = "12/04/2026 18:10:59"
    rows.append(double_submit_2)

    # Inject 1 completely blank row.
    rows.append(["", "   ", "", "", "", "", "", ""])

    return headers, rows


def write_fixtures() -> tuple[Path, Path]:
    headers, rows = build_messy_rows()
    csv_path = FIXTURES_DIR / "messy_survey.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        writer.writerows(rows)

    xlsx_path = FIXTURES_DIR / "messy_survey.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Form Responses 1"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    wb.save(xlsx_path)

    return csv_path, xlsx_path


if __name__ == "__main__":
    csv_out, xlsx_out = write_fixtures()
    print(f"Wrote {csv_out} and {xlsx_out}")
