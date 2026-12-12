"""Employee Learning Assistant Chatbot connected to the 10-step advisory agent."""

from __future__ import annotations

import json
import logging
import math
import re
from typing import Any, Dict, List, Optional

import httpx

from backend.agent_state import AgentState
from backend.config import settings
from backend.data_loader import DataStore, get_data_store
from backend.lookup_tools import (
    catalog_lookup_tool,
    competency_lookup_tool,
    course_detail_lookup_tool,
    course_lookup_tool,
    learning_policy_lookup_tool,
    prerequisite_lookup_tool,
)
from backend.memory import SessionMemoryManager
from backend.plan_generator import generate_learning_roadmap, list_saved_learning_plans, save_learning_plan
from backend.planning_tools import LEVEL_LABELS
from backend.retrieval_grader import RetrievalGrader
from backend.retriever import AdvisoryRetriever
from backend.validators import enforce_response_guardrails
from backend.workflow import AdvisoryWorkflowEngine

logger = logging.getLogger(__name__)

WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "twelve": 12,
}

SKILL_ALIASES = {
    "visualization": "Data Visualisation",
    "visualisation": "Data Visualisation",
    "data visualization": "Data Visualisation",
    "data visualisation": "Data Visualisation",
    "viz": "Data Visualisation",
    "stats": "Statistics",
    "statistics": "Statistics",
    "req gathering": "Requirements Gathering",
    "requirements": "Requirements Gathering",
    "requirements gathering": "Requirements Gathering",
    "comm": "Communication",
    "communication": "Communication",
    "governance": "Data Governance",
    "data governance": "Data Governance",
    "python": "Python",
    "sql": "SQL",
    "excel": "Excel",
    "java": "Java",
    "c++": "C++",
    "dsa": "DSA",
    "data structures": "DSA",
    "problem solving": "Problem Solving",
    "html": "HTML",
    "css": "CSS",
    "javascript": "JavaScript",
    "js": "JavaScript",
    "react": "React",
    "node": "Node.js",
    "node.js": "Node.js",
    "full stack": "Full Stack",
    "machine learning": "Machine Learning",
    "ml": "Machine Learning",
    "deep learning": "Deep Learning",
    "generative ai": "Generative AI",
    "genai": "Generative AI",
    "llm": "Generative AI",
    "data analytics": "Data Analytics",
    "aws": "AWS",
    "azure": "Azure",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "network security": "Network Security",
    "cybersecurity": "Cybersecurity Fundamentals",
    "secure coding": "Secure Coding",
    "leadership": "Leadership",
    "teamwork": "Teamwork",
    "project management": "Project Management",
}


