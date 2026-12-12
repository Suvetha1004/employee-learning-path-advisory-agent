"""Step 7 – Conditional Routing: Dynamic advisory workflow orchestrator."""

from __future__ import annotations

from typing import Any, Dict, Optional

from backend.agent_state import AgentState, detect_missing_and_conflicting_info
from backend.data_loader import DataStore, get_data_store
from backend.plan_generator import generate_learning_roadmap, rebuild_plan_with_custom_courses
from backend.retrieval_grader import RetrievalGrader
from backend.retriever import AdvisoryRetriever
from backend.validators import validate_roadmap_against_policy


class AdvisoryWorkflowEngine:
    """Executes the 7-stage dynamic conditional workflow across all 10 agent steps."""

    def __init__(self, store: Optional[DataStore] = None) -> None:
        self.store = store or get_data_store()
        self.retriever = AdvisoryRetriever(self.store)
        self.grader = RetrievalGrader(self.retriever)

    def run(
        self,
        state: AgentState,
        confirm_conflicts: bool = False,
    ) -> AgentState:
        trace: list[Dict[str, Any]] = []

        def _log(node: str, outcome: str, detail: str) -> None:
            trace.append({"step": len(trace) + 1, "node": node, "outcome": outcome, "detail": detail})

        # Stage 1 & 2: Employee Information + Missing / Conflicting Info Gate (Step 6)
        state.session_status = "Processing"
        state.current_workflow_stage = "collect_and_validate_inputs"
        gate = detect_missing_and_conflicting_info(state, confirm_conflicts=confirm_conflicts, store=self.store)
        if gate["needs_user_input"]:
            state.current_workflow_stage = "awaiting_user_input"
            state.session_status = "Ready"
            state.route_taken = (
                "resolve_conflict" if gate["conflicts_detected"] else "ask_missing_information"
            )
            _log(
                "Missing/Conflict Gate",
                state.route_taken,
                f"Questions: {len(gate['missing_info_questions'])}, Conflicts: {len(gate['conflicts_detected'])}",
            )
            state.workflow_trace = trace
            return state

        _log("Employee Information", "validated", f"Employee {state.employee_id}, Role {state.target_role}")

        # Stage 3: Skill & Competency Retrieval (Step 1)
        state.current_workflow_stage = "skill_retrieval"
        emp_ret = self.retriever.retrieve_employee(state.employee_id or "")
        comp_ret = self.retriever.retrieve_competencies(state.target_role or "")
        _log(
            "Retriever",
            "retrieved" if (emp_ret.found and comp_ret.found) else "partial",
            f"Employee found={emp_ret.found}, Role competencies found={comp_ret.found}",
        )

        # Stage 4: Generate full plan components + Grade Retrieval (Step 8)
        state.current_workflow_stage = "planning_and_grading"
        roadmap = generate_learning_roadmap(
            employee_id=state.employee_id or "",
            target_role=state.target_role or "",
            weekly_hours=float(state.available_weekly_hours or 0),
            budget=float(state.available_budget or 0),
            skill_overrides=state.confirmed_skill_overrides or state.claimed_skills,
            completed_courses_override=state.completed_courses,
            store=self.store,
        )
        if not roadmap.get("success"):
            state.current_workflow_stage = "error"
            state.session_status = "Failed"
            state.route_taken = "invalid_request"
            state.warnings.append(roadmap.get("error", "Unable to build roadmap."))
            _log("Planning Engine", "failed", roadmap.get("error", "Unknown error"))
            state.workflow_trace = trace
            return state

        grade_report = self.grader.grade_advisory_context(
            employee_id=state.employee_id or "",
            target_role=state.target_role or "",
            skill_gaps=roadmap["skill_gaps"],
        )
        state.retrieval_quality = grade_report
        _log("Retrieval Grader", "passed" if grade_report["passed"] else "flagged", "Checked role, employee, policy, and skill courses.")

        # Populate AgentState
        state.identified_skill_gaps = roadmap["skill_gaps"]
        state.skill_comparisons = roadmap["skill_comparisons"]
        state.unavailable_skills = roadmap["unavailable_skills"]
        state.prerequisite_validation = roadmap["prerequisite_validation"]
        state.full_roadmap = roadmap["full_roadmap"]
        state.reduced_roadmap = roadmap["reduced_roadmap"]
        state.final_roadmap = roadmap["active_roadmap"]
        state.assumptions = roadmap["assumptions"]

        active = roadmap["active_roadmap"]
        constraints = active.get("constraints", {})
        state.recommended_courses = active.get("courses", [])
        state.effective_weekly_hours = constraints.get("effective_weekly_hours", state.available_weekly_hours)
        state.effective_budget_cap = constraints.get("effective_budget")
        state.estimated_total_hours = float(active.get("total_hours", 0))
        state.estimated_total_cost = float(active.get("total_cost", 0))
        state.estimated_weeks = int(active.get("estimated_weeks", 0))

        state.warnings = []
        if constraints.get("hours_notice"):
            state.warnings.append(constraints["hours_notice"])
        if constraints.get("budget_notice"):
            state.warnings.append(constraints["budget_notice"])
        for u in roadmap["unavailable_skills"]:
            state.warnings.append(u["message"])

        _log("Skill Gap Analysis", "completed", f"Found {len(state.identified_skill_gaps)} skill gap(s).")

        # Stage 5 & 6: Conditional Routing branches
        if roadmap.get("no_gap"):
            state.route_taken = "no_skill_gap"
            state.current_workflow_stage = "completed"
            _log("Conditional Router", "no_skill_gap", "All role competencies already met; no course needed.")
        elif roadmap["recommended_mode"] == "reduced":
            if roadmap["added_prerequisites"]:
                _log(
                    "Prerequisite Router",
                    "prerequisites_inserted",
                    f"Inserted prerequisite course(s): {', '.join(roadmap['added_prerequisites'])}",
                )
            state.route_taken = "reduced_roadmap"
            state.current_workflow_stage = "completed"
            _log(
                "Conditional Router",
                "reduced_roadmap",
                roadmap["reduced_roadmap"].get("reason", "Constraints exceeded; generated prioritized reduced plan."),
            )
        else:
            if roadmap["added_prerequisites"]:
                _log(
                    "Prerequisite Router",
                    "prerequisites_inserted",
                    f"Inserted prerequisite course(s): {', '.join(roadmap['added_prerequisites'])}",
                )
            state.route_taken = "full_roadmap"
            state.current_workflow_stage = "completed"
            _log(
                "Conditional Router",
                "full_roadmap",
                f"All constraints satisfied ({state.estimated_total_hours:g}h, {state.estimated_total_cost:g} CU, {state.estimated_weeks} wks).",
            )

        # Stage 7: Guardrail Audit (Step 10)
        audit = validate_roadmap_against_policy(roadmap, store=self.store)
        if not audit["valid"]:
            state.warnings.extend(audit["violations"])
            _log("Policy Guardrail", "warnings", "; ".join(audit["violations"]))
        else:
            _log("Policy Guardrail", "passed", "Verified catalogue-only, prerequisite order, and policy caps.")

        # Re-apply any employee-added custom catalog courses to active plan calculations
        if state.custom_added_courses:
            rebuild_plan_with_custom_courses(state, store=self.store)
            _log(
                "Custom Plan Courses",
                "applied",
                f"Included {len(state.custom_added_courses)} user-added course(s): {', '.join(state.custom_added_courses)}",
            )

        state.session_status = "Completed"
        state.workflow_trace = trace
        return state
