"""Step 2 – Lookup Tools: Structured dataset lookup tools for the advisory agent."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.data_loader import DataStore, get_data_store


def employee_lookup_tool(employee_id: str, store: Optional[DataStore] = None) -> Dict[str, Any]:
    """Retrieve an employee's recorded skills and completed courses by employee ID."""
    ds = store or get_data_store()
    eid = (employee_id or "").strip().upper()
    if not eid:
        return {"found": False, "error": "Employee ID is required.", "source": "employee_skills.csv"}

    known = set(ds.list_employees())
    if eid not in known:
        return {
            "found": False,
            "employee_id": eid,
            "error": f"Employee ID '{eid}' was not found in employee records. Please verify your ID or contact the Learning team.",
            "source": "employee_skills.csv",
        }

    skills = ds.get_employee_skills(eid)
    completed = ds.get_completed_courses(eid)
    return {
        "found": True,
        "employee_id": eid,
        "skills": skills,
        "completed_courses": completed,
        "skill_count": len(skills),
        "source": "employee_skills.csv, completed_courses.csv",
    }


def get_employee_skills(employee_id: str, store: Optional[DataStore] = None) -> Dict[str, Any]:
    """Alias matching the project guide tool name `get_employee_skills()`."""
    return employee_lookup_tool(employee_id=employee_id, store=store)


