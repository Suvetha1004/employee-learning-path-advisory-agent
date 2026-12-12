"""Time, budget, and policy constraint validation tests."""

from backend.data_loader import DataStore
from backend.planning_tools import validate_constraints
from backend.validators import validate_advisory_inputs


def test_t09_weekly_hours_above_policy_limit_capped_at_8():
    ds = DataStore()
    courses = [{"course_id": "C101", "title": "Python Basics", "skill": "Python", "level": 1, "hours": 16, "cost": 0}]
    res = validate_constraints(courses, weekly_hours=15, budget=600, store=ds)
    assert res["hours_capped"] is True
    assert res["effective_weekly_hours"] == 8.0
    assert res["estimated_weeks"] == 2
    assert "8" in res["hours_notice"]


def test_negative_hours_and_budget_rejected():
    ds = DataStore()
    res = validate_advisory_inputs("E2001", "Data Analyst", weekly_hours=-2, budget=-100, store=ds)
    assert res["valid"] is False
    assert len(res["errors"]) == 2


def test_below_minimum_weekly_hours_rejected():
    ds = DataStore()
    res = validate_advisory_inputs("E2001", "Data Analyst", weekly_hours=1, budget=300, store=ds)
    assert res["valid"] is False
    assert any("2" in e for e in res["errors"])
