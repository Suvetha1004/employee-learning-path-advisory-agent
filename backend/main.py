"""FastAPI application exposing all Employee Learning Path Advisory APIs."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.chatbot import EmployeeLearningChatbot
from backend.config import settings
from backend.data_loader import get_data_store
from backend.lookup_tools import (
    catalog_lookup_tool,
    competency_lookup_tool,
    course_detail_lookup_tool,
    course_lookup_tool,
    employee_lookup_tool,
    learning_policy_lookup_tool,
)
from backend.memory import SessionMemoryManager
from backend.plan_generator import (
    generate_learning_roadmap,
    list_saved_learning_plans,
    rebuild_plan_with_custom_courses,
    save_learning_plan,
)
from backend.planning_tools import (
    identify_skill_gaps,
    match_courses_for_gaps,
    validate_and_order_prerequisites,
    validate_constraints,
)
from backend.retrieval_grader import RetrievalGrader
from backend.retriever import AdvisoryRetriever
from backend.validators import validate_advisory_inputs
from backend.workflow import AdvisoryWorkflowEngine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("employee_learning_path")

app = FastAPI(
    title=settings.app_name,
    description="Corporate AI-Powered Employee Learning Path Advisory Platform API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=".*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={
            "detail": f"Internal server error on {request.url.path}: {type(exc).__name__}: {exc}",
            "error_type": type(exc).__name__,
        },
    )


memory_manager = SessionMemoryManager()


# ----------------------------- Request Models -----------------------------


class AdvisoryAnalyzeRequest(BaseModel):
    session_id: Optional[str] = None
    employee_id: Optional[str] = None
    employee_name: Optional[str] = None
    target_role: Optional[str] = None
    weekly_hours: Optional[float] = None
    budget: Optional[float] = None
    claimed_skills: Optional[Dict[str, int]] = None
    confirm_conflicts: bool = False


class SkillGapRequest(BaseModel):
    employee_id: str
    target_role: str
    skill_overrides: Optional[Dict[str, int]] = None


class CourseRecommendRequest(BaseModel):
    employee_id: str
    target_role: str
    budget: Optional[float] = None
    skill_overrides: Optional[Dict[str, int]] = None


class PrereqValidateRequest(BaseModel):
    employee_id: str
    course_ids: List[str]
    budget: Optional[float] = None


class ConstraintValidateRequest(BaseModel):
    course_ids: List[str]
    weekly_hours: float
    budget: float


class RoadmapRequest(BaseModel):
    employee_id: str
    target_role: str
    weekly_hours: float
    budget: float
    skill_overrides: Optional[Dict[str, int]] = None


class SavePlanRequest(BaseModel):
    session_id: Optional[str] = None
    employee_id: str
    target_role: str
    weekly_hours: float
    budget: float
    plan_type: Optional[str] = Field(default=None, description="'full' or 'reduced'")
    skill_overrides: Optional[Dict[str, int]] = None


class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str


class PlanCourseModifyRequest(BaseModel):
    session_id: str
    course_id: str


class SkillUpdateRequest(BaseModel):
    session_id: Optional[str] = None
    skill: Optional[str] = None
    proficiency: Optional[int] = None
    confirm_override: bool = False
    clear_override: bool = False


# ----------------------------- Health & Datasets -----------------------------


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    ds = get_data_store()
    return {
        "status": "ok" if ds.validation_report.valid else "degraded",
        "app_name": settings.app_name,
        "datasets_valid": ds.validation_report.valid,
        "llm_configured": settings.llm_provider not in {"", "none"} and bool(settings.llm_api_key),
        "llm_provider": settings.llm_provider,
    }


@app.get("/api/datasets/status")
def datasets_status() -> Dict[str, Any]:
    ds = get_data_store()
    rep = ds.validation_report
    scenarios = ds.test_scenarios_df.fillna("").to_dict(orient="records") if not ds.test_scenarios_df.empty else []
    return {
        "valid": rep.valid,
        "files_status": rep.files_status,
        "warnings": rep.warnings,
        "errors": rep.errors,
        "employees": ds.list_employees(),
        "roles": ds.list_roles(),
        "courses_count": len(ds.courses_df),
        "policy": learning_policy_lookup_tool(store=ds)["policy"],
        "test_scenarios": scenarios,
    }


# ----------------------------- Lookup Endpoints -----------------------------


@app.get("/api/employees")
def list_employees() -> Dict[str, Any]:
    ds = get_data_store()
    employees = []
    for eid in ds.list_employees():
        employees.append(employee_lookup_tool(eid, store=ds))
    return {"employees": employees, "count": len(employees)}


@app.get("/api/employees/{employee_id}")
def get_employee(employee_id: str) -> Dict[str, Any]:
    ds = get_data_store()
    res = employee_lookup_tool(employee_id, store=ds)
    if not res["found"]:
        raise HTTPException(status_code=404, detail=res["error"])
    return res


@app.post("/api/employees/{employee_id}/skills/update")
def update_employee_skill_session(employee_id: str, req: SkillUpdateRequest) -> Dict[str, Any]:
    """Validate and apply a self-reported skill update to the active session with HR conflict detection."""
    ds = get_data_store()
    emp = employee_lookup_tool(employee_id, store=ds)
    if not emp["found"]:
        raise HTTPException(status_code=404, detail=emp["error"])

    state = memory_manager.get_or_create(req.session_id)
    state.employee_id = emp["employee_id"]
    state.current_skills = dict(emp["skills"])
    state.completed_courses = list(emp["completed_courses"])

    if req.clear_override:
        state.claimed_skills = {}
        state.confirmed_skill_overrides = {}
        state.conflicts_detected = []
        if state.target_role and state.available_weekly_hours is not None and state.available_budget is not None:
            engine = AdvisoryWorkflowEngine(ds)
            state = engine.run(state, confirm_conflicts=False)
        memory_manager.save_state(state)
        return {
            "updated": True,
            "conflict": False,
            "message": "Self-reported skill overrides cleared; using original HR dataset records.",
            "recorded_skills": emp["skills"],
            "state": state.to_dict(),
        }

    skill_raw = (req.skill or "").strip()
    if not skill_raw:
        raise HTTPException(status_code=400, detail="Skill name is required.")

    # Validate against known skills from courses.csv, competency_matrix.xlsx, and employee_skills.csv
    known_skills_map: Dict[str, str] = {}
    if not ds.courses_df.empty:
        for sk in ds.courses_df["skill"].dropna().tolist():
            known_skills_map[sk.lower()] = sk
    if not ds.competency_df.empty:
        for sk in ds.competency_df["skill"].dropna().tolist():
            known_skills_map[sk.lower()] = sk
    for sk in emp["skills"].keys():
        known_skills_map[sk.lower()] = sk

    canonical_skill = known_skills_map.get(skill_raw.lower())
    if not canonical_skill:
        raise HTTPException(
            status_code=400,
            detail=f"Skill '{skill_raw}' is not recognized. Valid skills: {', '.join(sorted(known_skills_map.values()))}.",
        )

    if req.proficiency is None or req.proficiency < 0 or req.proficiency > 3:
        raise HTTPException(status_code=400, detail="Proficiency level must be an integer between 0 and 3.")

    recorded_level = emp["skills"].get(canonical_skill)
    has_conflict = recorded_level is not None and int(recorded_level) != int(req.proficiency)

    if has_conflict and not req.confirm_override:
        state.claimed_skills[canonical_skill] = int(req.proficiency)
        conflict_obj = {
            "field": "skill_proficiency",
            "skill": canonical_skill,
            "user_stated_level": int(req.proficiency),
            "recorded_level": int(recorded_level),
            "message": (
                f"You stated {canonical_skill} level is {req.proficiency}, "
                f"but HR record in employee_skills.csv says {recorded_level}. Please confirm which level to use."
            ),
        }
        state.conflicts_detected = [conflict_obj]
        state.route_taken = "resolve_conflict"
        state.session_status = "Ready"
        memory_manager.save_state(state)
        return {
            "updated": False,
            "conflict": True,
            "conflict_detail": conflict_obj,
            "recorded_skills": emp["skills"],
            "state": state.to_dict(),
        }

    # Apply confirmed override or new self-reported skill to session ONLY (never overwrite HR CSV)
    state.claimed_skills[canonical_skill] = int(req.proficiency)
    state.confirmed_skill_overrides[canonical_skill] = int(req.proficiency)
    state.conflicts_detected = []
    state.current_skills = {**emp["skills"], **state.confirmed_skill_overrides}

    if state.target_role and state.available_weekly_hours is not None and state.available_budget is not None:
        engine = AdvisoryWorkflowEngine(ds)
        state = engine.run(state, confirm_conflicts=True)
    else:
        state.session_status = "Ready"

    memory_manager.save_state(state)
    return {
        "updated": True,
        "conflict": False,
        "message": (
            f"Session updated: {canonical_skill} set to Level {req.proficiency} "
            f"(original HR record remains Level {recorded_level if recorded_level is not None else 'Not recorded'})."
        ),
        "recorded_skills": emp["skills"],
        "state": state.to_dict(),
    }


@app.get("/api/roles")
def list_roles() -> Dict[str, Any]:
    ds = get_data_store()
    roles = [competency_lookup_tool(r, store=ds) for r in ds.list_roles()]
    return {"roles": roles, "count": len(roles)}


@app.get("/api/roles/{role}")
def get_role(role: str) -> Dict[str, Any]:
    ds = get_data_store()
    res = competency_lookup_tool(role, store=ds)
    if not res["found"]:
        raise HTTPException(status_code=404, detail=res["error"])
    return res


@app.get("/api/courses")
def get_courses(
    category: Optional[str] = Query(default=None),
    skill: Optional[str] = Query(default=None),
    level: Optional[int] = Query(default=None),
    max_cost: Optional[float] = Query(default=None),
    min_hours: Optional[float] = Query(default=None),
    max_hours: Optional[float] = Query(default=None),
    source_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    include_curated: bool = Query(default=True),
) -> Dict[str, Any]:
    ds = get_data_store()
    res = catalog_lookup_tool(
        category=category,
        skill=skill,
        level=level,
        max_cost=max_cost,
        min_hours=min_hours,
        max_hours=max_hours,
        source_status=source_status,
        search=search,
        include_curated=include_curated,
        store=ds,
    )
    return {
        "found": res["found"],
        "courses": res["courses"],
        "count": res["count"],
        "total_catalog": res["total_catalog"],
        "official_count": res["official_count"],
        "curated_count": res["curated_count"],
        "categories": res["categories"],
        "skills": res["skills"],
        "error": None if res["found"] else "No courses match the selected filters.",
    }


@app.get("/api/courses/{course_id}")
def get_course_detail(course_id: str) -> Dict[str, Any]:
    ds = get_data_store()
    res = course_detail_lookup_tool(course_id, store=ds)
    if not res["found"]:
        raise HTTPException(status_code=404, detail=res["error"])
    return res


@app.get("/api/dashboard/overview")
def get_dashboard_overview() -> Dict[str, Any]:
    """Return real dataset-derived organization & activity metrics (zero fabricated numbers)."""
    ds = get_data_store()
    employees_directory = []
    skill_counts: Dict[str, List[int]] = {}
    all_saved = list_saved_learning_plans()
    saved_by_emp: Dict[str, int] = {}
    for p in all_saved:
        saved_by_emp[p["employee_id"]] = saved_by_emp.get(p["employee_id"], 0) + 1

    official_course_count = len(ds.courses_df) if not ds.courses_df.empty else 0
    for eid in ds.list_employees():
        skills = ds.get_employee_skills(eid)
        completed = ds.get_completed_courses(eid)
        for sk, lvl in skills.items():
            skill_counts.setdefault(sk, []).append(int(lvl))
        employees_directory.append(
            {
                "employee_id": eid,
                "skills": skills,
                "skills_count": len(skills),
                "avg_proficiency": round(sum(skills.values()) / len(skills), 2) if skills else 0.0,
                "completed_courses": completed,
                "completed_count": len(completed),
                "saved_plans_count": saved_by_emp.get(eid, 0),
                "progress_pct": round((len(completed) / official_course_count) * 100) if official_course_count else 0,
            }
        )

    skills_distribution = [
        {
            "skill": sk,
            "employees_count": len(levels),
            "avg_proficiency": round(sum(levels) / len(levels), 2),
        }
        for sk, levels in sorted(skill_counts.items())
    ]

    recent_sessions = memory_manager.list_sessions(limit=10)
    recent_activities = [
        {
            "type": "saved_plan",
            "id": p["plan_id"],
            "title": f"Saved {p['mode'].title()} Plan for {p['employee_id']} ({p['target_role']})",
            "detail": f"{len(p['courses'])} courses · {p['total_hours']}h · {p['total_cost']} CU",
            "timestamp": p["created_at"],
        }
        for p in all_saved[:6]
    ] + [
        {
            "type": "session",
            "id": s["session_id"],
            "title": f"Advisory Session {s['session_id']} ({s.get('employee_id') or 'Unassigned'})",
            "detail": f"Status: {s.get('session_status', 'Ready')} · Route: {s.get('route_taken', 'pending')}",
            "timestamp": s["updated_at"],
        }
        for s in recent_sessions[:6]
    ]
    recent_activities.sort(key=lambda x: x["timestamp"], reverse=True)

    return {
        "total_employees": len(employees_directory),
        "official_courses_count": official_course_count,
        "curated_courses_count": len(ds.curated_courses_df) if not ds.curated_courses_df.empty else 0,
        "roles_count": len(ds.list_roles()),
        "saved_plans_count": len(all_saved),
        "employees_directory": employees_directory,
        "skills_distribution": skills_distribution,
        "recent_activities": recent_activities[:10],
        "saved_plans": all_saved[:10],
    }


@app.get("/api/policy")
def get_policy(topic: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    ds = get_data_store()
    return learning_policy_lookup_tool(topic=topic, store=ds)


@app.get("/api/retriever/search")
def retriever_search(query: str = Query(..., min_length=1), top_k: int = Query(default=5, ge=1, le=20)) -> Dict[str, Any]:
    ds = get_data_store()
    grader = RetrievalGrader(AdvisoryRetriever(ds))
    graded = grader.retrieve_with_grading(query, top_k=top_k)
    return {
        "success": graded["success"],
        "final_query": graded["final_query"],
        "rewritten": graded["rewritten"],
        "grade": graded["grade"],
        "attempts": graded["attempts"],
        "retrieval": graded["result"].to_dict(),
    }


# ----------------------------- Advisory Workflow Endpoints -----------------------------


@app.post("/api/advisory/analyze")
def analyze_advisory(req: AdvisoryAnalyzeRequest) -> Dict[str, Any]:
    """Run the full 10-step advisory workflow (Steps 1–10) with session state & conditional routing."""
    ds = get_data_store()
    state = memory_manager.get_or_create(req.session_id)

    if req.employee_id is not None:
        clean_eid = req.employee_id.strip().upper() or None
        if clean_eid != state.employee_id:
            state.claimed_skills = {}
            state.confirmed_skill_overrides = {}
        state.employee_id = clean_eid
    if req.employee_name is not None:
        state.employee_name = req.employee_name.strip() or None
    if req.target_role is not None:
        state.target_role = req.target_role.strip() or None
    if req.weekly_hours is not None:
        state.available_weekly_hours = req.weekly_hours
    if req.budget is not None:
        state.available_budget = req.budget
    if req.claimed_skills is not None:
        if len(req.claimed_skills) == 0:
            state.claimed_skills = {}
            state.confirmed_skill_overrides = {}
            state.conflicts_detected = []
        else:
            state.claimed_skills = req.claimed_skills

    engine = AdvisoryWorkflowEngine(ds)
    updated_state = engine.run(state, confirm_conflicts=req.confirm_conflicts)
    memory_manager.save_state(updated_state)
    return updated_state.to_dict()


@app.post("/api/advisory/skill-gap")
def compute_skill_gap(req: SkillGapRequest) -> Dict[str, Any]:
    ds = get_data_store()
    emp = employee_lookup_tool(req.employee_id, store=ds)
    if not emp["found"]:
        raise HTTPException(status_code=404, detail=emp["error"])
    skills = {**emp["skills"], **(req.skill_overrides or {})}
    res = identify_skill_gaps(skills, req.target_role, store=ds)
    if not res["found"]:
        raise HTTPException(status_code=404, detail=res["error"])
    return {"employee_id": emp["employee_id"], "completed_courses": emp["completed_courses"], **res}


@app.post("/api/advisory/recommend-courses")
def recommend_courses(req: CourseRecommendRequest) -> Dict[str, Any]:
    ds = get_data_store()
    emp = employee_lookup_tool(req.employee_id, store=ds)
    if not emp["found"]:
        raise HTTPException(status_code=404, detail=emp["error"])
    skills = {**emp["skills"], **(req.skill_overrides or {})}
    gap_res = identify_skill_gaps(skills, req.target_role, store=ds)
    if not gap_res["found"]:
        raise HTTPException(status_code=404, detail=gap_res["error"])
    match_res = match_courses_for_gaps(
        gap_res["skill_gaps"],
        current_skills=skills,
        completed_courses=emp["completed_courses"],
        budget=req.budget,
        store=ds,
    )
    return {"employee_id": emp["employee_id"], "target_role": gap_res["target_role"], **match_res}


@app.post("/api/advisory/validate-prerequisites")
def validate_prereqs_endpoint(req: PrereqValidateRequest) -> Dict[str, Any]:
    ds = get_data_store()
    emp = employee_lookup_tool(req.employee_id, store=ds)
    if not emp["found"]:
        raise HTTPException(status_code=404, detail=emp["error"])
    selected: List[Dict[str, Any]] = []
    for cid in req.course_ids:
        c_res = course_lookup_tool(course_id=cid, store=ds)
        if not c_res["found"]:
            raise HTTPException(status_code=404, detail=f"Course '{cid}' not found in catalogue.")
        selected.append(c_res["courses"][0])
    return validate_and_order_prerequisites(
        selected,
        current_skills=emp["skills"],
        completed_courses=emp["completed_courses"],
        budget=req.budget,
        store=ds,
    )


@app.post("/api/advisory/validate-constraints")
def validate_constraints_endpoint(req: ConstraintValidateRequest) -> Dict[str, Any]:
    ds = get_data_store()
    val = validate_advisory_inputs(None, None, req.weekly_hours, req.budget, store=ds)
    if not val["valid"]:
        raise HTTPException(status_code=400, detail="; ".join(val["errors"]))
    selected: List[Dict[str, Any]] = []
    for cid in req.course_ids:
        c_res = course_lookup_tool(course_id=cid, store=ds)
        if not c_res["found"]:
            raise HTTPException(status_code=404, detail=f"Course '{cid}' not found.")
        selected.append(c_res["courses"][0])
    return validate_constraints(selected, weekly_hours=req.weekly_hours, budget=req.budget, store=ds)


@app.post("/api/advisory/roadmap/full")
def generate_full_roadmap_endpoint(req: RoadmapRequest) -> Dict[str, Any]:
    ds = get_data_store()
    val = validate_advisory_inputs(req.employee_id, req.target_role, req.weekly_hours, req.budget, store=ds)
    if not val["valid"]:
        raise HTTPException(status_code=400, detail="; ".join(val["errors"]))
    res = generate_learning_roadmap(
        req.employee_id,
        req.target_role,
        req.weekly_hours,
        req.budget,
        skill_overrides=req.skill_overrides,
        store=ds,
    )
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error", "Roadmap generation failed."))
    return res


@app.post("/api/advisory/roadmap/reduced")
def generate_reduced_roadmap_endpoint(req: RoadmapRequest) -> Dict[str, Any]:
    res = generate_full_roadmap_endpoint(req)
    return {
        "employee_id": res["employee_id"],
        "target_role": res["target_role"],
        "recommended_mode": res["recommended_mode"],
        "reduced_roadmap": res["reduced_roadmap"] or res["full_roadmap"],
        "full_roadmap": res["full_roadmap"],
        "assumptions": res["assumptions"],
    }


@app.post("/api/advisory/roadmap/add-course")
def add_course_to_roadmap(req: PlanCourseModifyRequest) -> Dict[str, Any]:
    """Add a course (official or curated) to the active session roadmap and recalculate prerequisites & budget."""
    ds = get_data_store()
    state = memory_manager.get_session(req.session_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Session '{req.session_id}' not found.")
    if not state.employee_id:
        raise HTTPException(status_code=400, detail="Please select an Employee Profile before adding courses to a plan.")

    cid = req.course_id.strip().upper()
    detail = course_detail_lookup_tool(cid, store=ds)
    if not detail["found"]:
        raise HTTPException(status_code=404, detail=detail["error"])

    if cid in (state.completed_courses or []):
        raise HTTPException(status_code=400, detail=f"Course '{cid}' is already completed by Employee {state.employee_id}.")

    existing_ids = {c["course_id"] for c in (state.final_roadmap.get("courses", []) if state.final_roadmap else [])}
    if cid in existing_ids:
        return {
            "added": False,
            "message": f"Course {cid} is already in your active learning roadmap.",
            "added_prerequisites": [],
            "state": state.to_dict(),
        }

    if cid not in state.custom_added_courses:
        state.custom_added_courses.append(cid)

    res = rebuild_plan_with_custom_courses(state, store=ds)
    state.session_status = "Completed"
    memory_manager.save_state(state)

    prereq_note = (
        f" (Also included unmet prerequisite(s): {', '.join(res['added_prerequisites'])})"
        if res["added_prerequisites"]
        else ""
    )
    return {
        "added": True,
        "message": f"Added {cid} – {detail['course']['title']} to your learning roadmap{prereq_note}.",
        "added_prerequisites": res["added_prerequisites"],
        "state": state.to_dict(),
    }


@app.post("/api/advisory/roadmap/remove-course")
def remove_course_from_roadmap(req: PlanCourseModifyRequest) -> Dict[str, Any]:
    """Remove a user-added course from the active session roadmap and recalculate metrics."""
    ds = get_data_store()
    state = memory_manager.get_session(req.session_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Session '{req.session_id}' not found.")

    cid = req.course_id.strip().upper()
    if cid not in (state.custom_added_courses or []):
        raise HTTPException(
            status_code=400,
            detail=f"Course '{cid}' is a core gap-driven course; adjust constraints or skills to modify core recommendations.",
        )
    state.custom_added_courses = [x for x in state.custom_added_courses if x != cid]
    rebuild_plan_with_custom_courses(state, store=ds)
    memory_manager.save_state(state)
    return {
        "removed": True,
        "message": f"Removed {cid} from your learning roadmap and recalculated schedule & budget.",
        "state": state.to_dict(),
    }


@app.post("/api/advisory/roadmap/save")
def save_roadmap_endpoint(req: SavePlanRequest) -> Dict[str, Any]:
    ds = get_data_store()
    val = validate_advisory_inputs(req.employee_id, req.target_role, req.weekly_hours, req.budget, store=ds)
    if not val["valid"]:
        raise HTTPException(status_code=400, detail="; ".join(val["errors"]))
    session_state = memory_manager.get_session(req.session_id) if req.session_id else None
    if session_state and session_state.final_roadmap and session_state.employee_id == req.employee_id.strip().upper():
        roadmap = {
            "employee_id": session_state.employee_id,
            "target_role": session_state.target_role,
            "recommended_mode": req.plan_type or session_state.final_roadmap.get("type", "full"),
            "full_roadmap": session_state.full_roadmap,
            "reduced_roadmap": session_state.reduced_roadmap,
            "active_roadmap": session_state.final_roadmap,
            "assumptions": session_state.assumptions,
        }
    else:
        roadmap = generate_learning_roadmap(
            req.employee_id,
            req.target_role,
            req.weekly_hours,
            req.budget,
            skill_overrides=req.skill_overrides,
            store=ds,
        )
    saved = save_learning_plan(roadmap, plan_type=req.plan_type)
    if session_state:
        session_state.saved_plan_id = saved["plan_id"]
        memory_manager.save_state(session_state)
    return saved


@app.get("/api/advisory/roadmap/saved")
def get_saved_roadmaps(employee_id: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    plans = list_saved_learning_plans(employee_id=employee_id)
    return {"plans": plans, "count": len(plans)}


# ----------------------------- Chatbot & Sessions -----------------------------


@app.post("/api/chat")
def chat_endpoint(req: ChatRequest) -> Dict[str, Any]:
    if not req.message or not req.message.strip():
        raise HTTPException(status_code=400, detail="Chat message cannot be empty.")
    ds = get_data_store()
    bot = EmployeeLearningChatbot(store=ds, memory=memory_manager)
    return bot.handle_message(req.session_id, req.message)


class ClearChatRequest(BaseModel):
    session_id: str


@app.post("/api/chat/clear")
def clear_chat_endpoint(req: ClearChatRequest) -> Dict[str, Any]:
    state = memory_manager.get_session(req.session_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Session '{req.session_id}' not found.")
    state.messages = []
    state.conversation_context = {}
    memory_manager.save_state(state)
    return {"cleared": True, "state": state.to_dict()}


@app.get("/api/sessions")
def list_sessions() -> Dict[str, Any]:
    return {"sessions": memory_manager.list_sessions()}


@app.post("/api/sessions/new")
def create_new_session() -> Dict[str, Any]:
    state = memory_manager.create_session()
    return state.to_dict()


@app.post("/api/sessions/{session_id}/reset")
def reset_session_endpoint(session_id: str) -> Dict[str, Any]:
    state = memory_manager.reset_session(old_session_id=session_id)
    return state.to_dict()


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str) -> Dict[str, Any]:
    state = memory_manager.get_session(session_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
    return state.to_dict()


# Serve built React frontend if available
_FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    _ASSETS_DIR = _FRONTEND_DIST / "assets"
    if _ASSETS_DIR.exists():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")
        target = _FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        return FileResponse(_FRONTEND_DIST / "index.html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
