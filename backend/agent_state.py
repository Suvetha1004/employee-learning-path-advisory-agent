"""Step 5 – Agent State Management & Step 6 – Missing Information / Conflict Detection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from backend.data_loader import DataStore, get_data_store


@dataclass
class AgentState:
    session_id: str
    employee_id: Optional[str] = None
    employee_name: Optional[str] = None
    employee_info: Dict[str, Any] = field(default_factory=dict)
    current_skills: Dict[str, int] = field(default_factory=dict)
    claimed_skills: Dict[str, int] = field(default_factory=dict)
    confirmed_skill_overrides: Dict[str, int] = field(default_factory=dict)
    completed_courses: List[str] = field(default_factory=list)
    target_role: Optional[str] = None
    identified_skill_gaps: List[Dict[str, Any]] = field(default_factory=list)
    skill_comparisons: List[Dict[str, Any]] = field(default_factory=list)
    recommended_courses: List[Dict[str, Any]] = field(default_factory=list)
    prerequisite_validation: List[Dict[str, Any]] = field(default_factory=list)
    available_weekly_hours: Optional[float] = None
    effective_weekly_hours: Optional[float] = None
    available_budget: Optional[float] = None
    effective_budget_cap: Optional[float] = None
    estimated_total_hours: float = 0.0
    estimated_total_cost: float = 0.0
    estimated_weeks: int = 0
    current_workflow_stage: str = "initialized"
    session_status: str = "Ready"
    route_taken: str = "pending"
    workflow_trace: List[Dict[str, Any]] = field(default_factory=list)
    missing_info_questions: List[Dict[str, str]] = field(default_factory=list)
    conflicts_detected: List[Dict[str, Any]] = field(default_factory=list)
    retrieval_quality: Dict[str, Any] = field(default_factory=dict)
    full_roadmap: Optional[Dict[str, Any]] = None
    reduced_roadmap: Optional[Dict[str, Any]] = None
    final_roadmap: Optional[Dict[str, Any]] = None
    unavailable_skills: List[Dict[str, Any]] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    saved_plan_id: Optional[str] = None
    custom_added_courses: List[str] = field(default_factory=list)
    conversation_context: Dict[str, Any] = field(default_factory=dict)
    messages: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "employee_id": self.employee_id,
            "employee_name": self.employee_name,
            "employee_info": self.employee_info,
            "current_skills": self.current_skills,
            "claimed_skills": self.claimed_skills,
            "confirmed_skill_overrides": self.confirmed_skill_overrides,
            "completed_courses": self.completed_courses,
            "target_role": self.target_role,
            "identified_skill_gaps": self.identified_skill_gaps,
            "skill_comparisons": self.skill_comparisons,
            "recommended_courses": self.recommended_courses,
            "prerequisite_validation": self.prerequisite_validation,
            "available_weekly_hours": self.available_weekly_hours,
            "effective_weekly_hours": self.effective_weekly_hours,
            "available_budget": self.available_budget,
            "effective_budget_cap": self.effective_budget_cap,
            "estimated_total_hours": self.estimated_total_hours,
            "estimated_total_cost": self.estimated_total_cost,
            "estimated_weeks": self.estimated_weeks,
            "current_workflow_stage": self.current_workflow_stage,
            "session_status": self.session_status,
            "route_taken": self.route_taken,
            "workflow_trace": self.workflow_trace,
            "missing_info_questions": self.missing_info_questions,
            "conflicts_detected": self.conflicts_detected,
            "retrieval_quality": self.retrieval_quality,
            "full_roadmap": self.full_roadmap,
            "reduced_roadmap": self.reduced_roadmap,
            "final_roadmap": self.final_roadmap,
            "unavailable_skills": self.unavailable_skills,
            "assumptions": self.assumptions,
            "warnings": self.warnings,
            "saved_plan_id": self.saved_plan_id,
            "custom_added_courses": self.custom_added_courses,
            "conversation_context": self.conversation_context,
            "messages": self.messages,
        }


def detect_missing_and_conflicting_info(
    state: AgentState,
    confirm_conflicts: bool = False,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Step 6: Ask only for genuinely missing inputs or conflicting records; never re-ask known data."""
    ds = store or get_data_store()
    questions: List[Dict[str, str]] = []
    conflicts: List[Dict[str, Any]] = []

    # 1. Employee ID
    if not state.employee_id or not state.employee_id.strip():
        questions.append(
            {
                "field": "employee_id",
                "question": "What is your employee ID (e.g., E2001–E2006)?",
            }
        )
    else:
        eid = state.employee_id.strip().upper()
        known_employees = set(ds.list_employees())
        if eid not in known_employees:
            questions.append(
                {
                    "field": "employee_id",
                    "question": (
                        f"Employee ID '{eid}' was not found in our records. "
                        "Please check your employee ID or confirm your current skills."
                    ),
                }
            )
        else:
            recorded_skills = ds.get_employee_skills(eid)
            state.current_skills = dict(recorded_skills)
            state.completed_courses = ds.get_completed_courses(eid)
            state.employee_info = {
                "employee_id": eid,
                "name": state.employee_name or f"Employee {eid}",
                "recorded_skills_count": len(recorded_skills),
                "completed_courses_count": len(state.completed_courses),
            }

            # Check for conflicts between user-claimed skills and dataset records (Test T12)
            recorded_lower = {k.lower(): (k, v) for k, v in recorded_skills.items()}
            for claimed_skill, claimed_lvl in state.claimed_skills.items():
                sk_low = claimed_skill.strip().lower()
                if sk_low in recorded_lower:
                    canon_name, rec_lvl = recorded_lower[sk_low]
                    if int(claimed_lvl) != int(rec_lvl) and canon_name not in state.confirmed_skill_overrides:
                        conflicts.append(
                            {
                                "field": "skill_proficiency",
                                "skill": canon_name,
                                "user_stated_level": int(claimed_lvl),
                                "recorded_level": int(rec_lvl),
                                "message": (
                                    f"You stated {canon_name} level is {claimed_lvl}, "
                                    f"but your employee record says {rec_lvl}. Please confirm which level to use."
                                ),
                            }
                        )
                elif not confirm_conflicts:
                    # User provided an extra skill not in dataset — apply safely if confirmed or merge cleanly
                    state.current_skills[claimed_skill] = int(claimed_lvl)

            if confirm_conflicts:
                for c in conflicts:
                    state.confirmed_skill_overrides[c["skill"]] = c["user_stated_level"]
                conflicts = []

            if state.confirmed_skill_overrides:
                state.current_skills.update(state.confirmed_skill_overrides)

    # 2. Target role (Test T11)
    if not state.target_role or not state.target_role.strip():
        available_roles = ds.list_roles()
        questions.append(
            {
                "field": "target_role",
                "question": (
                    f"Which career role are you targeting? Available roles: {', '.join(available_roles)}."
                ),
            }
        )
    else:
        available_roles = {r.lower(): r for r in ds.list_roles()}
        tr_low = state.target_role.strip().lower()
        if tr_low not in available_roles:
            questions.append(
                {
                    "field": "target_role",
                    "question": (
                        f"Target role '{state.target_role}' is not in the competency matrix. "
                        f"Please choose one of: {', '.join(ds.list_roles())}."
                    ),
                }
            )
        else:
            state.target_role = available_roles[tr_low]

    # 3. Weekly study hours (Policy R2: minimum 2 hours)
    if state.available_weekly_hours is None:
        questions.append(
            {
                "field": "available_weekly_hours",
                "question": (
                    f"How many hours can you spend learning per week "
                    f"(policy range: {ds.policy.min_weekly_hours:g} to {ds.policy.max_weekly_hours:g} hours/week)?"
                ),
            }
        )
    elif float(state.available_weekly_hours) < ds.policy.min_weekly_hours:
        questions.append(
            {
                "field": "available_weekly_hours",
                "question": (
                    f"Policy Rule R2 requires at least {ds.policy.min_weekly_hours:g} weekly study hours "
                    f"(you entered {state.available_weekly_hours:g}). Please enter at least {ds.policy.min_weekly_hours:g} hours/week."
                ),
            }
        )

    # 4. Budget
    if state.available_budget is None:
        questions.append(
            {
                "field": "available_budget",
                "question": (
                    f"What is your available learning budget in {ds.policy.currency_unit} "
                    f"(annual cap: {ds.policy.annual_budget_cap:g} {ds.policy.currency_unit}; enter 0 for free courses only)?"
                ),
            }
        )
    elif float(state.available_budget) < 0:
        questions.append(
            {
                "field": "available_budget",
                "question": "Learning budget cannot be negative. Please enter 0 or a positive amount.",
            }
        )

    # 5. Skills only asked if employee was unknown AND no skills supplied
    if (
        state.employee_id
        and state.employee_id.strip().upper() not in set(ds.list_employees())
        and not state.current_skills
        and not state.claimed_skills
    ):
        questions.append(
            {
                "field": "current_skills",
                "question": "Which skills and proficiency levels (0–3) do you currently possess?",
            }
        )

    state.missing_info_questions = questions
    state.conflicts_detected = conflicts
    return {
        "needs_user_input": len(questions) > 0 or len(conflicts) > 0,
        "missing_info_questions": questions,
        "conflicts_detected": conflicts,
    }
