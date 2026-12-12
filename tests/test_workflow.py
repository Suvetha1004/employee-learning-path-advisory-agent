"""End-to-end API, conditional routing, missing info, and conflict tests."""

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_t10_unknown_employee():
    resp = client.post(
        "/api/advisory/analyze",
        json={"employee_id": "E9999", "target_role": "Data Analyst", "weekly_hours": 5, "budget": 600},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["route_taken"] == "ask_missing_information"
    assert any("E9999" in q["question"] for q in data["missing_info_questions"])


def test_t11_missing_target_role():
    resp = client.post(
        "/api/advisory/analyze",
        json={"employee_id": "E2001", "weekly_hours": 6, "budget": 600},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["route_taken"] == "ask_missing_information"
    assert any(q["field"] == "target_role" for q in data["missing_info_questions"])


def test_t12_conflicting_skill_information():
    resp = client.post(
        "/api/advisory/analyze",
        json={
            "employee_id": "E2001",
            "target_role": "Data Analyst",
            "weekly_hours": 6,
            "budget": 600,
            "claimed_skills": {"SQL": 3},
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["route_taken"] == "resolve_conflict"
    assert len(data["conflicts_detected"]) == 1
    assert data["conflicts_detected"][0]["user_stated_level"] == 3
    assert data["conflicts_detected"][0]["recorded_level"] == 1

    # Confirming conflict resolves and completes workflow
    resp2 = client.post(
        "/api/advisory/analyze",
        json={
            "session_id": data["session_id"],
            "confirm_conflicts": True,
        },
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["current_workflow_stage"] == "completed"
    assert data2["current_skills"]["SQL"] == 3


def test_datasets_status_and_courses_endpoints():
    st = client.get("/api/datasets/status")
    assert st.status_code == 200
    assert st.json()["valid"] is True

    crs = client.get("/api/courses", params={"skill": "Python", "include_curated": False})
    assert crs.status_code == 200
    assert crs.json()["count"] == 3

    # Expanded catalog includes 17 official + 46 curated courses across 6 categories
    all_crs = client.get("/api/courses")
    assert all_crs.status_code == 200
    body = all_crs.json()
    assert body["official_count"] == 17
    assert body["curated_count"] >= 40
    for cat in ["Programming", "Web Development", "Data & AI", "Cloud & DevOps", "Cybersecurity", "Professional Skills"]:
        assert cat in body["categories"]

    det = client.get("/api/courses/CUR-205")
    assert det.status_code == 200
    assert det.json()["course"]["source_status"] == "Curated Sample Course"
    assert len(det.json()["related_courses"]) > 0

    ov = client.get("/api/dashboard/overview")
    assert ov.status_code == 200
    assert ov.json()["total_employees"] == 6
    assert len(ov.json()["skills_distribution"]) >= 4


def test_add_and_remove_course_in_session_roadmap():
    ses = client.post("/api/sessions/new").json()
    sid = ses["session_id"]
    an = client.post(
        "/api/advisory/analyze",
        json={"session_id": sid, "employee_id": "E2001", "target_role": "Business Analyst", "weekly_hours": 6, "budget": 600},
    ).json()
    base_hours = an["estimated_total_hours"]

    add_res = client.post("/api/advisory/roadmap/add-course", json={"session_id": sid, "course_id": "CUR-404"})
    assert add_res.status_code == 200
    assert add_res.json()["added"] is True
    assert add_res.json()["state"]["estimated_total_hours"] > base_hours

    rem_res = client.post("/api/advisory/roadmap/remove-course", json={"session_id": sid, "course_id": "CUR-404"})
    assert rem_res.status_code == 200
    assert rem_res.json()["removed"] is True
    assert rem_res.json()["state"]["estimated_total_hours"] == base_hours


def test_all_employees_lookup_and_phase4_skill_update_conflict():
    # All 6 demo employees exist and load cleanly
    for eid in ["E2001", "E2002", "E2003", "E2004", "E2005", "E2006"]:
        r = client.get(f"/api/employees/{eid}")
        assert r.status_code == 200
        assert r.json()["employee_id"] == eid
        assert len(r.json()["skills"]) >= 1

    # New session starts Ready
    ses = client.post("/api/sessions/new").json()
    sid = ses["session_id"]
    assert ses["session_status"] == "Ready"

    # E2001 has Python=2 in HR dataset; submitting Python=1 triggers conflict detection
    upd1 = client.post(
        "/api/employees/E2001/skills/update",
        json={"session_id": sid, "skill": "Python", "proficiency": 1},
    )
    assert upd1.status_code == 200
    assert upd1.json()["conflict"] is True
    assert upd1.json()["conflict_detail"]["recorded_level"] == 2
    assert upd1.json()["conflict_detail"]["user_stated_level"] == 1

    # Confirming updates session ONLY without altering HR record
    upd2 = client.post(
        "/api/employees/E2001/skills/update",
        json={"session_id": sid, "skill": "Python", "proficiency": 1, "confirm_override": True},
    )
    assert upd2.status_code == 200
    assert upd2.json()["updated"] is True
    assert upd2.json()["recorded_skills"]["Python"] == 2
    assert upd2.json()["state"]["current_skills"]["Python"] == 1

    # Invalid skill rejected with 400 (never 500)
    bad = client.post(
        "/api/employees/E2001/skills/update",
        json={"session_id": sid, "skill": "Quantum Pottery", "proficiency": 2},
    )
    assert bad.status_code == 400

    # Chat clear & session reset work cleanly
    clr = client.post("/api/chat/clear", json={"session_id": sid})
    assert clr.status_code == 200
    rst = client.post(f"/api/sessions/{sid}/reset")
    assert rst.status_code == 200
    assert rst.json()["session_id"] != sid
    assert rst.json()["session_status"] == "Ready"

