# Employee Learning Path Advisory Agent

AI-powered corporate Learning & Development platform that evaluates employee skill gaps against role competency matrices, matches verified catalogue courses, validates course prerequisites, enforces time and budget policies, generates Full and Reduced learning roadmaps, and integrates a session-aware Employee Learning Assistant chatbot.

## Project Structure

```
employee-learning-path/
├── backend/
│   ├── __init__.py
│   ├── config.py             # Environment & policy configuration
│   ├── data_loader.py        # CSV, XLSX, PDF loading, normalization & cross-checks
│   ├── retriever.py          # Step 1: Multi-source chunking & metadata-aware retriever
│   ├── lookup_tools.py       # Step 2: Employee, Course, Skill, Competency, Prereq & Policy tools
│   ├── planning_tools.py     # Step 3: Skill gaps, course matching, topological prereqs, constraints
│   ├── plan_generator.py     # Step 4: Full & Reduced roadmap builder + idempotent SQLite save
│   ├── agent_state.py        # Step 5 & 6: Agent state & missing/conflicting info detection
│   ├── workflow.py           # Step 7: Dynamic conditional routing engine
│   ├── retrieval_grader.py   # Step 8: Retrieval quality grading & bounded query rewriting
│   ├── memory.py             # Step 9: SQLite-backed session conversational memory
│   ├── validators.py         # Step 10: Guardrails & input/policy validators
│   ├── chatbot.py            # Employee Learning Assistant (configurable LLM + deterministic fallback)
│   └── main.py               # FastAPI REST API + SPA static hosting
├── frontend/
│   ├── src/
│   │   ├── components/       # Corporate sidebar layout, status badges, empty states
│   │   ├── dashboard/        # Employee Dashboard with Recharts & workflow trace
│   │   ├── pages/            # Home, Profile Form, Skill Gaps, Courses, Prerequisites, Constraints, Roadmap, Help
│   │   ├── chatbot/          # Floating Employee Learning Assistant widget
│   │   ├── services/api.ts   # Typed REST client
│   │   └── types/api.ts      # TypeScript API contracts
├── data/
│   ├── employee_skills.csv
│   ├── completed_courses.csv
│   ├── courses.csv
│   ├── competency_matrix.xlsx
│   ├── learning_policy.pdf
│   ├── role_descriptions.pdf
│   └── test_scenarios.csv
├── docs/                     # Original uploaded specification PDFs
├── tests/                    # Pytest suite covering all 10 steps & 12 test scenarios
├── requirements.txt
├── .env.example
└── README.md
```

## Mapping of the 10 Mandatory Agent Steps

1. **Retriever** → `backend/retriever.py` (`AdvisoryRetriever`)
2. **Lookup Tools** → `backend/lookup_tools.py` (`employee_lookup_tool`, `course_lookup_tool`, `skill_lookup_tool`, `competency_lookup_tool`, `prerequisite_lookup_tool`, `learning_policy_lookup_tool`)
3. **Planning Tools** → `backend/planning_tools.py` (`identify_skill_gaps`, `match_courses_for_gaps`, `validate_and_order_prerequisites`, `validate_constraints`)
4. **Plan Generation Tool** → `backend/plan_generator.py` (`generate_learning_roadmap`, `save_learning_plan`)
5. **Agent State Management** → `backend/agent_state.py` (`AgentState`)
6. **Missing Information Questions** → `backend/agent_state.py` (`detect_missing_and_conflicting_info`)
7. **Conditional Routing** → `backend/workflow.py` (`AdvisoryWorkflowEngine`)
8. **Retrieval Grading & Rewrite** → `backend/retrieval_grader.py` (`RetrievalGrader`)
9. **Memory** → `backend/memory.py` (`SessionMemoryManager`)
10. **Guardrails & Testing** → `backend/validators.py` & `tests/test_*.py`

## Setup & Execution

### 1. Environment Configuration

Copy `.env.example` to `.env` if you wish to configure an external LLM (`LLM_PROVIDER=groq`, `gemini`, or `openai` and `LLM_API_KEY`). If left unconfigured, the chatbot automatically operates in its clearly labelled **Dataset-Grounded Deterministic Fallback** mode using retrieved datasets and policy rules.

### 2. Backend Setup & Run

```powershell
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```

Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs`.

### 3. Frontend Setup & Run

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser (Vite proxies `/api/*` requests to `http://127.0.0.1:8000`).

For a production build served directly by FastAPI:

```powershell
cd frontend
npm run build
cd ..
uvicorn backend.main:app --port 8000
```

### 4. Running Tests

```powershell
python -m pytest -v
```