def course_lookup_tool(
    course_id: Optional[str] = None,
    skill: Optional[str] = None,
    max_cost: Optional[float] = None,
    level: Optional[int] = None,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Look up courses by course_id, skill, max_cost, or difficulty level."""
    ds = store or get_data_store()
    df = ds.courses_df
    if df.empty:
        return {"found": False, "courses": [], "error": "Course catalogue is unavailable.", "source": "courses.csv"}

    sub = df.copy()
    if course_id:
        cid = course_id.strip().upper()
        sub = sub[sub["course_id"] == cid]
    if skill:
        sk = skill.strip().lower()
        sub = sub[sub["skill"].str.lower() == sk]
    if max_cost is not None:
        sub = sub[sub["cost"] <= float(max_cost)]
    if level is not None:
        sub = sub[sub["level"] == int(level)]

    records = [
        {
            "course_id": row["course_id"],
            "title": row["title"],
            "skill": row["skill"],
            "level": int(row["level"]),
            "hours": float(row["hours"]),
            "cost": float(row["cost"]),
            "prerequisite_id": None if str(row["prerequisite_id"]).strip().lower() in {"", "none", "nan", "<na>", "-"} or row["prerequisite_id"] is None else str(row["prerequisite_id"]).strip().upper(),
        }
        for _, row in sub.sort_values(["skill", "level", "course_id"]).iterrows()
    ]
    if not records:
        return {
            "found": False,
            "courses": [],
            "error": "No course is available matching the requested criteria.",
            "source": "courses.csv",
        }
    return {"found": True, "courses": records, "count": len(records), "source": "courses.csv"}


def search_courses(
    skill: Optional[str] = None,
    max_cost: Optional[float] = None,
    level: Optional[int] = None,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Alias matching the project guide tool name `search_courses()`."""
    return course_lookup_tool(skill=skill, max_cost=max_cost, level=level, store=store)


def skill_lookup_tool(skill: str, store: Optional[DataStore] = None) -> Dict[str, Any]:
    """Look up roles that require a given skill and courses that teach it."""
    ds = store or get_data_store()
    sk = (skill or "").strip()
    if not sk:
        return {"found": False, "error": "Skill name is required.", "source": "courses.csv, competency_matrix.xlsx"}

    sk_lower = sk.lower()
    courses = course_lookup_tool(skill=sk, store=ds).get("courses", [])
    roles_requiring: List[Dict[str, Any]] = []
    if not ds.competency_df.empty:
        sub = ds.competency_df[ds.competency_df["skill"].str.lower() == sk_lower]
        for _, row in sub.iterrows():
            roles_requiring.append(
                {"role": row["role"], "required_proficiency": int(row["required_proficiency"])}
            )

    found = bool(courses or roles_requiring)
    return {
        "found": found,
        "skill": sk,
        "courses": courses,
        "roles_requiring": roles_requiring,
        "error": None if found else f"Skill '{sk}' was not found in the catalogue or competency matrix.",
        "source": "courses.csv, competency_matrix.xlsx",
    }


def competency_lookup_tool(role: str, store: Optional[DataStore] = None) -> Dict[str, Any]:
    """Retrieve required skills and proficiency levels for a target role."""
    ds = store or get_data_store()
    r = (role or "").strip()
    if not r:
        return {"found": False, "error": "Target role is required.", "source": "competency_matrix.xlsx"}

    if ds.competency_df.empty:
        return {"found": False, "error": "Competency matrix is unavailable.", "source": "competency_matrix.xlsx"}

    sub = ds.competency_df[ds.competency_df["role"].str.lower() == r.lower()]
    if sub.empty:
        available = ds.list_roles()
        return {
            "found": False,
            "role": r,
            "available_roles": available,
            "error": f"Role '{r}' is not in the competency matrix. Available roles: {', '.join(available)}.",
            "source": "competency_matrix.xlsx",
        }

    canonical_role = str(sub.iloc[0]["role"])
    competencies = [
        {
            "skill": row["skill"],
            "required_proficiency": int(row["required_proficiency"]),
            "matrix_order": idx + 1,
        }
        for idx, (_, row) in enumerate(sub.iterrows())
    ]
    role_desc = ds.role_descriptions.get(canonical_role, {}).get("description", "")
    return {
        "found": True,
        "role": canonical_role,
        "description": role_desc,
        "competencies": competencies,
        "source": "competency_matrix.xlsx, role_descriptions.pdf",
    }


def prerequisite_lookup_tool(course_id: str, store: Optional[DataStore] = None) -> Dict[str, Any]:
    """Retrieve immediate and full prerequisite chain for a course."""
    ds = store or get_data_store()
    cid = (course_id or "").strip().upper()
    if ds.courses_df.empty:
        return {"found": False, "error": "Course catalogue is unavailable.", "source": "courses.csv"}

    course_map = {
        row["course_id"]: {
            "course_id": row["course_id"],
            "title": row["title"],
            "skill": row["skill"],
            "level": int(row["level"]),
            "hours": float(row["hours"]),
            "cost": float(row["cost"]),
            "prerequisite_id": None if str(row["prerequisite_id"]).strip().lower() in {"", "none", "nan", "<na>", "-"} or row["prerequisite_id"] is None else str(row["prerequisite_id"]).strip().upper(),
        }
        for _, row in ds.courses_df.iterrows()
    }
    if cid not in course_map:
        return {"found": False, "error": f"Course '{cid}' not found in catalogue.", "source": "courses.csv"}

    chain: List[Dict[str, Any]] = []
    visited = set()
    curr = course_map[cid]["prerequisite_id"]
    while curr:
        if curr in visited:
            return {
                "found": False,
                "course_id": cid,
                "error": f"Circular prerequisite detected involving '{curr}'.",
                "source": "courses.csv",
            }
        visited.add(curr)
        if curr not in course_map:
            return {
                "found": False,
                "course_id": cid,
                "error": f"Prerequisite course '{curr}' is missing from courses.csv.",
                "source": "courses.csv",
            }
        chain.append(course_map[curr])
        curr = course_map[curr]["prerequisite_id"]

    chain.reverse()
    return {
        "found": True,
        "course_id": cid,
        "immediate_prerequisite": course_map[cid]["prerequisite_id"],
        "prerequisite_chain": chain,
        "source": "courses.csv",
    }


def learning_policy_lookup_tool(topic: Optional[str] = None, store: Optional[DataStore] = None) -> Dict[str, Any]:
    """Retrieve structured learning policy limits and rules from learning_policy.pdf."""
    ds = store or get_data_store()
    p = ds.policy
    rules_summary = {
        "document_id": p.document_id,
        "currency_unit": p.currency_unit,
        "annual_budget_cap": p.annual_budget_cap,
        "min_weekly_hours": p.min_weekly_hours,
        "max_weekly_hours": p.max_weekly_hours,
        "max_duration_weeks": p.max_duration_weeks,
        "certification_requires_assessment": p.certification_requires_assessment,
        "no_guarantee_statement": p.no_guarantee_statement,
    }
    matched_sections = p.sections
    if topic:
        t_low = topic.strip().lower()
        filtered = [s for s in p.sections if t_low in s["title"].lower() or t_low in s["content"].lower()]
        if filtered:
            matched_sections = filtered

    return {
        "found": bool(p.raw_text or p.sections),
        "policy": rules_summary,
        "sections": matched_sections,
        "source": "learning_policy.pdf",
    }


def catalog_lookup_tool(
    category: Optional[str] = None,
    skill: Optional[str] = None,
    level: Optional[int] = None,
    max_cost: Optional[float] = None,
    min_hours: Optional[float] = None,
    max_hours: Optional[float] = None,
    source_status: Optional[str] = None,
    search: Optional[str] = None,
    include_curated: bool = True,
    store: Optional[DataStore] = None,
) -> Dict[str, Any]:
    """Search and filter the enriched catalog (Official Corporate Catalogue + Curated Sample Courses)."""
    ds = store or get_data_store()
    all_items = ds.get_enriched_catalog(include_curated=include_curated)
    categories = sorted({c["category"] for c in all_items})
    skills = sorted({c["skill"] for c in all_items})
    official_count = sum(1 for c in all_items if c.get("is_official"))
    curated_count = sum(1 for c in all_items if not c.get("is_official"))

    filtered = list(all_items)
    if category and category.lower() != "all":
        filtered = [c for c in filtered if c["category"].lower() == category.strip().lower()]
    if skill and skill.lower() != "all":
        sk_l = skill.strip().lower()
        filtered = [
            c for c in filtered
            if c["skill"].lower() == sk_l or any(s.lower() == sk_l for s in c.get("skills_covered", []))
        ]
    if level is not None:
        filtered = [c for c in filtered if int(c["level"]) == int(level)]
    if max_cost is not None:
        filtered = [c for c in filtered if float(c["cost"]) <= float(max_cost)]
    if min_hours is not None:
        filtered = [c for c in filtered if float(c["hours"]) >= float(min_hours)]
    if max_hours is not None:
        filtered = [c for c in filtered if float(c["hours"]) <= float(max_hours)]
    if source_status and source_status.lower() != "all":
        st_l = source_status.strip().lower()
        filtered = [c for c in filtered if st_l in c["source_status"].lower()]
    if search and search.strip():
        q = search.strip().lower()
        filtered = [
            c
            for c in filtered
            if q in c["course_id"].lower()
            or q in c["title"].lower()
            or q in c["category"].lower()
            or q in c["skill"].lower()
            or q in c["description"].lower()
            or any(q in s.lower() for s in c.get("skills_covered", []))
        ]

    return {
        "found": len(filtered) > 0,
        "courses": filtered,
        "count": len(filtered),
        "total_catalog": len(all_items),
        "official_count": official_count,
        "curated_count": curated_count,
        "categories": categories,
        "skills": skills,
        "source": "courses.csv, curated_courses_catalog.csv",
    }


def course_detail_lookup_tool(course_id: str, store: Optional[DataStore] = None) -> Dict[str, Any]:
    """Return complete metadata, prerequisite chain, and related courses for any catalog course."""
    ds = store or get_data_store()
    cid = (course_id or "").strip().upper()
    all_items = ds.get_enriched_catalog(include_curated=True)
    by_id = {c["course_id"]: c for c in all_items}
    if cid not in by_id:
        return {"found": False, "error": f"Course '{cid}' was not found in the catalog."}

    course = by_id[cid]
    # Build prerequisite chain across combined catalog
    chain: List[Dict[str, Any]] = []
    visited = set()
    curr = course.get("prerequisite_id")
    while curr and curr not in visited and curr in by_id:
        visited.add(curr)
        chain.append(by_id[curr])
        curr = by_id[curr].get("prerequisite_id")
    chain.reverse()

    related = [
        c
        for c in all_items
        if c["course_id"] != cid
        and (c["skill"].lower() == course["skill"].lower() or c["category"].lower() == course["category"].lower())
    ][:6]

    return {
        "found": True,
        "course": course,
        "prerequisite_chain": chain,
        "related_courses": related,
    }
