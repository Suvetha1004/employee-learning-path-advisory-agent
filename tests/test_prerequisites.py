"""Prerequisite validation and topological ordering tests."""

from backend.data_loader import DataStore
from backend.planning_tools import (
    identify_skill_gaps,
    match_courses_for_gaps,
    validate_and_order_prerequisites,
)


def test_t02_e2002_adds_c101_before_c205():
    ds = DataStore()
    skills = ds.get_employee_skills("E2002")
    completed = ds.get_completed_courses("E2002")
    gaps = identify_skill_gaps(skills, "Business Analyst", store=ds)["skill_gaps"]
    matched = match_courses_for_gaps(gaps, skills, completed, budget=600, store=ds)["matched_courses"]
    prereq_res = validate_and_order_prerequisites(matched, skills, completed, budget=600, store=ds)

    ids = [c["course_id"] for c in prereq_res["ordered_courses"]]
    assert "C101" in ids
    assert "C205" in ids
    assert ids.index("C101") < ids.index("C205")
    assert "C101" in prereq_res["added_prerequisites"]
    assert prereq_res["all_prerequisites_valid"] is True
