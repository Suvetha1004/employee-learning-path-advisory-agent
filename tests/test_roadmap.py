"""Full roadmap, reduced roadmap, and idempotent plan saving tests."""

from pathlib import Path
from backend.data_loader import DataStore
from backend.plan_generator import generate_learning_roadmap, save_learning_plan, list_saved_learning_plans


def test_t01_normal_case_e2001_business_analyst():
    ds = DataStore()
    res = generate_learning_roadmap("E2001", "Business Analyst", weekly_hours=6, budget=600, store=ds)
    assert res["success"] is True
    assert res["recommended_mode"] == "full"
    full = res["full_roadmap"]
    assert full["total_courses"] == 8
    assert full["total_hours"] == 82.0
    assert full["total_cost"] == 510.0
    assert full["estimated_weeks"] == 14


def test_t05_and_t06_limited_time_then_constraints_change():
    ds = DataStore()
    res_t05 = generate_learning_roadmap("E2005", "Data Analyst", weekly_hours=3, budget=600, store=ds)
    assert res_t05["recommended_mode"] == "reduced"
    red_t05 = res_t05["reduced_roadmap"]
    assert red_t05["estimated_weeks"] <= 26
    assert red_t05["total_cost"] <= 600.0
    assert len(red_t05["uncovered_gaps"]) > 0

    res_t06 = generate_learning_roadmap("E2005", "Data Analyst", weekly_hours=8, budget=600, store=ds)
    assert res_t06["recommended_mode"] == "reduced"
    red_t06 = res_t06["reduced_roadmap"]
    assert red_t06["estimated_weeks"] <= 26
    assert red_t06["total_cost"] <= 600.0
    assert red_t06["total_hours"] >= red_t05["total_hours"]


def test_idempotent_plan_saving(tmp_path: Path):
    ds = DataStore()
    db_file = tmp_path / "test_plans.db"
    roadmap = generate_learning_roadmap("E2001", "Business Analyst", weekly_hours=6, budget=600, store=ds)
    first = save_learning_plan(roadmap, db_path=db_file)
    second = save_learning_plan(roadmap, db_path=db_file)
    assert first["saved"] is True
    assert first["duplicate_prevented"] is False
    assert second["duplicate_prevented"] is True
    assert second["plan_id"] == first["plan_id"]
    assert len(list_saved_learning_plans("E2001", db_path=db_file)) == 1
