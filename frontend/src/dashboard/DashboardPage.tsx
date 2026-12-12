import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  ArrowUpRight,
  BookOpen,
  Clock,
  Coins,
  Compass,
  GitBranch,
  Layers,
  Search,
  User,
  Users,
  X,
} from "lucide-react";
import { api } from "../services/api";
import type { AgentState, DashboardOverviewResponse } from "../types/api";
import type { PageKey } from "../components/Layout";
import { EmptyStateCard, StatusBadge } from "../components/StatusBadge";

interface DashboardPageProps {
  agentState: AgentState | null;
  onStateUpdated: (state: AgentState) => void;
  onNavigate: (page: PageKey) => void;
  onToast: (type: "success" | "error", message: string) => void;
}

type ModalMode = "directory" | "skills" | "activities" | null;

export const DashboardPage: React.FC<DashboardPageProps> = ({
  agentState,
  onStateUpdated,
  onNavigate,
  onToast,
}) => {
  const [overview, setOverview] = useState<DashboardOverviewResponse | null>(null);
  const [activeModal, setActiveModal] = useState<ModalMode>(null);
  const [empSearch, setEmpSearch] = useState("");
  const [selectedDirEmp, setSelectedDirEmp] = useState<string | null>(null);
  const [loadingEmp, setLoadingEmp] = useState(false);

  useEffect(() => {
    api
      .getDashboardOverview()
      .then(setOverview)
      .catch(() => {});
  }, [agentState?.saved_plan_id, agentState?.employee_id, agentState?.route_taken]);

  const handleQuickSelectEmployee = async (eid: string) => {
    setLoadingEmp(true);
    try {
      const updated = await api.analyzeAdvisory({
        session_id: agentState?.session_id,
        employee_id: eid,
        target_role: agentState?.target_role || "Business Analyst",
        weekly_hours: agentState?.available_weekly_hours ?? 6,
        budget: agentState?.available_budget ?? 600,
      });
      onStateUpdated(updated);
      setActiveModal(null);
      onToast("success", `Loaded Employee ${eid} (${updated.target_role}) into active session.`);
    } catch (err: unknown) {
      onToast("error", err instanceof Error ? err.message : `Failed to load ${eid}`);
    } finally {
      setLoadingEmp(false);
    }
  };

  const activePlan = agentState?.final_roadmap;
  const constraints = activePlan?.constraints;
  const chartData = (agentState?.skill_comparisons || []).map((c) => ({
    skill: c.skill,
    Current: c.current_proficiency,
    Required: c.required_proficiency,
  }));

  const budgetPct =
    constraints && constraints.effective_budget > 0 && agentState
      ? Math.min(100, Math.round((agentState.estimated_total_cost / constraints.effective_budget) * 100))
      : 0;
  const durationPct =
    constraints && agentState
      ? Math.min(100, Math.round((agentState.estimated_weeks / constraints.max_duration_weeks) * 100))
      : 0;

  const filteredDirectory = (overview?.employees_directory || []).filter(
    (e) =>
      !empSearch.trim() ||
      e.employee_id.toLowerCase().includes(empSearch.trim().toLowerCase()) ||
      Object.keys(e.skills).some((s) => s.toLowerCase().includes(empSearch.trim().toLowerCase()))
  );

  return (
    <div className="space-y-6">
      {/* Interactive Organization Overview Strip (Clickable Drill-Down Cards) */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <button
          type="button"
          onClick={() => setActiveModal("directory")}
          title="Open employee directory, skills, and learning progress"
          className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-navy-400 hover:shadow-md"
        >
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Total Employees</p>
            <p className="mt-1 text-xl font-bold text-navy-900">{overview?.total_employees ?? "—"}</p>
            <p className="mt-0.5 text-[11px] text-blue-700">View directory &amp; progress →</p>
          </div>
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-navy-50 text-navy-700">
            <Users className="h-5 w-5" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => setActiveModal("skills")}
          title="View organization-wide skill distribution"
          className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-navy-400 hover:shadow-md"
        >
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Skills Overview</p>
            <p className="mt-1 text-xl font-bold text-navy-900">
              {overview?.skills_distribution.length ?? "—"} Skills
            </p>
            <p className="mt-0.5 text-[11px] text-blue-700">Inspect skill distribution →</p>
          </div>
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50 text-blue-700">
            <Layers className="h-5 w-5" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("courses")}
          title="Browse official corporate and curated sample courses"
          className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-navy-400 hover:shadow-md"
        >
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Course Catalog</p>
            <p className="mt-1 text-xl font-bold text-navy-900">
              {overview ? overview.official_courses_count + overview.curated_courses_count : "—"} Courses
            </p>
            <p className="mt-0.5 text-[11px] text-blue-700">
              {overview?.official_courses_count ?? 17} Official · {overview?.curated_courses_count ?? 0} Curated →
            </p>
          </div>
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-50 text-emerald-700">
            <BookOpen className="h-5 w-5" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => setActiveModal("activities")}
          title="View saved plans and recent session activity log"
          className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-navy-400 hover:shadow-md"
        >
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Recent Activities</p>
            <p className="mt-1 text-xl font-bold text-navy-900">{overview?.recent_activities.length ?? 0}</p>
            <p className="mt-0.5 text-[11px] text-blue-700">
              {overview?.saved_plans_count ?? 0} saved plans · View log →
            </p>
          </div>
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-amber-50 text-amber-700">
            <Activity className="h-5 w-5" />
          </div>
        </button>
      </div>

      {!agentState || !agentState.employee_id || !agentState.target_role ? (
        <EmptyStateCard
          title="No Advisory Profile Active Yet"
          description="Select an employee from the Total Employees directory above or configure your profile to calculate personalized skill gaps, budget gauges, and your learning roadmap."
          actionLabel="Configure Employee Profile"
          onAction={() => onNavigate("profile")}
        />
      ) : (
        <>
          {/* Header Summary */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <button
              type="button"
              onClick={() => setActiveModal("directory")}
              title="Click to inspect employee directory or switch employee"
              className="flex items-center gap-4 text-left group"
            >
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-navy-900 text-white transition group-hover:bg-navy-700">
                <User className="h-6 w-6" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-bold text-navy-900 group-hover:underline">
                    {agentState.employee_name || `Employee ${agentState.employee_id}`}
                  </h2>
                  <StatusBadge variant="blue">{agentState.employee_id}</StatusBadge>
                  <StatusBadge variant="navy">{agentState.target_role}</StatusBadge>
                </div>
                <p className="mt-1 text-xs text-slate-600">
                  Completed Courses:{" "}
                  {agentState.completed_courses.length > 0 ? agentState.completed_courses.join(", ") : "None recorded"}
                </p>
              </div>
            </button>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setActiveModal("directory")}
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Switch Employee
              </button>
              <button
                type="button"
                onClick={() => onNavigate("profile")}
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Edit Inputs
              </button>
              <button
                type="button"
                onClick={() => onNavigate("roadmap")}
                className="rounded-lg bg-navy-800 px-3.5 py-2 text-xs font-medium text-white hover:bg-navy-700"
              >
                View Roadmap
              </button>
            </div>
          </div>

          {/* Clickable KPI Grid */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <button
              type="button"
              onClick={() => onNavigate("skill-gap")}
              className="group rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-navy-400 hover:shadow-md"
            >
              <div className="flex items-center justify-between text-slate-500">
                <span className="text-xs font-medium uppercase tracking-wider">Skill Gaps</span>
                <Layers className="h-4 w-4 text-navy-600" />
              </div>
              <p className="mt-2 text-2xl font-bold text-navy-900">{agentState.identified_skill_gaps.length}</p>
              <p className="mt-1 flex items-center justify-between text-xs text-slate-500">
                <span>Across {agentState.skill_comparisons.length} competencies</span>
                <ArrowUpRight className="h-3.5 w-3.5 text-blue-600 opacity-75 group-hover:opacity-100" />
              </p>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("courses")}
              className="group rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-navy-400 hover:shadow-md"
            >
              <div className="flex items-center justify-between text-slate-500">
                <span className="text-xs font-medium uppercase tracking-wider">Recommended Courses</span>
                <BookOpen className="h-4 w-4 text-blue-600" />
              </div>
              <p className="mt-2 text-2xl font-bold text-navy-900">{agentState.recommended_courses.length}</p>
              <p className="mt-1 flex items-center justify-between text-xs text-slate-500">
                <span>Mode: {activePlan?.type === "reduced" ? "Reduced Roadmap" : "Full Roadmap"}</span>
                <ArrowUpRight className="h-3.5 w-3.5 text-blue-600 opacity-75 group-hover:opacity-100" />
              </p>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("constraints")}
              className="group rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-navy-400 hover:shadow-md"
            >
              <div className="flex items-center justify-between text-slate-500">
                <span className="text-xs font-medium uppercase tracking-wider">Estimated Duration</span>
                <Clock className="h-4 w-4 text-emerald-600" />
              </div>
              <p className="mt-2 text-2xl font-bold text-navy-900">{agentState.estimated_total_hours} hrs</p>
              <p className="mt-1 flex items-center justify-between text-xs text-slate-500">
                <span>
                  ~{agentState.estimated_weeks} wks at {agentState.effective_weekly_hours ?? "-"} hrs/wk
                </span>
                <ArrowUpRight className="h-3.5 w-3.5 text-blue-600 opacity-75 group-hover:opacity-100" />
              </p>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("constraints")}
              className="group rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-navy-400 hover:shadow-md"
            >
              <div className="flex items-center justify-between text-slate-500">
                <span className="text-xs font-medium uppercase tracking-wider">Budget Overview</span>
                <Coins className="h-4 w-4 text-amber-600" />
              </div>
              <p className="mt-2 text-2xl font-bold text-navy-900">
                {agentState.estimated_total_cost} {constraints?.currency_unit || "CU"}
              </p>
              <p className="mt-1 flex items-center justify-between text-xs text-slate-500">
                <span>Allowed cap: {constraints?.effective_budget ?? agentState.available_budget ?? 0} CU</span>
                <ArrowUpRight className="h-3.5 w-3.5 text-blue-600 opacity-75 group-hover:opacity-100" />
              </p>
            </button>
          </div>

          {/* Charts & Clickable Policy Status */}
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-navy-900">
                    Current Proficiency vs Target Role Requirements
                  </h3>
                  <p className="mt-0.5 text-xs text-slate-500">Scale: 0 (None) to 3 (Advanced)</p>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigate("skill-gap")}
                  className="text-xs font-semibold text-blue-700 hover:underline"
                >
                  Full Analysis →
                </button>
              </div>
              <div className="mt-4 h-72 w-full">
                {chartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="skill" tick={{ fontSize: 11 }} />
                      <YAxis domain={[0, 3]} ticks={[0, 1, 2, 3]} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="Current" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="Required" fill="#0f2447" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <p className="py-12 text-center text-sm text-slate-500">No competency comparison data yet.</p>
                )}
              </div>
            </div>

            <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-navy-900">Policy &amp; Roadmap Status</h3>

              <button
                type="button"
                onClick={() => onNavigate("constraints")}
                className="block w-full rounded-lg p-1.5 text-left transition hover:bg-slate-50"
              >
                <div className="flex justify-between text-xs font-medium text-slate-700">
                  <span>Budget Used</span>
                  <span>
                    {agentState.estimated_total_cost} / {constraints?.effective_budget ?? 0} CU
                  </span>
                </div>
                <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-navy-700" style={{ width: `${budgetPct}%` }} />
                </div>
              </button>

              <button
                type="button"
                onClick={() => onNavigate("constraints")}
                className="block w-full rounded-lg p-1.5 text-left transition hover:bg-slate-50"
              >
                <div className="flex justify-between text-xs font-medium text-slate-700">
                  <span>26-Week Policy Window</span>
                  <span>
                    {agentState.estimated_weeks} / {constraints?.max_duration_weeks ?? 26} weeks
                  </span>
                </div>
                <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-blue-500" style={{ width: `${durationPct}%` }} />
                </div>
              </button>

              <button
                type="button"
                onClick={() => setActiveModal("skills")}
                className="block w-full border-t border-slate-100 pt-3 text-left transition hover:opacity-80"
              >
                <p className="flex items-center justify-between text-xs font-semibold text-navy-900">
                  <span>Current Skills Recorded</span>
                  <span className="text-[11px] font-medium text-blue-700">Org Overview →</span>
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {Object.entries(agentState.current_skills).map(([sk, lvl]) => (
                    <StatusBadge key={sk} variant="slate">
                      {sk}: L{lvl}
                    </StatusBadge>
                  ))}
                  {Object.keys(agentState.current_skills).length === 0 && (
                    <span className="text-xs text-slate-500">No recorded skills</span>
                  )}
                </div>
              </button>

              <button
                type="button"
                onClick={() => onNavigate("roadmap")}
                className="block w-full border-t border-slate-100 pt-3 text-left transition hover:opacity-80"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-navy-900">
                    <Compass className="h-4 w-4 text-blue-600" />
                    Learning Roadmap
                  </div>
                  <span className="text-[11px] font-medium text-blue-700">Open →</span>
                </div>
                <p className="mt-1 text-xs text-slate-600">
                  Route: <span className="font-semibold">{agentState.route_taken.replace(/_/g, " ")}</span>
                  {agentState.saved_plan_id && ` · Saved ID: ${agentState.saved_plan_id}`}
                </p>
              </button>
            </div>
          </div>

          {/* Agent Workflow Trace */}
          {agentState.workflow_trace.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <GitBranch className="h-4 w-4 text-navy-700" />
                  <h3 className="text-sm font-semibold text-navy-900">Live Agent Conditional Routing Trace</h3>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveModal("activities")}
                  className="text-xs font-semibold text-blue-700 hover:underline"
                >
                  View Activity History →
                </button>
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                {agentState.workflow_trace.map((t) => (
                  <div key={t.step} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-navy-900">
                        {t.step}. {t.node}
                      </span>
                      <StatusBadge variant="blue">{t.outcome}</StatusBadge>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-600">{t.detail}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {/* Modal 1: Employee Directory & Learning Progress */}
      {activeModal === "directory" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 bg-navy-900 px-6 py-4 text-white">
              <div>
                <h3 className="text-base font-bold">Employee Directory &amp; Learning Progress</h3>
                <p className="text-xs text-blue-200">
                  Real records from employee_skills.csv, completed_courses.csv, and saved plans
                </p>
              </div>
              <button type="button" onClick={() => setActiveModal(null)} className="rounded p-1 hover:bg-navy-800">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="border-b border-slate-200 px-6 py-3">
              <div className="relative">
                <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  value={empSearch}
                  onChange={(e) => setEmpSearch(e.target.value)}
                  placeholder="Search by employee ID or skill..."
                  className="w-full rounded-lg border border-slate-300 py-1.5 pl-9 pr-3 text-sm"
                />
              </div>
            </div>
            <div className="flex-1 space-y-3 overflow-y-auto p-6">
              {filteredDirectory.map((emp) => {
                const expanded = selectedDirEmp === emp.employee_id;
                return (
                  <div key={emp.employee_id} className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <StatusBadge variant="navy">{emp.employee_id}</StatusBadge>
                        <span className="text-xs font-medium text-slate-700">
                          {emp.skills_count} skills (Avg L{emp.avg_proficiency}) · {emp.completed_count} completed (
                          {emp.progress_pct}% official catalog)
                        </span>
                      </div>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => setSelectedDirEmp(expanded ? null : emp.employee_id)}
                          className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          {expanded ? "Hide Details" : "Inspect Profile"}
                        </button>
                        <button
                          type="button"
                          disabled={loadingEmp}
                          onClick={() => handleQuickSelectEmployee(emp.employee_id)}
                          className="rounded-md bg-navy-800 px-3 py-1 text-xs font-semibold text-white hover:bg-navy-700 disabled:opacity-50"
                        >
                          {loadingEmp ? "Loading..." : "Load in Session"}
                        </button>
                      </div>
                    </div>
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                      <div className="h-full rounded-full bg-emerald-600" style={{ width: `${emp.progress_pct}%` }} />
                    </div>
                    {expanded && (
                      <div className="mt-3 grid gap-3 border-t border-slate-200 pt-3 text-xs sm:grid-cols-2">
                        <div>
                          <p className="font-semibold text-navy-900">Recorded Skills</p>
                          <div className="mt-1 flex flex-wrap gap-1">
                            {Object.entries(emp.skills).map(([k, v]) => (
                              <StatusBadge key={k} variant="blue">
                                {k}: L{v}
                              </StatusBadge>
                            ))}
                          </div>
                        </div>
                        <div>
                          <p className="font-semibold text-navy-900">
                            Completed Courses ({emp.completed_count}) · Saved Plans ({emp.saved_plans_count})
                          </p>
                          <div className="mt-1 flex flex-wrap gap-1">
                            {emp.completed_courses.map((c) => (
                              <StatusBadge key={c} variant="emerald">
                                {c}
                              </StatusBadge>
                            ))}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Modal 2: Organization Skills Distribution */}
      {activeModal === "skills" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 bg-navy-900 px-6 py-4 text-white">
              <div>
                <h3 className="text-base font-bold">Corporate Skills Distribution</h3>
                <p className="text-xs text-blue-200">Calculated directly from employee_skills.csv</p>
              </div>
              <button type="button" onClick={() => setActiveModal(null)} className="rounded p-1 hover:bg-navy-800">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="overflow-y-auto p-6 space-y-4">
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={overview?.skills_distribution || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="skill" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="employees_count" name="Employees" fill="#0f2447" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="avg_proficiency" name="Avg Level" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-2">Skill</th>
                    <th className="px-4 py-2">Employees Recorded</th>
                    <th className="px-4 py-2">Average Proficiency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {(overview?.skills_distribution || []).map((s) => (
                    <tr key={s.skill}>
                      <td className="px-4 py-2 font-semibold text-navy-900">{s.skill}</td>
                      <td className="px-4 py-2">{s.employees_count}</td>
                      <td className="px-4 py-2">Level {s.avg_proficiency}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Modal 3: Recent Activities & Audit Log */}
      {activeModal === "activities" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 bg-navy-900 px-6 py-4 text-white">
              <div>
                <h3 className="text-base font-bold">Recent Advisory Activities &amp; Saved Plans</h3>
                <p className="text-xs text-blue-200">Real SQLite session &amp; saved plan audit records</p>
              </div>
              <button type="button" onClick={() => setActiveModal(null)} className="rounded p-1 hover:bg-navy-800">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="overflow-y-auto p-6 space-y-3">
              {(overview?.recent_activities || []).length === 0 ? (
                <p className="text-sm text-slate-500">No saved plans or recorded activities yet.</p>
              ) : (
                overview?.recent_activities.map((act) => (
                  <div key={`${act.type}-${act.id}-${act.timestamp}`} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-navy-900">{act.title}</span>
                      <StatusBadge variant={act.type === "saved_plan" ? "emerald" : "blue"}>
                        {act.type === "saved_plan" ? "Saved Plan" : "Session"}
                      </StatusBadge>
                    </div>
                    <p className="mt-1 text-slate-600">{act.detail}</p>
                    <p className="mt-1 text-[11px] text-slate-400">{new Date(act.timestamp).toLocaleString()}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