class EmployeeLearningChatbot:
    """Context-aware AI/Deterministic chatbot grounded in session state, datasets, and policy."""

    def __init__(
        self,
        store: Optional[DataStore] = None,
        memory: Optional[SessionMemoryManager] = None,
    ) -> None:
        self.store = store or get_data_store()
        self.memory = memory or SessionMemoryManager()
        self.retriever = AdvisoryRetriever(self.store)
        self.grader = RetrievalGrader(self.retriever)
        self.workflow = AdvisoryWorkflowEngine(self.store)

    def _known_skills(self) -> List[str]:
        skills = set()
        if not self.store.courses_df.empty:
            skills.update(self.store.courses_df["skill"].dropna().tolist())
        if not self.store.curated_courses_df.empty:
            skills.update(self.store.curated_courses_df["skill"].dropna().tolist())
        if not self.store.competency_df.empty:
            skills.update(self.store.competency_df["skill"].dropna().tolist())
        return sorted(skills)

    def _detect_skill_in_text(self, text: str) -> Optional[str]:
        t_low = text.lower()
        for alias, canonical in sorted(SKILL_ALIASES.items(), key=lambda kv: -len(kv[0])):
            if re.search(rf"\b{re.escape(alias)}\b", t_low):
                return canonical
        for sk in self._known_skills():
            if re.search(rf"\b{re.escape(sk.lower())}\b", t_low):
                return sk
        return None

    def _is_hypothetical_question(self, text: str) -> bool:
        t_low = text.lower()
        return any(
            phrase in t_low
            for phrase in [
                "what if",
                "what happens if",
                "would happen if",
                "can i complete",
                "could i finish",
                "if i increase",
                "if i raise",
                "if i reduce",
                "if my budget",
            ]
        )

    def _extract_updates_from_message(self, text: str, state: AgentState) -> Dict[str, Any]:
        """Extract concrete parameter changes (ignoring hypothetical what-if questions)."""
        if self._is_hypothetical_question(text):
            return {"updated": False, "confirm_conflicts": False}

        updated = False
        confirm_conflicts = False

        # Employee ID (e.g. E2001 or E9999)
        if m := re.search(r"\b(E\d{3,5})\b", text, re.IGNORECASE):
            new_eid = m.group(1).upper()
            if new_eid != state.employee_id:
                state.employee_id = new_eid
                state.claimed_skills = {}
                state.confirmed_skill_overrides = {}
                state.conversation_context = {}
                updated = True

        # Target role
        for role in self.store.list_roles():
            if role.lower() in text.lower():
                if state.target_role != role:
                    state.target_role = role
                    updated = True
                break

        # Weekly hours
        if m := re.search(r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)(?:\s*(?:per|a|/)\s*week)?", text, re.IGNORECASE):
            val = float(m.group(1))
            if state.available_weekly_hours != val:
                state.available_weekly_hours = val
                updated = True

        # Budget
        if m := re.search(r"(?:budget(?:\s*(?:is|of|to))?\s*[:=]?\s*|cu\s*)(\d+(?:\.\d+)?)", text, re.IGNORECASE):
            val = float(m.group(1))
            if state.available_budget != val:
                state.available_budget = val
                updated = True
        elif re.search(r"\bzero\s*budget\b", text, re.IGNORECASE):
            state.available_budget = 0.0
            updated = True

        # Skill claim (e.g. "my SQL level is 3" or "Python proficiency 1")
        for sk in self._known_skills():
            pat = re.compile(
                rf"\b{re.escape(sk)}\b\s*(?:is|at|level|proficiency)?\s*(?:level\s*)?([0-3])\b",
                re.IGNORECASE,
            )
            if m := pat.search(text):
                state.claimed_skills[sk] = int(m.group(1))
                updated = True

        # Conflict confirmation
        if state.conflicts_detected:
            t_low = text.lower()
            if any(w in t_low for w in ["use my", "confirm", "stated", "use mine", "override"]):
                confirm_conflicts = True
                updated = True
            elif any(w in t_low for w in ["use record", "keep record", "use dataset", "record is right"]):
                state.claimed_skills = {}
                state.conflicts_detected = []
                updated = True

        return {"updated": updated, "confirm_conflicts": confirm_conflicts}

    def _build_suggested_questions(self, state: AgentState) -> List[str]:
        if state.missing_info_questions or state.conflicts_detected:
            return [
                "How does this website work?",
                "What are the learning policy limits?",
                "How does prerequisite validation work?",
            ]
        suggestions = [
            "Explain my learning roadmap step by step",
            "Why do I have these skill gaps?",
            "What are the prerequisites for my courses?",
            "What is my remaining learning budget?",
            "Compare two recommended courses",
        ]
        if state.reduced_roadmap:
            suggestions.insert(1, "Why did I receive a reduced roadmap?")
        return suggestions[:5]

    def _format_course_line(self, c: Dict[str, Any]) -> str:
        prereq = c.get("prerequisite_id") or "None"
        return (
            f"**{c['course_id']} – {c['title']}** ({c['skill']}, Level {c['level']}, "
            f"{c['hours']:g} hrs, {c['cost']:g} {self.store.policy.currency_unit}, Prerequisite: {prereq})"
        )

    def _handle_what_if(self, text: str, state: AgentState) -> Optional[Dict[str, Any]]:
        """Handle hypothetical budget/time/skip simulations without mutating saved plans."""
        q_low = text.lower()
        if not state.employee_id or not state.target_role:
            return None

        # 1. What happens if I skip a course?
        if "skip" in q_low:
            cids = re.findall(r"\b(C\d{3})\b", text, re.IGNORECASE)
            target_cid = cids[0].upper() if cids else None
            if not target_cid:
                last_cids = state.conversation_context.get("last_course_ids") or []
                if last_cids:
                    target_cid = last_cids[0]
                elif state.recommended_courses:
                    target_cid = state.recommended_courses[0]["course_id"]
            if target_cid:
                c_res = course_lookup_tool(course_id=target_cid, store=self.store)
                if not c_res["found"]:
                    return {"answer": c_res["error"], "sources": ["courses.csv"]}
                c = c_res["courses"][0]
                dependents = self.store.courses_df[
                    self.store.courses_df["prerequisite_id"] == target_cid
                ]["course_id"].tolist()
                dep_txt = (
                    f" Downstream courses blocked without it: **{', '.join(dependents)}**."
                    if dependents
                    else ""
                )
                state.conversation_context["last_course_ids"] = [target_cid]
                return {
                    "answer": (
                        f"If you skip **{target_cid} – {c['title']}** ({c['skill']} Level {c['level']}), "
                        f"your **{c['skill']}** competency gap toward **{state.target_role}** will remain incomplete "
                        f"(and you will save {c['hours']:g} hrs / {c['cost']:g} CU).{dep_txt}"
                    ),
                    "sources": ["courses.csv", "competency_matrix.xlsx"],
                }

        # 2. Can I complete in X months / weeks?
        if any(k in q_low for k in ["month", "week"]) and any(k in q_low for k in ["can i", "could i", "complete", "finish"]):
            months_m = re.search(r"(\d+|one|two|three|four|five|six)\s*months?", q_low)
            weeks_m = re.search(r"(\d+|one|two|three|four|five|six|eight|ten|twelve)\s*weeks?", q_low)
            target_weeks = None
            if months_m:
                raw = months_m.group(1)
                n = WORD_NUMBERS.get(raw, None) or int(raw)
                target_weeks = n * 4
            elif weeks_m:
                raw = weeks_m.group(1)
                target_weeks = WORD_NUMBERS.get(raw, None) or int(raw)

            if target_weeks and state.final_roadmap:
                hrs = state.estimated_total_hours
                curr_wks = state.estimated_weeks
                needed_weekly = round(hrs / target_weeks, 1) if hrs > 0 else 0
                max_wk = self.store.policy.max_weekly_hours
                feasible = needed_weekly <= max_wk
                return {
                    "answer": (
                        f"Your active roadmap requires **{hrs:g} total hours** (currently **{curr_wks} weeks** at "
                        f"**{state.effective_weekly_hours:g} hrs/week**).\n\n"
                        f"To finish within **{target_weeks} weeks**, you would need **{needed_weekly} hrs/week**. "
                        + (
                            f"**Yes**, that is within the policy limit of {max_wk:g} hrs/week (Rule R2)—raising your weekly hours to {math.ceil(needed_weekly)} hrs/week would fit!"
                            if feasible
                            else f"**No**, for the full set of courses that exceeds the policy maximum of **{max_wk:g} hrs/week** (Rule R2; fastest possible is {math.ceil(hrs / max_wk)} weeks). However, a **Reduced Roadmap** can prioritize top gaps within {target_weeks} weeks."
                        )
                    ),
                    "sources": ["learning_policy.pdf", "courses.csv"],
                }

        # 3. What happens if I increase / change budget?
        if "budget" in q_low:
            amt_m = re.search(r"(\d+(?:\.\d+)?)", text)
            hyp_budget = float(amt_m.group(1)) if amt_m else self.store.policy.annual_budget_cap
            sim = generate_learning_roadmap(
                employee_id=state.employee_id,
                target_role=state.target_role,
                weekly_hours=float(state.available_weekly_hours or 6),
                budget=hyp_budget,
                skill_overrides=state.confirmed_skill_overrides or state.claimed_skills,
                completed_courses_override=state.completed_courses,
                store=self.store,
            )
            if sim.get("success"):
                act = sim["active_roadmap"]
                cap_note = (
                    f" Note: Policy Rule R1 caps annual spending at **{self.store.policy.annual_budget_cap:g} CU**, so {hyp_budget:g} CU is evaluated at the 600 CU cap."
                    if hyp_budget > self.store.policy.annual_budget_cap
                    else ""
                )
                return {
                    "answer": (
                        f"If your budget is **{hyp_budget:g} CU** (at {state.effective_weekly_hours or 6:g} hrs/week), "
                        f"the advisory agent builds a **{act['type'].title()} Roadmap** with **{act['total_courses']} courses**, "
                        f"**{act['total_hours']:g} hours** (~{act['estimated_weeks']} weeks), costing **{act['total_cost']:g} CU**.{cap_note}"
                    ),
                    "sources": ["learning_policy.pdf", "courses.csv"],
                }
        return None

    def _handle_course_comparison(self, text: str, state: AgentState) -> Optional[Dict[str, Any]]:
        q_low = text.lower()
        if "compare" not in q_low and "difference between" not in q_low:
            return None

        # Check proficiency level difference first (e.g. "difference between beginner and intermediate")
        if any(w in q_low for w in ["beginner", "intermediate", "advanced", "level 0", "level 1", "level 2", "level 3"]):
            return {
                "answer": (
                    "Per **learning_policy.pdf (Section 3: Definitions)**:\n"
                    "- **Level 0**: No recorded skill\n"
                    "- **Level 1 (Beginner)**: Can do basic tasks with help\n"
                    "- **Level 2 (Intermediate)**: Can do usual tasks alone\n"
                    "- **Level 3 (Advanced)**: Can do difficult tasks and guide others"
                ),
                "sources": ["learning_policy.pdf"],
            }

        cids = [c.upper() for c in re.findall(r"\b(CUR-\d{3}|C\d{3})\b", text, re.IGNORECASE)]
        courses_to_compare: List[Dict[str, Any]] = []
        for cid in cids[:2]:
            res = course_detail_lookup_tool(course_id=cid, store=self.store)
            if res["found"]:
                courses_to_compare.append(res["course"])

        if len(courses_to_compare) < 2 and len(state.recommended_courses) >= 2:
            courses_to_compare = state.recommended_courses[:2]
        elif len(courses_to_compare) < 2 and len(state.conversation_context.get("last_course_ids", [])) >= 2:
            for cid in state.conversation_context["last_course_ids"][:2]:
                res = course_detail_lookup_tool(course_id=cid, store=self.store)
                if res["found"]:
                    courses_to_compare.append(res["course"])

        if len(courses_to_compare) >= 2:
            a, b = courses_to_compare[0], courses_to_compare[1]
            state.conversation_context["last_course_ids"] = [a["course_id"], b["course_id"]]
            return {
                "answer": (
                    f"Comparison between **{a['course_id']}** and **{b['course_id']}**:\n"
                    f"- {self._format_course_line(a)}\n"
                    f"- {self._format_course_line(b)}\n\n"
                    f"**Summary:** {a['course_id']} is Level {a['level']} ({a['hours']:g}h, {a['cost']:g} CU), whereas "
                    f"{b['course_id']} is Level {b['level']} ({b['hours']:g}h, {b['cost']:g} CU)."
                ),
                "sources": ["courses.csv"],
            }
        return None

    def _deterministic_answer(self, user_message: str, state: AgentState, extracted: Dict[str, Any]) -> Dict[str, Any]:
        """Context-aware dataset & policy grounded reasoning engine."""
        q_low = user_message.lower()
        sources: List[str] = []
        mentioned_skill = self._detect_skill_in_text(user_message)
        has_pronoun = bool(re.search(r"\b(it|this|that|them|those|its)\b", q_low))

        # 0. Save plan command
        if "save" in q_low and ("plan" in q_low or "roadmap" in q_low):
            if state.final_roadmap:
                payload = {
                    "employee_id": state.employee_id,
                    "target_role": state.target_role,
                    "recommended_mode": "reduced" if state.route_taken == "reduced_roadmap" else "full",
                    "full_roadmap": state.full_roadmap,
                    "reduced_roadmap": state.reduced_roadmap,
                    "active_roadmap": state.final_roadmap,
                    "assumptions": state.assumptions,
                }
                res = save_learning_plan(payload)
                state.saved_plan_id = res["plan_id"]
                return {
                    "answer": f"{res['message']} (Employee {state.employee_id}, Target Role: {state.target_role}).",
                    "sources": ["advisory_sessions.db", "learning_policy.pdf"],
                }
            return {
                "answer": "No active roadmap is ready to save yet. Complete your Employee Profile details first.",
                "sources": [],
            }

        # 1. Active conflicts / missing inputs
        if state.conflicts_detected:
            lines = ["I detected a conflict between your statement and our employee records:"]
            for c in state.conflicts_detected:
                lines.append(f"- {c['message']}")
            lines.append("Reply 'confirm my level' to use your stated level, or 'use record' to keep the dataset value.")
            return {"answer": "\n".join(lines), "sources": ["employee_skills.csv"]}

        if state.missing_info_questions and (
            extracted["updated"]
            or any(k in q_low for k in ["help me build", "generate my roadmap", "start my plan"])
        ):
            lines = ["Before I generate your roadmap, I need a few missing details:"]
            for q in state.missing_info_questions:
                lines.append(f"- {q['question']}")
            return {"answer": "\n".join(lines), "sources": ["competency_matrix.xlsx", "learning_policy.pdf"]}

        # 2. Certification / promotion questions (Rules R9 & R10)
        if any(k in q_low for k in ["certif", "promot", "guarantee", "assessment", "diploma"]):
            pol = learning_policy_lookup_tool("certificate")
            return {
                "answer": (
                    f"{pol['policy']['no_guarantee_statement']} "
                    "Under Learning Policy Rule R10, course completion alone does not give a certificate—a certificate "
                    "requires both course completion and a separate passed assessment. Eligibility can be checked by the Learning team."
                ),
                "sources": ["learning_policy.pdf"],
            }

        # 3. What-if simulations (skip course, time limit, budget change)
        if what_if := self._handle_what_if(user_message, state):
            return what_if

        # 4. Comparisons & Proficiency Level meanings
        if cmp_res := self._handle_course_comparison(user_message, state):
            return cmp_res
        if any(k in q_low for k in ["beginner", "intermediate", "advanced", "skill levels mean", "level scale"]):
            return {
                "answer": (
                    "Per **learning_policy.pdf (Section 3: Definitions)**:\n"
                    "- **Level 0**: No recorded skill\n"
                    "- **Level 1 (Beginner)**: Can do basic tasks with help\n"
                    "- **Level 2 (Intermediate)**: Can do usual tasks alone\n"
                    "- **Level 3 (Advanced)**: Can do difficult tasks and guide others"
                ),
                "sources": ["learning_policy.pdf"],
            }

        # 5. Specific Course ID lookup (supports both C101 and CUR-101)
        if m := re.search(r"\b(CUR-\d{3}|C\d{3})\b", user_message, re.IGNORECASE):
            cid = m.group(1).upper()
            det_res = course_detail_lookup_tool(course_id=cid, store=self.store)
            if not det_res["found"]:
                return {"answer": det_res["error"], "sources": ["courses.csv", "curated_courses_catalog.csv"]}
            c = det_res["course"]
            state.conversation_context["last_course_ids"] = [cid]
            state.conversation_context["last_skill"] = c["skill"]
            prereq_txt = f"Requires {c['prerequisite_id']} first" if c["prerequisite_id"] else "No prerequisite required"
            chain_txt = " → ".join(p["course_id"] for p in det_res.get("prerequisite_chain", []))
            extra = f" (Full prerequisite sequence: {chain_txt} → {cid})." if chain_txt else "."
            status_note = ""
            if state.final_roadmap:
                in_active = any(x["course_id"] == cid for x in state.final_roadmap.get("courses", []))
                excluded_match = [x for x in (state.final_roadmap.get("excluded_courses") or []) if x["course_id"] == cid]
                if in_active:
                    status_note = " It IS included in your active roadmap."
                elif cid in state.completed_courses:
                    status_note = f" It was skipped because you already completed {cid}."
                elif excluded_match:
                    status_note = f" Note: {excluded_match[0].get('exclusion_reason', 'Excluded due to constraints.')}"
            src_label = f" [{c['source_status']}]"
            return {
                "answer": f"{self._format_course_line(c)}{src_label}. {c['description']} Prerequisites: {prereq_txt}{extra}{status_note}",
                "sources": ["courses.csv" if c.get("is_official") else "curated_courses_catalog.csv", "completed_courses.csv"],
            }

        # 6. Contextual pronoun follow-up on previously discussed course(s)
        last_cids = state.conversation_context.get("last_course_ids") or []
        if has_pronoun and last_cids and any(k in q_low for k in ["cost", "price", "much", "hour", "time", "long", "prereq"]):
            resolved_courses = []
            for cid in last_cids:
                res = course_detail_lookup_tool(course_id=cid, store=self.store)
                if res["found"]:
                    resolved_courses.append(res["course"])
            if resolved_courses:
                total_c = sum(c["cost"] for c in resolved_courses)
                total_h = sum(c["hours"] for c in resolved_courses)
                lines = ["Based on the course(s) we just discussed:"]
                for c in resolved_courses:
                    lines.append(f"- {self._format_course_line(c)} [{c['source_status']}]")
                if len(resolved_courses) > 1:
                    lines.append(f"**Combined:** {total_h:g} hours, **{total_c:g} {self.store.policy.currency_unit}**.")
                return {"answer": "\n".join(lines), "sources": ["courses.csv", "curated_courses_catalog.csv"]}

        # 6b. Employee Directory / Learning Progress questions
        if any(k in q_low for k in ["all employees", "list employees", "employee directory"]):
            emps = self.store.list_employees()
            lines = [f"There are **{len(emps)} employees** in `employee_skills.csv`:"]
            for eid in emps:
                sks = self.store.get_employee_skills(eid)
                comp = self.store.get_completed_courses(eid)
                sk_str = ", ".join(f"{k} L{v}" for k, v in sks.items())
                lines.append(f"- **{eid}**: {sk_str} (Completed: {', '.join(comp) or 'None'})")
            return {"answer": "\n".join(lines), "sources": ["employee_skills.csv", "completed_courses.csv"]}

        if any(k in q_low for k in ["learning progress", "my progress", "saved plan"]):
            if not state.employee_id:
                return {
                    "answer": "Select an Employee ID in **Employee Profile** or the **Dashboard Employee Directory** to inspect learning progress.",
                    "sources": ["completed_courses.csv"],
                }
            saved = list_saved_learning_plans(state.employee_id)
            comp = state.completed_courses
            official_total = len(self.store.courses_df)
            pct = round((len(comp) / official_total) * 100) if official_total else 0
            return {
                "answer": (
                    f"**Learning Progress for {state.employee_id}:**\n"
                    f"- **Completed Official Courses:** {len(comp)}/{official_total} ({pct}%): {', '.join(comp) or 'None'}\n"
                    f"- **Active Roadmap Courses:** {len(state.recommended_courses)} ({state.estimated_total_hours:g} hrs, {state.estimated_total_cost:g} CU)\n"
                    f"- **Saved Plans in Audit Log:** {len(saved)}"
                ),
                "sources": ["completed_courses.csv", "advisory_sessions.db"],
            }

        # 7. Current skills / completed courses question
        if any(k in q_low for k in ["current skill", "my skill", "what skills do i have", "completed course"]):
            if not state.employee_id:
                return {
                    "answer": "No employee is selected yet. Enter your Employee ID (e.g., E2001–E2006) in Employee Profile or tell me your ID here.",
                    "sources": ["employee_skills.csv"],
                }
            skills_txt = (
                ", ".join(f"**{k}** (Level {v} – {LEVEL_LABELS.get(v, str(v))})" for k, v in state.current_skills.items())
                or "None recorded"
            )
            comp_txt = ", ".join(state.completed_courses) or "None recorded"
            return {
                "answer": (
                    f"For Employee **{state.employee_id}**:\n"
                    f"- **Current Skills:** {skills_txt}\n"
                    f"- **Completed Courses:** {comp_txt}"
                ),
                "sources": ["employee_skills.csv", "completed_courses.csv"],
            }

        # 8. Contextual course lookup for a skill (Official + Curated Sample Courses clearly distinguished)
        target_skill = mentioned_skill or (state.conversation_context.get("last_skill") if has_pronoun else None)
        if target_skill and any(k in q_low for k in ["course", "improve", "learn", "take", "which one", "recommend", "catalog"]):
            official_res = course_lookup_tool(skill=target_skill, store=self.store)
            curated_res = catalog_lookup_tool(skill=target_skill, source_status="Curated", include_curated=True, store=self.store)
            official_list = official_res.get("courses", []) if official_res["found"] else []
            curated_list = curated_res.get("courses", []) if curated_res["found"] else []

            if not official_list and not curated_list:
                return {
                    "answer": f"No course is available in `courses.csv` or the curated catalog for **{target_skill}**. This must be escalated to the Learning team.",
                    "sources": ["courses.csv", "curated_courses_catalog.csv"],
                }

            curr_lvl = state.current_skills.get(target_skill, 0)
            req_lvl = next(
                (c["required_proficiency"] for c in state.skill_comparisons if c["skill"].lower() == target_skill.lower()),
                None,
            )
            official_candidates = [
                c for c in official_list
                if c["course_id"] not in state.completed_courses
                and c["level"] > curr_lvl
                and (req_lvl is None or c["level"] <= req_lvl)
            ] or [c for c in official_list if c["course_id"] not in state.completed_courses]

            curated_candidates = [c for c in curated_list if c["course_id"] not in state.completed_courses][:4]
            combined = official_candidates + curated_candidates
            state.conversation_context["last_skill"] = target_skill
            state.conversation_context["last_course_ids"] = [c["course_id"] for c in (official_candidates or curated_candidates)]

            lines = [f"Courses for **{target_skill}**:"]
            if official_candidates:
                lines.append("\n**Official Corporate Catalogue (`courses.csv`):**")
                for c in official_candidates:
                    lines.append(f"- {self._format_course_line(c)}")
            if curated_candidates:
                lines.append("\n**Curated Sample Courses (`curated_courses_catalog.csv` — Supplemental, not officially approved):**")
                for c in curated_candidates:
                    lines.append(f"- {self._format_course_line(c)}")
            return {
                "answer": "\n".join(lines),
                "sources": (["courses.csv"] if official_candidates else []) + (["curated_courses_catalog.csv"] if curated_candidates else []),
            }

        # 9. Why reduced roadmap / excluded courses
        if any(k in q_low for k in ["reduced", "difference between full", "why wasn't", "not included", "excluded", "budget is insufficient", "insufficient"]):
            sources.extend(["learning_policy.pdf", "courses.csv"])
            if state.reduced_roadmap:
                red = state.reduced_roadmap
                full = state.full_roadmap or {}
                excl = red.get("excluded_courses", [])
                uncov = red.get("uncovered_gaps", [])
                excl_str = "\n".join(
                    f"- **{e['course_id']} ({e['title']})**: {e.get('exclusion_reason', 'Excluded due to constraints.')}"
                    for e in excl[:6]
                ) or "- None"
                uncov_str = ", ".join(f"{u['skill']} (gap {u['gap']})" for u in uncov) or "None"
                return {
                    "answer": (
                        f"Your **Full Roadmap** requires **{full.get('total_courses', 0)} courses** "
                        f"({full.get('total_hours', 0):g} hours, {full.get('total_cost', 0):g} CU, {full.get('estimated_weeks', 0)} weeks), "
                        f"which exceeds your active limits ({red['constraints']['effective_budget']:g} CU budget / "
                        f"{self.store.policy.max_duration_weeks}-week max at {red['constraints']['effective_weekly_hours']:g} hrs/week).\n\n"
                        f"Per Policy Rule R8 (prioritizing largest skill gaps first, then competency matrix order), "
                        f"the **Reduced Roadmap** selects **{red['total_courses']} courses** ({red['total_hours']:g} hours, "
                        f"{red['total_cost']:g} CU, {red['estimated_weeks']} weeks).\n\n"
                        f"**Excluded courses:**\n{excl_str}\n\n"
                        f"**Remaining uncovered gaps:** {uncov_str}."
                    ),
                    "sources": sources,
                }
            return {
                "answer": (
                    "A **Full Learning Roadmap** covers every missing skill up to the target role's required proficiency. "
                    "A **Reduced Learning Roadmap** is generated automatically when the full plan exceeds your budget (or 600 CU annual cap) "
                    "or the 26-week planning limit—it prioritizes the largest skill gaps first (Rule R8) and lists uncovered gaps clearly."
                ),
                "sources": sources,
            }

        # 10. Skill gap explanation
        if any(k in q_low for k in ["gap", "missing competenc", "why do i need", "improve my skills"]):
            if not state.target_role:
                return {
                    "answer": "Please select your Employee ID and Target Role first so I can calculate your exact skill gaps from `competency_matrix.xlsx`.",
                    "sources": ["competency_matrix.xlsx"],
                }
            comp = competency_lookup_tool(state.target_role, store=self.store)
            sources.extend(["employee_skills.csv", "competency_matrix.xlsx", "role_descriptions.pdf"])
            if mentioned_skill:
                for cmp_item in state.skill_comparisons:
                    if cmp_item["skill"].lower() == mentioned_skill.lower():
                        state.conversation_context["last_skill"] = cmp_item["skill"]
                        return {
                            "answer": (
                                f"For **{state.target_role}**, **{cmp_item['skill']}** requires **Level {cmp_item['required_proficiency']}** "
                                f"({cmp_item['required_label']}), while your current proficiency is **Level {cmp_item['current_proficiency']}** "
                                f"({cmp_item['current_label']}). Gap: **{cmp_item['gap']}** ({cmp_item['gap_severity']}). "
                                f"{cmp_item['why_required']}"
                            ),
                            "sources": sources,
                        }
                return {
                    "answer": f"**{mentioned_skill}** is not listed as a required competency for **{state.target_role}** in `competency_matrix.xlsx`.",
                    "sources": sources,
                }
            if not state.identified_skill_gaps:
                return {
                    "answer": f"Employee {state.employee_id} has **no skill gaps** for **{state.target_role}**. All required benchmarks are met.",
                    "sources": sources,
                }
            state.conversation_context["last_skill"] = state.identified_skill_gaps[0]["skill"]
            lines = [f"For **{state.target_role}** ({comp.get('description', '')}), your prioritized skill gaps are:"]
            for g in state.identified_skill_gaps:
                lines.append(
                    f"{g['priority_rank']}. **{g['skill']}**: Current Level {g['current_proficiency']} → Required Level {g['required_proficiency']} (Gap: {g['gap']})"
                )
            if state.unavailable_skills:
                lines.append("\n**Unavailable courses:** " + "; ".join(u["message"] for u in state.unavailable_skills))
            return {"answer": "\n".join(lines), "sources": sources}

        # 11. Prerequisites explanation
        if any(k in q_low for k in ["prerequisite", "prereq", "order", "first", "sequence"]):
            sources.extend(["courses.csv", "completed_courses.csv"])
            if state.recommended_courses:
                first = state.recommended_courses[0]
                state.conversation_context["last_course_ids"] = [first["course_id"]]
                lines = [
                    f"You should start with {self._format_course_line(first)}.",
                    "\n**Prerequisite validation (Rules R5 & R6):**",
                ]
                for p in state.prerequisite_validation:
                    req_txt = p["required_prerequisite"] or "None"
                    lines.append(f"- **{p['course_id']} ({p['course_title']})**: Prereq `{req_txt}` → **{p['status']}**")
                return {"answer": "\n".join(lines), "sources": sources}
            return {
                "answer": (
                    "Prerequisite validation (Policy Rules R5 & R6) ensures foundational courses come before dependent courses. "
                    "A prerequisite is satisfied if you completed it, have skill proficiency at or above its level, or take it earlier in the plan."
                ),
                "sources": ["learning_policy.pdf", "courses.csv"],
            }

        # 12. Duration / weeks / budget / hours / policy
        if any(k in q_low for k in ["week", "time", "duration", "hour", "budget", "cost", "cu", "money", "policy", "limits"]):
            sources.extend(["learning_policy.pdf", "courses.csv"])
            if state.final_roadmap and "policy" not in q_low:
                c = state.final_roadmap["constraints"]
                return {
                    "answer": (
                        f"Your active (**{state.final_roadmap['type'].title()}**) roadmap totals **{state.estimated_total_hours:g} hours** "
                        f"across **{len(state.recommended_courses)} courses**, estimated at **{state.estimated_weeks} weeks** "
                        f"(at **{c['effective_weekly_hours']:g} hrs/week**, max {c['max_duration_weeks']} weeks).\n\n"
                        f"Total cost is **{state.estimated_total_cost:g} {c['currency_unit']}** against your effective budget of "
                        f"**{c['effective_budget']:g} {c['currency_unit']}** (remaining: **{c['remaining_budget']:g} {c['currency_unit']}**; "
                        f"annual cap: {c['annual_budget_cap']:g} {c['currency_unit']})."
                    ),
                    "sources": sources,
                }
            pol = self.store.policy
            return {
                "answer": (
                    f"Per Policy Document **{pol.document_id}**:\n"
                    f"- **Rule R1 (Annual Budget Cap):** {pol.annual_budget_cap:g} {pol.currency_unit} max per year.\n"
                    f"- **Rule R2 (Weekly Study Limit):** {pol.min_weekly_hours:g} to {pol.max_weekly_hours:g} hours/week.\n"
                    f"- **Rule R3 (Plan Duration):** {pol.max_duration_weeks} weeks max.\n"
                    f"- **Rule R7 (Zero Budget):** Only 0 {pol.currency_unit} courses if budget is 0.\n"
                    f"- **Rule R9 & R10 (Certification):** {pol.no_guarantee_statement} Certificates require a separate passed assessment."
                ),
                "sources": sources,
            }

        # 13. Roadmap / recommendations / why recommended
        if any(k in q_low for k in ["roadmap", "step by step", "step-by-step", "recommend", "plan", "summary", "explain my"]):
            if not state.final_roadmap:
                return {
                    "answer": (
                        "I haven't built a roadmap in this session yet. Provide your **Employee ID** (e.g. `E2001`), "
                        "**Target Role** (`Data Analyst`, `Business Analyst`, or `Data Steward`), **weekly hours** (2–8), and **budget** (CU)."
                    ),
                    "sources": ["learning_policy.pdf"],
                }
            if not state.recommended_courses:
                return {
                    "answer": f"For Employee {state.employee_id} targeting {state.target_role}, no courses are recommended ({'No skill gaps found' if not state.identified_skill_gaps else 'check constraints/unavailable courses'}).",
                    "sources": ["competency_matrix.xlsx", "courses.csv"],
                }
            state.conversation_context["last_course_ids"] = [c["course_id"] for c in state.recommended_courses[:2]]
            lines = [
                f"Here is your **{state.final_roadmap['type'].title()} Learning Roadmap** for **{state.target_role}** "
                f"(Employee {state.employee_id}):"
            ]
            for c in state.recommended_courses:
                lines.append(
                    f"{c['sequence_order']}. **[{c['course_id']}] {c['title']}** — {c['skill']} (Lvl {c['level']}) | "
                    f"{c['hours']:g}h | {c['cost']:g} CU | Weeks {c['start_week']}–{c['end_week']} | {c['recommendation_reason']}"
                )
            lines.append(
                f"\nTotal: **{state.estimated_total_hours:g} hours**, **{state.estimated_weeks} weeks**, **{state.estimated_total_cost:g} {self.store.policy.currency_unit}**."
            )
            return {"answer": "\n".join(lines), "sources": ["courses.csv", "competency_matrix.xlsx", "learning_policy.pdf"]}

        # 14. How to update skills / what to do next / website help
        if "update" in q_low and "skill" in q_low:
            return {
                "answer": (
                    "To update a skill in your session, open **Employee Profile**, choose the skill and proficiency level (0–3) under "
                    "**Optional: Self-Report / Update a Skill Level**, and click **Update Skill in Session**. "
                    "If it differs from HR records in `employee_skills.csv`, I will ask you to confirm before updating the plan."
                ),
                "sources": ["employee_skills.csv"],
            }
        if any(k in q_low for k in ["how does this website", "how to use", "website work", "what should i do next", "next step"]):
            next_hint = (
                "Your roadmap is ready! Review it on **Learning Roadmap**, validate prerequisites on **Prerequisites**, or click **Agree & Save Plan**."
                if state.final_roadmap
                else "Start by entering your Employee ID, Target Role, weekly hours, and budget on **Employee Profile** (or right here in chat)."
            )
            return {
                "answer": (
                    f"{next_hint}\n\n**Platform Flow:** Employee Profile → Skill Gap Analysis → Course Catalog → "
                    "Prerequisites → Time & Budget Validation → Personalized Learning Roadmap."
                ),
                "sources": ["learning_policy.pdf"],
            }

        # 15. General RAG retrieval with Step 8 grading & rewriting
        graded = self.grader.retrieve_with_grading(user_message, top_k=3)
        if graded["success"]:
            chunks = graded["result"].chunks
            snippet = "\n".join(f"- **[{c.source_file}] {c.section}**: {c.text}" for c in chunks)
            return {
                "answer": f"Based on our corporate learning records and policy:\n{snippet}",
                "sources": list(dict.fromkeys(c.source_file for c in chunks)),
            }

        return {
            "answer": (
                "I could not find verified information in the employee datasets, course catalogue, competency matrix, "
                "or learning policy to answer that question reliably. Ask about your skills, skill gaps, courses, prerequisites, "
                "study time, budget, what-if scenarios, or certification policy."
            ),
            "sources": [],
        }

    def _call_configured_llm(
        self,
        user_message: str,
        state: AgentState,
        context_snippets: List[str],
    ) -> Optional[str]:
        """Optional configurable LLM call (groq | gemini | openai) grounded strictly in backend state & retrieved data."""
        provider = settings.llm_provider
        api_key = settings.llm_api_key
        if not api_key or provider in {"", "none"}:
            return None

        system_prompt = (
            "You are the Employee Learning Assistant for BlueLeaf Demo Solutions. "
            "Answer ONLY using the provided grounded session context, conversation history, and retrieved dataset/policy evidence. "
            "NEVER invent courses, costs, prerequisites, employee records, or policies. "
            "NEVER guarantee certification or promotion (always state 'I cannot guarantee certification or promotion.' if asked). "
            "If information is unavailable, state so clearly."
        )
        history_slice = state.messages[-8:]
        context_block = json.dumps(
            {
                "employee_id": state.employee_id,
                "target_role": state.target_role,
                "current_skills": state.current_skills,
                "completed_courses": state.completed_courses,
                "skill_gaps": state.identified_skill_gaps,
                "active_roadmap": state.final_roadmap,
                "conversation_context": state.conversation_context,
                "recent_history": history_slice,
                "retrieved_evidence": context_snippets,
            },
            default=str,
        )

        try:
            if provider == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.llm_model}:generateContent?key={api_key}"
                payload = {
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {"text": f"{system_prompt}\n\nContext:\n{context_block}\n\nUser Question: {user_message}"}
                            ],
                        }
                    ]
                }
                resp = httpx.post(url, json=payload, timeout=15.0)
                resp.raise_for_status()
                return resp.json()["candidates"][0]["content"]["parts"][0]["text"]

            if provider in {"openai", "groq"}:
                default_base = "https://api.groq.com/openai/v1" if provider == "groq" else "https://api.openai.com/v1"
                base = settings.llm_base_url or default_base
                resp = httpx.post(
                    f"{base.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": settings.llm_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": f"Context:\n{context_block}\n\nQuestion: {user_message}"},
                        ],
                    },
                    timeout=15.0,
                )
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]
        except Exception as exc:
            logger.warning("Configured LLM (%s) call failed (%s); falling back to deterministic mode.", provider, exc)
            return None
        return None

    def _build_suggested_links(self, query: str, state: AgentState) -> List[Dict[str, str]]:
        q_low = query.lower()
        links: List[Dict[str, str]] = []
        if "gap" in q_low or "skill" in q_low:
            links.append({"label": "Open Skill Gap Analysis", "page": "skill-gap"})
        if "course" in q_low or "catalog" in q_low or "cur-" in q_low or "compare" in q_low:
            links.append({"label": "Browse Course Catalog", "page": "courses"})
        if "prereq" in q_low or "order" in q_low or "first" in q_low:
            links.append({"label": "Check Prerequisites", "page": "prerequisites"})
        if "budget" in q_low or "week" in q_low or "hour" in q_low or "time" in q_low:
            links.append({"label": "Review Time & Budget", "page": "constraints"})
        if "roadmap" in q_low or "plan" in q_low or "reduced" in q_low:
            links.append({"label": "Open Learning Roadmap", "page": "roadmap"})
        if "profile" in q_low or "update" in q_low or not state.employee_id:
            links.append({"label": "Employee Profile", "page": "profile"})
        if not links and state.final_roadmap:
            links = [
                {"label": "View Dashboard", "page": "dashboard"},
                {"label": "Open Learning Roadmap", "page": "roadmap"},
            ]
        return links[:3]

    def handle_message(self, session_id: Optional[str], user_message: str) -> Dict[str, Any]:
        """Process a user chat message within session memory and run advisory workflow if inputs changed."""
        msg = (user_message or "").strip()
        if not msg:
            return {"error": "Message cannot be empty."}

        state = self.memory.get_or_create(session_id)
        self.memory.append_message(state, "user", msg)

        extracted = self._extract_updates_from_message(msg, state)
        if extracted["updated"]:
            state = self.workflow.run(state, confirm_conflicts=extracted["confirm_conflicts"])
            self.memory.save_state(state)

        det = self._deterministic_answer(msg, state, extracted)
        answer_text = det["answer"]
        sources = det["sources"]
        llm_used = False
        mode = "deterministic_advisory_engine"

        if settings.llm_provider not in {"", "none"} and settings.llm_api_key and not state.missing_info_questions and not state.conflicts_detected:
            graded = self.grader.retrieve_with_grading(msg, top_k=4)
            evidence = [c.text for c in graded["result"].chunks] if graded["success"] else []
            llm_reply = self._call_configured_llm(msg, state, evidence)
            if llm_reply:
                answer_text = llm_reply
                llm_used = True
                mode = f"llm_{settings.llm_provider}"

        guarded = enforce_response_guardrails(answer_text, user_query=msg, store=self.store)
        final_answer = guarded["text"]

        config_notice = (
            None
            if llm_used
            else "No external LLM API key configured (LLM_PROVIDER=none). Running in dataset-grounded deterministic fallback mode."
        )

        self.memory.append_message(
            state,
            "assistant",
            final_answer,
            metadata={
                "mode": mode,
                "llm_used": llm_used,
                "sources": sources,
                "guardrail_triggered": guarded["guardrail_triggered"],
            },
        )

        return {
            "session_id": state.session_id,
            "reply": final_answer,
            "mode": mode,
            "mode_label": (
                f"LLM ({settings.llm_provider}: {settings.llm_model})"
                if llm_used
                else "Dataset-Grounded Deterministic Fallback (No LLM API key configured)"
            ),
            "config_notice": config_notice,
            "llm_used": llm_used,
            "sources": sources,
            "guardrail_triggered": guarded["guardrail_triggered"],
            "suggested_questions": self._build_suggested_questions(state),
            "suggested_links": self._build_suggested_links(msg, state),
            "state": state.to_dict(),
        }
