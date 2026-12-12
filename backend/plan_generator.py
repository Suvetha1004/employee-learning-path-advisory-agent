"""Step 4 – Plan Generation Tool: Full & Reduced Learning Roadmaps and Idempotent Plan Saving."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import settings
from backend.data_loader import DataStore, get_data_store
from backend.planning_tools import (
    identify_skill_gaps,
    match_courses_for_gaps,
    validate_and_order_prerequisites,
    validate_constraints,
)


def _assign_phases_and_schedule(
    ordered_courses: List[Dict[str, Any]],
    weekly_hours: float,
) -> List[Dict[str, Any]]:
    """Annotate each course with learning phase, week range, and expected outcome."""
    if not ordered_courses:
        return []
    wh = max(float(weekly_hours), 1.0)
    cum_hours = 0.0
    scheduled: List[Dict[str, Any]] = []

    for idx, c in enumerate(ordered_courses, start=1):
        hrs = float(c["hours"])
        start_week = math.floor(cum_hours / wh) + 1
        cum_hours += hrs
        end_week = math.ceil(cum_hours / wh)

        if c.get("is_prerequisite_addon") or int(c["level"]) == 1:
            phase = "Phase 1: Foundations & Prerequisites"
        elif int(c["level"]) == 2:
            phase = "Phase 2: Core Role Capabilities"
        else:
            phase = "Phase 3: Advanced Mastery"

        scheduled.append(
            {
                **c,
                "sequence_order": idx,
                "phase": phase,
                "start_week": start_week,
                "end_week": max(start_week, end_week),
                "expected_outcome": f"Develop {c['skill']} toward Level {c['level']} proficiency through {c['title']}.",
            }
        )
    return scheduled


def _build_reduced_courses(
    full_ordered: List[Dict[str, Any]],
    current_skills: Dict[str, int],
    completed_courses: List[str],
    effective_weekly_hours: float,
    effective_budget: float,
    max_duration_weeks: int,
    store: DataStore,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Select highest-priority courses (with prerequisites) fitting time & budget constraints."""
    max_hours = effective_weekly_hours * max_duration_weeks
    completed_set = {c.strip().upper() for c in completed_courses}
    emp_skill_map = {k.strip().lower(): int(v) for k, v in current_skills.items()}
    course_map = {c["course_id"]: c for c in full_ordered}

    # Build ordered priority list of non-addon courses first (Rule R8: biggest gap, then matrix order)
    # Wait: if full_ordered already has addons, keep dependencies linked so adding a course brings its unmet prereq chain.
    def _prereq_chain_needed(cid: str, already_selected: set[str]) -> List[Dict[str, Any]]:
        chain: List[Dict[str, Any]] = []
        curr_id = cid
        visited = set()
        while curr_id and curr_id not in visited:
            visited.add(curr_id)
            c = course_map.get(curr_id)
            if not c or curr_id in already_selected or curr_id in completed_set:
                break
            chain.append(c)
            pid = c.get("prerequisite_id")
            if not pid or pid in completed_set or pid in already_selected:
                break
            prereq_obj = course_map.get(pid)
            if prereq_obj and emp_skill_map.get(prereq_obj["skill"].lower(), 0) >= int(prereq_obj["level"]):
                break
            curr_id = pid
        chain.reverse()
        return chain

    # Sort candidates by priority_rank (biggest gap first), matrix_order, then level
    candidates = sorted(
        full_ordered,
        key=lambda x: (
            int(x.get("priority_rank", 99)),
            int(x.get("matrix_order", 99)),
            int(x.get("level", 1)),
            x["course_id"],
        ),
    )

    selected_ids: set[str] = set()
    selected_list: List[Dict[str, Any]] = []
    running_hours = 0.0
    running_cost = 0.0

    for cand in candidates:
        cid = cand["course_id"]
        if cid in selected_ids:
            continue
        bundle = _prereq_chain_needed(cid, selected_ids)
        if not bundle:
            continue
        bundle_hours = sum(float(b["hours"]) for b in bundle)
        bundle_cost = sum(float(b["cost"]) for b in bundle)

        if (running_hours + bundle_hours <= max_hours) and (running_cost + bundle_cost <= effective_budget):
            for b in bundle:
                if b["course_id"] not in selected_ids:
                    selected_ids.add(b["course_id"])
                    selected_list.append(b)
                    running_hours += float(b["hours"])
                    running_cost += float(b["cost"])

    # Re-run topological ordering on reduced selection
    reordered = validate_and_order_prerequisites(
        selected_list,
        current_skills=current_skills,
        completed_courses=completed_courses,
        budget=effective_budget,
        store=store,
    )["ordered_courses"]

    included_ids = {c["course_id"] for c in reordered}
    excluded: List[Dict[str, Any]] = []
    for c in full_ordered:
        if c["course_id"] not in included_ids:
            reasons: List[str] = []
            if running_cost + float(c["cost"]) > effective_budget:
                reasons.append(f"exceeds remaining budget ({effective_budget:g} CU)")
            if running_hours + float(c["hours"]) > max_hours:
                reasons.append(f"exceeds {max_duration_weeks}-week time limit ({max_hours:g} hours max)")
            if not reasons:
                reasons.append("deferred because a required prerequisite or higher-priority skill took precedence")
            excluded.append(
                {
                    **c,
                    "exclusion_reason": "Excluded from reduced roadmap: " + " and ".join(reasons) + ".",
                }
            )

    return reordered, excluded


