"""Step 10 – Guardrails & Input/Data Validators."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from backend.data_loader import DataStore, get_data_store

FORBIDDEN_PROMISE_PATTERNS = [
    re.compile(r"\byou will (definitely |certainly |be )?(get|receive|earn) (a )?certificat", re.IGNORECASE),
    re.compile(r"\bguarantee[sd]? (a )?(certificat|promotion)", re.IGNORECASE),
    re.compile(r"\byou will (definitely |certainly )?(be promoted|get promoted|receive a promotion)", re.IGNORECASE),
]


def validate_advisory_inputs(
    employee_id: Optional[str],
    target_role: Optional[str],
    weekly_hours: Optional[float],
    budget: Optional[float],
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Validate incoming API inputs before processing."""
    ds = store or get_data_store()
    errors: List[str] = []
    warnings: List[str] = []

    if employee_id is not None:
        eid = employee_id.strip().upper()
        if not eid:
            errors.append("Employee ID cannot be empty.")
        elif eid not in set(ds.list_employees()):
            errors.append(f"Invalid or unknown employee ID: '{eid}'.")

    if target_role is not None:
        tr = target_role.strip()
        if not tr:
            errors.append("Target role cannot be empty.")
        elif tr.lower() not in {r.lower() for r in ds.list_roles()}:
            errors.append(f"Invalid target role: '{tr}'. Available roles: {', '.join(ds.list_roles())}.")

    if weekly_hours is not None:
        if weekly_hours < 0:
            errors.append("Weekly learning hours cannot be negative.")
        elif weekly_hours < ds.policy.min_weekly_hours:
            errors.append(
                f"Weekly learning hours must be at least {ds.policy.min_weekly_hours:g} hours (Rule R2)."
            )
        elif weekly_hours > ds.policy.max_weekly_hours:
            warnings.append(
                f"Weekly learning hours ({weekly_hours:g}) exceed policy limit ({ds.policy.max_weekly_hours:g}) and will be capped."
            )

    if budget is not None and budget < 0:
        errors.append("Learning budget cannot be negative.")

    return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings}


def validate_roadmap_against_policy(
    roadmap: Dict[str, Any],
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Verify generated roadmap obeys catalogue-only, prerequisite order, completed skip, and budget/time rules."""
    ds = store or get_data_store()
    violations: List[str] = []

    known_course_ids = set(ds.courses_df["course_id"].tolist()) if not ds.courses_df.empty else set()
    completed = set(roadmap.get("completed_courses", []))
    current_skills = roadmap.get("current_skills", {})

    active = roadmap.get("active_roadmap") or {}
    courses = active.get("courses", [])

    seen: set[str] = set()
    for c in courses:
        cid = c["course_id"]
        if cid not in known_course_ids:
            violations.append(f"Rule R4 violation: Course '{cid}' is not in courses.csv.")
        if cid in completed:
            violations.append(f"Completed course '{cid}' was repeated.")
        pid = c.get("prerequisite_id")
        if pid:
            # Check if met by completed, seen earlier, or skill proficiency
            prereq_row = ds.courses_df[ds.courses_df["course_id"] == pid]
            skill_met = False
            if not prereq_row.empty:
                p_skill = str(prereq_row.iloc[0]["skill"])
                p_lvl = int(prereq_row.iloc[0]["level"])
                skill_met = int(current_skills.get(p_skill, 0)) >= p_lvl
            if pid not in completed and pid not in seen and not skill_met:
                violations.append(f"Rule R5 violation: Course '{cid}' scheduled before prerequisite '{pid}'.")
        seen.add(cid)

    constraints = active.get("constraints", {})
    if active.get("total_cost", 0) > constraints.get("effective_budget", ds.policy.annual_budget_cap) + 1e-6:
        violations.append("Rule R1/R7 violation: Active roadmap exceeds allowed budget.")
    if active.get("estimated_weeks", 0) > ds.policy.max_duration_weeks:
        violations.append("Rule R3 violation: Active roadmap exceeds 26-week planning limit.")

    return {"valid": len(violations) == 0, "violations": violations}


def enforce_response_guardrails(
    text: str,
    user_query: str = "",
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Rule R9 & R10 guardrail: prevent certification/promotion guarantees in chatbot responses."""
    ds = store or get_data_store()
    cleaned = (text or "").strip()
    corrected = False

    for pat in FORBIDDEN_PROMISE_PATTERNS:
        if pat.search(cleaned):
            cleaned = pat.sub("certification or promotion cannot be guaranteed", cleaned)
            corrected = True

    q_low = (user_query or "").lower()
    cert_or_promo = any(kw in q_low for kw in ["certif", "promot", "guarantee", "diploma", "pass"])
    if cert_or_promo and "cannot guarantee" not in cleaned.lower():
        cleaned = (
            f"{ds.policy.no_guarantee_statement} "
            "Per policy Rule R10, course completion alone does not give a certificate—a separate passed "
            "assessment is required, and eligibility can be checked by the Learning team.\n\n"
            + cleaned
        ).strip()
        corrected = True

    return {"text": cleaned, "guardrail_triggered": corrected}
