"""Step 3 – Planning Tools: Skill-gap analysis, course matching, prerequisite ordering, and constraint checks."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from backend.data_loader import DataStore, get_data_store
from backend.lookup_tools import competency_lookup_tool, prerequisite_lookup_tool

LEVEL_LABELS = {
    0: "No recorded skill",
    1: "Beginner",
    2: "Intermediate",
    3: "Advanced",
}


def identify_skill_gaps(
    current_skills: Dict[str, int],
    target_role: str,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Compute and rank skill gaps between employee proficiency and target role requirements."""
    ds = store or get_data_store()
    comp = competency_lookup_tool(target_role, store=ds)
    if not comp["found"]:
        return {
            "found": False,
            "error": comp["error"],
            "skill_gaps": [],
            "comparisons": [],
        }

    # Case-insensitive lookup for employee's current skills
    emp_skill_map = {k.strip().lower(): int(v) for k, v in current_skills.items()}
    role_desc = comp.get("description", "")

    comparisons: List[Dict[str, Any]] = []
    gaps: List[Dict[str, Any]] = []

    for item in comp["competencies"]:
        skill = item["skill"]
        req = int(item["required_proficiency"])
        matrix_order = int(item["matrix_order"])
        curr = emp_skill_map.get(skill.lower(), 0)
        gap = max(0, req - curr)

        if gap >= 2:
            gap_severity = "High"
        elif gap == 1:
            gap_severity = "Moderate"
        else:
            gap_severity = "Met"

        why_required = (
            f"Required at Level {req} ({LEVEL_LABELS.get(req, str(req))}) for {comp['role']}."
            + (f" Role scope: {role_desc}" if role_desc else "")
        )

        entry = {
            "skill": skill,
            "current_proficiency": curr,
            "current_label": LEVEL_LABELS.get(curr, f"Level {curr}"),
            "required_proficiency": req,
            "required_label": LEVEL_LABELS.get(req, f"Level {req}"),
            "gap": gap,
            "gap_severity": gap_severity,
            "matrix_order": matrix_order,
            "why_required": why_required,
        }
        comparisons.append(entry)
        if gap > 0:
            gaps.append(entry)

    # Rule R8: biggest level gap first; if equal, order in competency_matrix.xlsx
    gaps.sort(key=lambda x: (-x["gap"], x["matrix_order"]))
    for rank, g in enumerate(gaps, start=1):
        g["priority_rank"] = rank

    # Also assign priority_rank on comparisons
    rank_lookup = {g["skill"]: g["priority_rank"] for g in gaps}
    for c in comparisons:
        c["priority_rank"] = rank_lookup.get(c["skill"])

    return {
        "found": True,
        "target_role": comp["role"],
        "role_description": role_desc,
        "comparisons": comparisons,
        "skill_gaps": gaps,
        "total_gaps": len(gaps),
    }