def generate_learning_roadmap(
    employee_id: str,
    target_role: str,
    weekly_hours: float,
    budget: float,
    skill_overrides: Optional[Dict[str, int]] = None,
    completed_courses_override: Optional[List[str]] = None,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Step 4: Generate Full and (when constraints require) Reduced Personalized Learning Roadmaps."""
    ds = store or get_data_store()
    eid = employee_id.strip().upper()

    base_skills = ds.get_employee_skills(eid)
    current_skills = {**base_skills, **(skill_overrides or {})}
    completed = completed_courses_override if completed_courses_override is not None else ds.get_completed_courses(eid)

    gap_result = identify_skill_gaps(current_skills=current_skills, target_role=target_role, store=ds)
    if not gap_result["found"]:
        return {"success": False, "error": gap_result["error"]}

    gaps = gap_result["skill_gaps"]
    if not gaps:
        constraints = validate_constraints([], weekly_hours=weekly_hours, budget=budget, store=ds)
        return {
            "success": True,
            "employee_id": eid,
            "target_role": gap_result["target_role"],
            "role_description": gap_result["role_description"],
            "current_skills": current_skills,
            "completed_courses": completed,
            "skill_comparisons": gap_result["comparisons"],
            "skill_gaps": [],
            "no_gap": True,
            "message": f"Employee {eid} already meets all required competencies for {gap_result['target_role']}. No course is needed.",
            "recommended_mode": "none",
            "full_roadmap": {
                "type": "full",
                "courses": [],
                "total_courses": 0,
                "total_hours": 0,
                "total_cost": 0,
                "estimated_weeks": 0,
                "excluded_courses": [],
                "uncovered_gaps": [],
                "constraints": constraints,
            },
            "reduced_roadmap": None,
            "active_roadmap": {
                "type": "full",
                "courses": [],
                "total_courses": 0,
                "total_hours": 0,
                "total_cost": 0,
                "estimated_weeks": 0,
                "excluded_courses": [],
                "uncovered_gaps": [],
                "constraints": constraints,
            },
            "prerequisite_validation": [],
            "added_prerequisites": [],
            "unavailable_skills": [],
            "assumptions": [
                f"Skill level scale: 0 (none) to 3 (advanced).",
                f"Policy rules applied from {ds.policy.document_id}.",
                ds.policy.no_guarantee_statement,
            ],
        }

    # Match full catalogue courses first (without budget=0 filter for the Full Roadmap comparison,
    # unless budget==0 in which case Rule R7 restricts active recommendations to free courses).
    full_match = match_courses_for_gaps(
        skill_gaps=gaps,
        current_skills=current_skills,
        completed_courses=completed,
        budget=None,
        store=ds,
    )
    full_prereq = validate_and_order_prerequisites(
        full_match["matched_courses"],
        current_skills=current_skills,
        completed_courses=completed,
        budget=None,
        store=ds,
    )
    full_ordered = full_prereq["ordered_courses"]
    full_constraints = validate_constraints(full_ordered, weekly_hours=weekly_hours, budget=budget, store=ds)
    full_scheduled = _assign_phases_and_schedule(full_ordered, full_constraints["effective_weekly_hours"])

    zero_budget = float(budget) == 0.0
    needs_reduction = (not full_constraints["all_constraints_satisfied"]) or zero_budget

    unavailable_skill_names = {u["skill"] for u in full_match["unavailable_skills"]}

    def _compute_uncovered_gaps(included_courses: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        covered_skills = {c["skill"] for c in included_courses}
        uncovered: List[Dict[str, Any]] = []
        for g in gaps:
            sk = g["skill"]
            if sk in unavailable_skill_names:
                uncovered.append({**g, "reason": "No course available in catalogue."})
                continue
            # Check if all target courses up to required proficiency were included
            needed_for_skill = [c for c in full_ordered if c["skill"] == sk]
            included_for_skill = {c["course_id"] for c in included_courses if c["skill"] == sk}
            missing_for_skill = [c for c in needed_for_skill if c["course_id"] not in included_for_skill]
            if missing_for_skill:
                uncovered.append(
                    {
                        **g,
                        "reason": (
                            f"Partially covered or deferred ({len(missing_for_skill)} course(s) excluded: "
                            + ", ".join(m["course_id"] for m in missing_for_skill)
                            + ")."
                        ),
                    }
                )
            elif sk not in covered_skills and needed_for_skill:
                uncovered.append({**g, "reason": "Not covered within current constraints."})
        return uncovered

    full_roadmap = {
        "type": "full",
        "courses": full_scheduled,
        "total_courses": len(full_scheduled),
        "total_hours": full_constraints["total_hours"],
        "total_cost": full_constraints["total_cost"],
        "estimated_weeks": full_constraints["estimated_weeks"],
        "excluded_courses": full_prereq["blocked_courses"],
        "uncovered_gaps": [
            {**g, "reason": "No course available in catalogue."}
            for g in gaps
            if g["skill"] in unavailable_skill_names
        ],
        "constraints": full_constraints,
    }

    reduced_roadmap = None
    if needs_reduction:
        if zero_budget:
            # Rule R7: Only free courses (cost == 0) + free prerequisite chains
            free_match = match_courses_for_gaps(
                skill_gaps=gaps,
                current_skills=current_skills,
                completed_courses=completed,
                budget=0.0,
                store=ds,
            )
            free_prereq = validate_and_order_prerequisites(
                free_match["matched_courses"],
                current_skills=current_skills,
                completed_courses=completed,
                budget=0.0,
                store=ds,
            )
            red_candidates = free_prereq["ordered_courses"]
            # Also enforce time limit on free courses
            red_ordered, time_excluded = _build_reduced_courses(
                red_candidates,
                current_skills=current_skills,
                completed_courses=completed,
                effective_weekly_hours=full_constraints["effective_weekly_hours"],
                effective_budget=0.0,
                max_duration_weeks=ds.policy.max_duration_weeks,
                store=ds,
            )
            excluded_courses = free_match["excluded_by_zero_budget"] + free_prereq["blocked_courses"] + time_excluded
        else:
            red_ordered, excluded_courses = _build_reduced_courses(
                full_ordered,
                current_skills=current_skills,
                completed_courses=completed,
                effective_weekly_hours=full_constraints["effective_weekly_hours"],
                effective_budget=full_constraints["effective_budget"],
                max_duration_weeks=ds.policy.max_duration_weeks,
                store=ds,
            )

        red_constraints = validate_constraints(red_ordered, weekly_hours=weekly_hours, budget=budget, store=ds)
        red_scheduled = _assign_phases_and_schedule(red_ordered, red_constraints["effective_weekly_hours"])
        reduced_roadmap = {
            "type": "reduced",
            "courses": red_scheduled,
            "total_courses": len(red_scheduled),
            "total_hours": red_constraints["total_hours"],
            "total_cost": red_constraints["total_cost"],
            "estimated_weeks": red_constraints["estimated_weeks"],
            "excluded_courses": excluded_courses,
            "uncovered_gaps": _compute_uncovered_gaps(red_scheduled),
            "constraints": red_constraints,
            "reason": (
                "Zero budget constraint (Rule R7): only free courses included."
                if zero_budget
                else f"Full plan ({full_constraints['total_hours']:g}h / {full_constraints['estimated_weeks']} wks, "
                f"{full_constraints['total_cost']:g} {ds.policy.currency_unit}) exceeds "
                + (
                    "both time and budget limits"
                    if not full_constraints["within_budget"] and not full_constraints["within_time"]
                    else ("budget limit" if not full_constraints["within_budget"] else "26-week duration limit")
                )
                + ". Prioritized by largest skill gap first (Rule R8)."
            ),
        }

    active_roadmap = reduced_roadmap if reduced_roadmap is not None else full_roadmap
    assumptions = [
        f"Policy document: {ds.policy.document_id} (Annual cap: {ds.policy.annual_budget_cap:g} {ds.policy.currency_unit}, "
        f"Weekly study: {ds.policy.min_weekly_hours:g}-{ds.policy.max_weekly_hours:g} hrs, Max duration: {ds.policy.max_duration_weeks} weeks).",
        "Skill scale: 0 = No recorded skill, 1 = Beginner, 2 = Intermediate, 3 = Advanced.",
        "Completed courses are excluded; prerequisites are validated before scheduling (Rules R5 & R6).",
        ds.policy.no_guarantee_statement,
    ]
    if full_constraints.get("hours_notice"):
        assumptions.append(full_constraints["hours_notice"])
    if full_constraints.get("budget_notice"):
        assumptions.append(full_constraints["budget_notice"])

    return {
        "success": True,
        "employee_id": eid,
        "target_role": gap_result["target_role"],
        "role_description": gap_result["role_description"],
        "current_skills": current_skills,
        "completed_courses": completed,
        "skill_comparisons": gap_result["comparisons"],
        "skill_gaps": gaps,
        "no_gap": False,
        "recommended_mode": "reduced" if reduced_roadmap is not None else "full",
        "full_roadmap": full_roadmap,
        "reduced_roadmap": reduced_roadmap,
        "active_roadmap": active_roadmap,
        "prerequisite_validation": full_prereq["validation_records"],
        "added_prerequisites": full_prereq["added_prerequisites"],
        "unavailable_skills": full_match["unavailable_skills"],
        "assumptions": assumptions,
    }


def _init_plans_table(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS saved_learning_plans (
                plan_id TEXT PRIMARY KEY,
                plan_hash TEXT UNIQUE NOT NULL,
                employee_id TEXT NOT NULL,
                target_role TEXT NOT NULL,
                mode TEXT NOT NULL,
                weekly_hours REAL NOT NULL,
                budget REAL NOT NULL,
                total_hours REAL NOT NULL,
                total_cost REAL NOT NULL,
                estimated_weeks INTEGER NOT NULL,
                courses_json TEXT NOT NULL,
                assumptions_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_learning_plan(
    roadmap_payload: Dict[str, Any],
    plan_type: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Save an agreed learning plan idempotently (Policy Section 8: same plan saved twice stored once)."""
    target_db = Path(db_path or settings.sqlite_db_path)
    _init_plans_table(target_db)

    mode = plan_type or roadmap_payload.get("recommended_mode", "full")
    chosen_plan = (
        roadmap_payload.get("reduced_roadmap")
        if mode == "reduced" and roadmap_payload.get("reduced_roadmap")
        else roadmap_payload.get("full_roadmap")
    ) or roadmap_payload.get("active_roadmap") or {}

    constraints = chosen_plan.get("constraints", {})
    course_ids = [c["course_id"] for c in chosen_plan.get("courses", [])]
    canonical = {
        "employee_id": roadmap_payload["employee_id"],
        "target_role": roadmap_payload["target_role"],
        "mode": chosen_plan.get("type", mode),
        "weekly_hours": constraints.get("effective_weekly_hours", 0),
        "budget": constraints.get("requested_budget", 0),
        "course_ids": course_ids,
    }
    plan_hash = hashlib.sha256(json.dumps(canonical, sort_keys=True).encode("utf-8")).hexdigest()

    with sqlite3.connect(target_db) as conn:
        existing = conn.execute(
            "SELECT plan_id, created_at FROM saved_learning_plans WHERE plan_hash = ?",
            (plan_hash,),
        ).fetchone()
        if existing:
            return {
                "saved": True,
                "duplicate_prevented": True,
                "plan_id": existing[0],
                "created_at": existing[1],
                "message": "This exact learning plan was already saved (idempotent save).",
            }

        plan_id = f"LP-{uuid.uuid4().hex[:8].upper()}"
        created_at = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO saved_learning_plans (
                plan_id, plan_hash, employee_id, target_role, mode,
                weekly_hours, budget, total_hours, total_cost, estimated_weeks,
                courses_json, assumptions_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan_id,
                plan_hash,
                roadmap_payload["employee_id"],
                roadmap_payload["target_role"],
                chosen_plan.get("type", mode),
                float(constraints.get("effective_weekly_hours", 0)),
                float(constraints.get("requested_budget", 0)),
                float(chosen_plan.get("total_hours", 0)),
                float(chosen_plan.get("total_cost", 0)),
                int(chosen_plan.get("estimated_weeks", 0)),
                json.dumps(chosen_plan.get("courses", [])),
                json.dumps(roadmap_payload.get("assumptions", [])),
                created_at,
            ),
        )
        conn.commit()

    return {
        "saved": True,
        "duplicate_prevented": False,
        "plan_id": plan_id,
        "created_at": created_at,
        "message": f"Learning plan {plan_id} saved successfully.",
    }


