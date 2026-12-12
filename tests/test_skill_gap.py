"""Skill-gap calculation and ranking tests."""

from backend.data_loader import DataStore
from backend.planning_tools import identify_skill_gaps


def test_e2001_business_analyst_skill_gaps():
    ds = DataStore()
    skills = ds.get_employee_skills("E2001")
    res = identify_skill_gaps(skills, "Business Analyst", store=ds)
    assert res["found"] is True
    gap_map = {g["skill"]: g["gap"] for g in res["skill_gaps"]}
    assert gap_map == {
        "Excel": 3,
        "Requirements Gathering": 2,
        "Communication": 2,
        "SQL": 1,
    }
    # Priority order: biggest gap first, then competency matrix order
    assert [g["skill"] for g in res["skill_gaps"]] == [
        "Excel",
        "Requirements Gathering",
        "Communication",
        "SQL",
    ]


def test_t08_e2006_business_analyst_no_skill_gap():
    ds = DataStore()
    skills = ds.get_employee_skills("E2006")
    res = identify_skill_gaps(skills, "Business Analyst", store=ds)
    assert res["found"] is True
    assert res["total_gaps"] == 0
    assert res["skill_gaps"] == []


def test_invalid_role_returns_not_found():
    ds = DataStore()
    res = identify_skill_gaps({"Python": 2}, "Chief Astronaut", store=ds)
    assert res["found"] is False
    assert "not in the competency matrix" in res["error"]
