"""Dataset loading, banner handling, normalization, and validation tests."""

from pathlib import Path
import shutil
import pytest

from backend.data_loader import DataStore


def test_primary_datasets_load_successfully():
    ds = DataStore()
    report = ds.validation_report
    assert report.valid is True
    assert report.files_status["employee_skills.csv"]["loaded"] is True
    assert report.files_status["courses.csv"]["loaded"] is True
    assert report.files_status["competency_matrix.xlsx"]["loaded"] is True
    assert report.files_status["learning_policy.pdf"]["loaded"] is True
    assert len(ds.list_employees()) == 6
    assert len(ds.courses_df) == 17
    assert ds.list_roles() == ["Data Analyst", "Business Analyst", "Data Steward"]
    assert ds.policy.annual_budget_cap == 600.0
    assert ds.policy.min_weekly_hours == 2.0
    assert ds.policy.max_weekly_hours == 8.0
    assert ds.policy.max_duration_weeks == 26


def test_missing_dataset_reports_error(tmp_path: Path):
    ds = DataStore(data_dir=tmp_path)
    assert ds.validation_report.valid is False
    assert len(ds.validation_report.errors) >= 4


def test_banner_line_and_duplicate_course_handling(tmp_path: Path):
    src = Path(r"C:\Users\Suvetha\.gemini\antigravity\scratch\employee-learning-path\data")
    for name in ["employee_skills.csv", "completed_courses.csv", "competency_matrix.xlsx", "learning_policy.pdf"]:
        shutil.copy(src / name, tmp_path / name)

    # Write courses.csv with leading synthetic banner row + duplicate C101 + negative cost row
    (tmp_path / "courses.csv").write_text(
        "SYNTHETIC DEMONSTRATION DATA - NOT REAL\n"
        "ID,Title,Skill,Level,Hours,Cost,Needs\n"
        "C101,Python Basics,Python,1,12,0,-\n"
        "C101,Python Basics Duplicate,Python,1,12,0,-\n"
        "C999,Invalid Course,Python,1,-5,10,-\n",
        encoding="utf-8",
    )
    ds = DataStore(data_dir=tmp_path)
    assert ds.validation_report.valid is True
    assert len(ds.courses_df) == 1
    assert ds.courses_df.iloc[0]["course_id"] == "C101"
    assert len(ds.validation_report.warnings) >= 2