def match_courses_for_gaps(
    skill_gaps: List[Dict[str, Any]],
    current_skills: Dict[str, int],
    completed_courses: List[str],
    budget: Optional[float] = None,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Match catalogue courses to each missing skill gap without inventing courses or repeating completed ones."""
    ds = store or get_data_store()
    completed_set = {c.strip().upper() for c in completed_courses}
    emp_skill_map = {k.strip().lower(): int(v) for k, v in current_skills.items()}

    matched_courses: List[Dict[str, Any]] = []
    unavailable_skills: List[Dict[str, Any]] = []
    excluded_by_zero_budget: List[Dict[str, Any]] = []

    zero_budget_mode = budget is not None and float(budget) == 0.0

    for gap in skill_gaps:
        skill = gap["skill"]
        curr_level = emp_skill_map.get(skill.lower(), 0)
        req_level = int(gap["required_proficiency"])
        priority_rank = int(gap.get("priority_rank", 99))

        skill_courses = ds.courses_df[ds.courses_df["skill"].str.lower() == skill.lower()].sort_values("level")
        if skill_courses.empty:
            unavailable_skills.append(
                {
                    "skill": skill,
                    "current_proficiency": curr_level,
                    "required_proficiency": req_level,
                    "gap": gap["gap"],
                    "message": f"No course is available in the catalogue for '{skill}'. Escalate to the Learning team.",
                }
            )
            continue

        # Select courses needed to progress from curr_level + 1 up to req_level
        needed = skill_courses[(skill_courses["level"] > curr_level) & (skill_courses["level"] <= req_level)]
        if needed.empty:
            # Fallback if catalogue only has courses at <= req_level not yet completed
            needed = skill_courses[skill_courses["level"] <= req_level]

        for _, row in needed.iterrows():
            cid = row["course_id"]
            if cid in completed_set:
                continue
            course_obj = {
                "course_id": cid,
                "title": row["title"],
                "skill": row["skill"],
                "level": int(row["level"]),
                "hours": float(row["hours"]),
                "cost": float(row["cost"]),
                "prerequisite_id": _clean_id(row["prerequisite_id"]),
                "priority_rank": priority_rank,
                "skill_gap": int(gap["gap"]),
                "matrix_order": int(gap["matrix_order"]),
                "is_prerequisite_addon": False,
                "recommendation_reason": (
                    f"Addresses {skill} gap (current Level {curr_level} → required Level {req_level}, "
                    f"priority #{priority_rank})."
                ),
            }
            if zero_budget_mode and course_obj["cost"] > 0:
                excluded_by_zero_budget.append(
                    {
                        **course_obj,
                        "exclusion_reason": f"Excluded due to zero budget policy (Rule R7): cost is {course_obj['cost']} CU.",
                    }
                )
            else:
                matched_courses.append(course_obj)

    return {
        "matched_courses": matched_courses,
        "unavailable_skills": unavailable_skills,
        "excluded_by_zero_budget": excluded_by_zero_budget,
    }


def _clean_id(val: Any) -> Optional[str]:
    if val is None:
        return None
    try:
        import pandas as pd
        if pd.isna(val):
            return None
    except Exception:
        pass
    s = str(val).strip().upper()
    if s in {"", "-", "NONE", "NULL", "NAN", "N/A", "<NA>"}:
        return None
    return s


def _is_prerequisite_met(
    prereq_course: Dict[str, Any],
    current_skills: Dict[str, int],
    completed_set: set[str],
    planned_ids: set[str],
) -> Tuple[bool, str]:
    """Apply Policy Rule R6: met if completed, already in planned list, or employee skill >= prereq level."""
    pid = prereq_course.get("course_id")
    if not pid:
        return True, "No prerequisite required."
    if pid in completed_set:
        return True, f"Prerequisite {pid} ({prereq_course['title']}) is already completed."
    emp_skill_map = {k.strip().lower(): int(v) for k, v in current_skills.items()}
    emp_lvl = emp_skill_map.get(prereq_course["skill"].lower(), 0)
    if emp_lvl >= int(prereq_course["level"]):
        return (
            True,
            f"Prerequisite {pid} ({prereq_course['title']}) is met by existing {prereq_course['skill']} proficiency (Level {emp_lvl} ≥ {prereq_course['level']}).",
        )
    if pid in planned_ids:
        return True, f"Prerequisite {pid} ({prereq_course['title']}) is scheduled earlier in the plan."
    return False, f"Prerequisite {pid} ({prereq_course['title']}) is missing and must be completed first."


def validate_and_order_prerequisites(
    courses: List[Dict[str, Any]],
    current_skills: Dict[str, int],
    completed_courses: List[str],
    budget: Optional[float] = None,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Validate prerequisites (Rules R5 & R6), inject missing foundation courses, and topologically sort."""
    ds = store or get_data_store()
    completed_set = {c.strip().upper() for c in completed_courses}
    zero_budget_mode = budget is not None and float(budget) == 0.0

    course_catalogue = {
        row["course_id"]: {
            "course_id": row["course_id"],
            "title": row["title"],
            "skill": row["skill"],
            "level": int(row["level"]),
            "hours": float(row["hours"]),
            "cost": float(row["cost"]),
            "prerequisite_id": _clean_id(row["prerequisite_id"]),
        }
        for _, row in ds.courses_df.iterrows()
    }

    selected_map: Dict[str, Dict[str, Any]] = {c["course_id"]: dict(c) for c in courses}
    added_prerequisites: List[str] = []
    validation_records: List[Dict[str, Any]] = []
    blocked_courses: List[Dict[str, Any]] = []

    # Expand missing prerequisites iteratively
    pending_ids = list(selected_map.keys())
    checked_ids = set()
    while pending_ids:
        cid = pending_ids.pop(0)
        if cid in checked_ids:
            continue
        checked_ids.add(cid)
        course = selected_map[cid]
        prereq_id = course.get("prerequisite_id")
        if not prereq_id:
            continue

        if prereq_id not in course_catalogue:
            blocked_courses.append(
                {
                    **course,
                    "exclusion_reason": f"Missing invalid prerequisite '{prereq_id}' not found in catalogue.",
                }
            )
            selected_map.pop(cid, None)
            continue

        prereq_info = course_catalogue[prereq_id]
        met_before_add, reason = _is_prerequisite_met(
            prereq_info, current_skills, completed_set, set(selected_map.keys())
        )
        if not met_before_add:
            if zero_budget_mode and prereq_info["cost"] > 0:
                blocked_courses.append(
                    {
                        **course,
                        "exclusion_reason": (
                            f"Requires prerequisite {prereq_id} ({prereq_info['title']}, cost {prereq_info['cost']} CU), "
                            "which exceeds zero budget."
                        ),
                    }
                )
                selected_map.pop(cid, None)
                continue

            # Inject foundation course
            addon = {
                **prereq_info,
                "priority_rank": course.get("priority_rank", 99),
                "skill_gap": course.get("skill_gap", 1),
                "matrix_order": course.get("matrix_order", 99),
                "is_prerequisite_addon": True,
                "recommendation_reason": f"Added as required prerequisite for {cid} ({course['title']}).",
            }
            selected_map[prereq_id] = addon
            added_prerequisites.append(prereq_id)
            pending_ids.append(prereq_id)

    # Topological sort preserving priority order (Kahn's algorithm)
    remaining = dict(selected_map)
    ordered: List[Dict[str, Any]] = []
    placed_ids = set(completed_set)

    while remaining:
        ready = []
        for cid, c in remaining.items():
            pid = c.get("prerequisite_id")
            if not pid or pid in placed_ids or pid not in remaining:
                # Double check if pid is actually met or in placed_ids
                if pid and pid not in placed_ids:
                    prereq_info = course_catalogue.get(pid)
                    if prereq_info:
                        met, _ = _is_prerequisite_met(prereq_info, current_skills, completed_set, placed_ids)
                        if not met:
                            continue
                ready.append(c)

        if not ready:
            # Cycle safeguard
            cycle_ids = list(remaining.keys())
            for cid in cycle_ids:
                blocked_courses.append(
                    {**remaining[cid], "exclusion_reason": "Circular prerequisite dependency detected."}
                )
            break

        ready.sort(
            key=lambda x: (
                0 if x.get("is_prerequisite_addon") else 1,
                int(x.get("priority_rank", 99)),
                int(x.get("matrix_order", 99)),
                int(x.get("level", 1)),
                x["course_id"],
            )
        )
        chosen = ready[0]
        ordered.append(chosen)
        placed_ids.add(chosen["course_id"])
        remaining.pop(chosen["course_id"])

    # Build per-course validation records for Prerequisite Validation Page (Module F)
    seen_in_order: set[str] = set()
    for c in ordered:
        cid = c["course_id"]
        pid = c.get("prerequisite_id")
        if not pid:
            validation_records.append(
                {
                    "course_id": cid,
                    "course_title": c["title"],
                    "skill": c["skill"],
                    "level": c["level"],
                    "required_prerequisite": None,
                    "required_prerequisite_title": None,
                    "status": "Satisfied",
                    "missing_prerequisite": None,
                    "reason": "No prerequisite required.",
                    "available": True,
                }
            )
        else:
            prereq_info = course_catalogue.get(pid, {})
            met_direct, direct_reason = _is_prerequisite_met(
                prereq_info, current_skills, completed_set, seen_in_order
            )
            if pid in completed_set:
                status = "Satisfied (Completed)"
                missing = None
            elif pid in seen_in_order:
                status = "Sequenced (Prerequisite Included First)"
                missing = pid if pid in added_prerequisites else None
            elif met_direct:
                status = "Satisfied (Skill Proficiency)"
                missing = None
            else:
                status = "Missing Prerequisite"
                missing = pid

            validation_records.append(
                {
                    "course_id": cid,
                    "course_title": c["title"],
                    "skill": c["skill"],
                    "level": c["level"],
                    "required_prerequisite": pid,
                    "required_prerequisite_title": prereq_info.get("title"),
                    "status": status,
                    "missing_prerequisite": missing,
                    "reason": direct_reason,
                    "available": True,
                }
            )
        seen_in_order.add(cid)

    for b in blocked_courses:
        validation_records.append(
            {
                "course_id": b["course_id"],
                "course_title": b["title"],
                "skill": b["skill"],
                "level": b["level"],
                "required_prerequisite": b.get("prerequisite_id"),
                "required_prerequisite_title": course_catalogue.get(b.get("prerequisite_id") or "", {}).get("title"),
                "status": "Unavailable",
                "missing_prerequisite": b.get("prerequisite_id"),
                "reason": b["exclusion_reason"],
                "available": False,
            }
        )

    return {
        "ordered_courses": ordered,
        "added_prerequisites": added_prerequisites,
        "validation_records": validation_records,
        "blocked_courses": blocked_courses,
        "all_prerequisites_valid": len(blocked_courses) == 0,
    }


def validate_constraints(
    ordered_courses: List[Dict[str, Any]],
    weekly_hours: float,
    budget: float,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Evaluate total hours, duration in weeks, and cost against user constraints & learning policy."""
    ds = store or get_data_store()
    policy = ds.policy

    # Rule R2: Weekly study limit 2 to 8 hours
    requested_hours = float(weekly_hours)
    hours_capped = False
    hours_notice: Optional[str] = None
    effective_weekly_hours = requested_hours

    if requested_hours > policy.max_weekly_hours:
        effective_weekly_hours = policy.max_weekly_hours
        hours_capped = True
        hours_notice = (
            f"Requested {requested_hours:g} hours/week exceeds the policy weekly limit of "
            f"{policy.max_weekly_hours:g} hours/week (Rule R2). Planning with {policy.max_weekly_hours:g} hours/week."
        )

    # Rule R1: Annual budget cap 600 CU
    requested_budget = float(budget)
    effective_budget = min(requested_budget, policy.annual_budget_cap)
    budget_capped = requested_budget > policy.annual_budget_cap
    budget_notice: Optional[str] = None
    if budget_capped:
        budget_notice = (
            f"Requested budget {requested_budget:g} {policy.currency_unit} exceeds the annual policy cap of "
            f"{policy.annual_budget_cap:g} {policy.currency_unit} (Rule R1). Capping allowable spend at "
            f"{policy.annual_budget_cap:g} {policy.currency_unit}; excess budget is not approved."
        )

    total_hours = sum(float(c["hours"]) for c in ordered_courses)
    total_cost = sum(float(c["cost"]) for c in ordered_courses)
    estimated_weeks = math.ceil(total_hours / effective_weekly_hours) if effective_weekly_hours > 0 and total_hours > 0 else 0
    max_hours_allowed = effective_weekly_hours * policy.max_duration_weeks

    within_budget = total_cost <= effective_budget
    within_time = estimated_weeks <= policy.max_duration_weeks

    return {
        "total_hours": total_hours,
        "total_cost": total_cost,
        "requested_weekly_hours": requested_hours,
        "effective_weekly_hours": effective_weekly_hours,
        "hours_capped": hours_capped,
        "hours_notice": hours_notice,
        "estimated_weeks": estimated_weeks,
        "max_duration_weeks": policy.max_duration_weeks,
        "max_hours_allowed": max_hours_allowed,
        "requested_budget": requested_budget,
        "effective_budget": effective_budget,
        "annual_budget_cap": policy.annual_budget_cap,
        "budget_capped": budget_capped,
        "budget_notice": budget_notice,
        "remaining_budget": round(effective_budget - total_cost, 2),
        "within_budget": within_budget,
        "within_time": within_time,
        "all_constraints_satisfied": within_budget and within_time,
        "budget_status": "Within budget" if within_budget else "Over budget",
        "time_status": "Fits in the planning period" if within_time else "Exceeds 26-week planning period",
        "currency_unit": policy.currency_unit,
    }
