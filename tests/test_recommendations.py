"""Course matching, unavailable skill, and zero-budget recommendation tests."""

from backend.data_loader import DataStore
from backend.planning_tools import identify_skill_gaps, match_courses_for_gaps


def test_t03_data_steward_unavailable_course_for_data_governance():
    ds = DataStore()
    skills = ds.get_employee_skills("E2003")
    completed = ds.get_completed_courses("E2003")
    gaps = identify_skill_gaps(skills, "Data Steward", store=ds)["skill_gaps"]
    res = match_courses_for_gaps(gaps, skills, completed, budget=600, store=ds)

    unavail_skills = [u["skill"] for u in res["unavailable_skills"]]
    assert "Data Governance" in unavail_skills
    assert [c["course_id"] for c in res["matched_courses"]] == ["C702"]


def test_t04_zero_budget_only_free_courses():
    ds = DataStore()
    skills = ds.get_employee_skills("E2004")
    completed = ds.get_completed_courses("E2004")
    gaps = identify_skill_gaps(skills, "Data Analyst", store=ds)["skill_gaps"]
    res = match_courses_for_gaps(gaps, skills, completed, budget=0, store=ds)

    assert len(res["matched_courses"]) > 0
    assert all(c["cost"] == 0 for c in res["matched_courses"])
    assert len(res["excluded_by_zero_budget"]) > 0