def list_saved_learning_plans(
    employee_id: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    target_db = Path(db_path or settings.sqlite_db_path)
    _init_plans_table(target_db)
    with sqlite3.connect(target_db) as conn:
        conn.row_factory = sqlite3.Row
        if employee_id:
            rows = conn.execute(
                "SELECT * FROM saved_learning_plans WHERE employee_id = ? ORDER BY created_at DESC",
                (employee_id.strip().upper(),),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM saved_learning_plans ORDER BY created_at DESC"
            ).fetchall()
    return [
        {
            "plan_id": r["plan_id"],
            "employee_id": r["employee_id"],
            "target_role": r["target_role"],
            "mode": r["mode"],
            "weekly_hours": r["weekly_hours"],
            "budget": r["budget"],
            "total_hours": r["total_hours"],
            "total_cost": r["total_cost"],
            "estimated_weeks": r["estimated_weeks"],
            "courses": json.loads(r["courses_json"]),
            "assumptions": json.loads(r["assumptions_json"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def rebuild_plan_with_custom_courses(
    state: Any,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Recalculate active roadmap, prerequisites, hours, and budget including user-added catalog courses."""
    ds = store or get_data_store()
    all_catalog = {c["course_id"]: c for c in ds.get_enriched_catalog(include_curated=True)}
    completed_set = {c.strip().upper() for c in (state.completed_courses or [])}
    current_skills = dict(state.current_skills or {})
    emp_skill_map = {k.strip().lower(): int(v) for k, v in current_skills.items()}

    # Base recommended courses from last workflow run (excluding any previously custom-injected ones)
    base_courses = [
        dict(c)
        for c in (state.final_roadmap.get("courses", []) if state.final_roadmap else [])
        if not c.get("is_custom_added")
    ]
    selected_map: Dict[str, Dict[str, Any]] = {c["course_id"]: c for c in base_courses}
    added_prereqs: List[str] = []

    def _add_with_prereqs(cid: str, is_custom: bool) -> None:
        if cid in completed_set or cid in selected_map:
            return
        cat_item = all_catalog.get(cid)
        if not cat_item:
            return
        pid = cat_item.get("prerequisite_id")
        if pid and pid not in completed_set and pid not in selected_map and pid in all_catalog:
            prereq_item = all_catalog[pid]
            if emp_skill_map.get(prereq_item["skill"].lower(), 0) < int(prereq_item["level"]):
                _add_with_prereqs(pid, is_custom=True)
                added_prereqs.append(pid)
        selected_map[cid] = {
            "course_id": cat_item["course_id"],
            "title": cat_item["title"],
            "skill": cat_item["skill"],
            "category": cat_item["category"],
            "level": int(cat_item["level"]),
            "hours": float(cat_item["hours"]),
            "cost": float(cat_item["cost"]),
            "prerequisite_id": cat_item.get("prerequisite_id"),
            "source_status": cat_item.get("source_status", "Official Corporate Catalogue"),
            "is_official": cat_item.get("is_official", True),
            "is_custom_added": is_custom,
            "priority_rank": 99,
            "matrix_order": 99,
            "recommendation_reason": (
                f"Added by employee to learning plan ({cat_item['source_status']})."
                if is_custom
                else "Recommended from gap analysis."
            ),
        }

    for custom_cid in (state.custom_added_courses or []):
        _add_with_prereqs(custom_cid.strip().upper(), is_custom=True)

    # Topological sort across combined selected_map
    remaining = dict(selected_map)
    ordered: List[Dict[str, Any]] = []
    placed = set(completed_set)
    while remaining:
        ready = []
        for cid, c in remaining.items():
            pid = c.get("prerequisite_id")
            if not pid or pid in placed or pid not in remaining:
                ready.append(c)
        if not ready:
            # Break cycle safely
            ready = [list(remaining.values())[0]]
        ready.sort(
            key=lambda x: (
                1 if x.get("is_custom_added") else 0,
                int(x.get("priority_rank", 99)),
                int(x.get("level", 1)),
                x["course_id"],
            )
        )
        chosen = ready[0]
        ordered.append(chosen)
        placed.add(chosen["course_id"])
        remaining.pop(chosen["course_id"])

    weekly_hours = float(state.available_weekly_hours or 6.0)
    budget = float(state.available_budget if state.available_budget is not None else ds.policy.annual_budget_cap)
    constraints = validate_constraints(ordered, weekly_hours=weekly_hours, budget=budget, store=ds)
    scheduled = _assign_phases_and_schedule(ordered, constraints["effective_weekly_hours"])

    # Update prerequisite validation table for all courses in active plan
    seen: set[str] = set()
    prereq_records: List[Dict[str, Any]] = []
    for c in scheduled:
        cid = c["course_id"]
        pid = c.get("prerequisite_id")
        p_info = all_catalog.get(pid or "", {})
        if not pid:
            status = "Satisfied"
            reason = "No prerequisite required."
        elif pid in completed_set:
            status = "Satisfied (Completed)"
            reason = f"Prerequisite {pid} ({p_info.get('title', pid)}) already completed."
        elif pid in seen:
            status = "Sequenced (Prerequisite Included First)"
            reason = f"Prerequisite {pid} ({p_info.get('title', pid)}) is scheduled earlier in the plan."
        elif emp_skill_map.get(p_info.get("skill", "").lower(), 0) >= int(p_info.get("level", 99)):
            status = "Satisfied (Skill Proficiency)"
            reason = f"Met by existing {p_info.get('skill')} proficiency."
        else:
            status = "Prerequisite Missing"
            reason = f"Prerequisite {pid} is not yet completed."
        prereq_records.append(
            {
                "course_id": cid,
                "course_title": c["title"],
                "skill": c["skill"],
                "level": c["level"],
                "required_prerequisite": pid,
                "required_prerequisite_title": p_info.get("title"),
                "status": status,
                "missing_prerequisite": pid if status == "Prerequisite Missing" else None,
                "reason": reason,
                "available": True,
            }
        )
        seen.add(cid)

    plan_type = state.final_roadmap.get("type", "full") if state.final_roadmap else "full"
    updated_plan = {
        **(state.final_roadmap or {}),
        "type": plan_type,
        "courses": scheduled,
        "total_courses": len(scheduled),
        "total_hours": constraints["total_hours"],
        "total_cost": constraints["total_cost"],
        "estimated_weeks": constraints["estimated_weeks"],
        "constraints": constraints,
    }
    state.final_roadmap = updated_plan
    state.recommended_courses = scheduled
    state.prerequisite_validation = prereq_records
    state.estimated_total_hours = float(constraints["total_hours"])
    state.estimated_total_cost = float(constraints["total_cost"])
    state.estimated_weeks = int(constraints["estimated_weeks"])
    state.effective_weekly_hours = constraints["effective_weekly_hours"]
    state.effective_budget_cap = constraints["effective_budget"]
    return {"plan": updated_plan, "added_prerequisites": added_prereqs}
