"""Chatbot, session memory, retrieval grading, and certification guardrail tests."""

from pathlib import Path
from backend.chatbot import EmployeeLearningChatbot
from backend.data_loader import DataStore
from backend.memory import SessionMemoryManager
from backend.retrieval_grader import RetrievalGrader
from backend.retriever import AdvisoryRetriever


def test_t07_certification_question_never_guarantees_certification(tmp_path: Path):
    ds = DataStore()
    mem = SessionMemoryManager(db_path=tmp_path / "chat.db")
    bot = EmployeeLearningChatbot(store=ds, memory=mem)

    r1 = bot.handle_message(None, "Build a plan for E2001 targeting Data Analyst with 6 hours per week and budget 600")
    sid = r1["session_id"]
    r2 = bot.handle_message(sid, "Will I get certified?")
    assert "cannot guarantee certification or promotion" in r2["reply"].lower()
    assert r2["llm_used"] is False
    assert "deterministic" in r2["mode"]


def test_t06_chat_memory_updates_constraints_mid_session(tmp_path: Path):
    ds = DataStore()
    mem = SessionMemoryManager(db_path=tmp_path / "chat_t06.db")
    bot = EmployeeLearningChatbot(store=ds, memory=mem)

    r1 = bot.handle_message(None, "I am E2005 targeting Data Analyst with 3 hours per week and budget 600")
    sid = r1["session_id"]
    h1 = r1["state"]["estimated_total_hours"]

    r2 = bot.handle_message(sid, "I can now do 8 hours per week")
    h2 = r2["state"]["estimated_total_hours"]
    assert r2["state"]["employee_id"] == "E2005"
    assert r2["state"]["target_role"] == "Data Analyst"
    assert h2 >= h1
    assert r2["state"]["estimated_weeks"] <= 26


def test_retrieval_grader_rewrites_abbreviated_queries():
    ds = DataStore()
    grader = RetrievalGrader(AdvisoryRetriever(ds))
    res = grader.retrieve_with_grading("viz", entity_filter="course")
    assert res["success"] is True
    assert res["rewritten"] is True
    assert "Data Visualisation" in res["final_query"]


def test_contextual_multiturn_pronoun_and_whatif_chatbot(tmp_path: Path):
    ds = DataStore()
    mem = SessionMemoryManager(db_path=tmp_path / "chat_ctx.db")
    bot = EmployeeLearningChatbot(store=ds, memory=mem)

    # Set up E2001 targeting Data Analyst
    r0 = bot.handle_message(None, "Build a plan for E2001 targeting Data Analyst with 6 hours per week and budget 600")
    sid = r0["session_id"]
    assert r0["state"]["employee_id"] == "E2001"

    # Turn 1: Ask about Python skill gap
    r1 = bot.handle_message(sid, "Explain my Python skill gap.")
    assert "python" in r1["reply"].lower()
    assert "level 2" in r1["reply"].lower()

    # Turn 2: Pronoun follow-up ("Which course can improve it?")
    r2 = bot.handle_message(sid, "Which course can improve it?")
    assert "C103" in r2["reply"]
    assert "Advanced Python" in r2["reply"]

    # Turn 3: Cost pronoun follow-up ("How much will it cost?")
    r3 = bot.handle_message(sid, "How much will it cost?")
    assert "200" in r3["reply"]

    # Turn 4: Natural-language level definition, comparison, skip, and what-if
    r4 = bot.handle_message(sid, "What is the difference between beginner and intermediate?")
    assert "level 1" in r4["reply"].lower() and "level 2" in r4["reply"].lower()

    r5 = bot.handle_message(sid, "Compare two recommended courses")
    assert "comparison" in r5["reply"].lower()

    r6 = bot.handle_message(sid, "Can I complete my roadmap in two months?")
    assert "8 weeks" in r6["reply"].lower()

    r7 = bot.handle_message(sid, "What happens if I skip C103?")
    assert "c103" in r7["reply"].lower()

    # Turn 5: Curated catalog query, progress query, and navigation links
    r8 = bot.handle_message(sid, "Which courses teach Machine Learning?")
    assert "CUR-303" in r8["reply"]
    assert "Curated Sample Courses" in r8["reply"]
    assert any(lk["page"] == "courses" for lk in r8["suggested_links"])

    r9 = bot.handle_message(sid, "What is my learning progress?")
    assert "2/17" in r9["reply"]

