import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, HelpCircle, Loader2, RefreshCw, UserCheck } from "lucide-react";
import { api } from "../services/api";
import type { AgentState, DatasetStatusResponse } from "../types/api";
import type { PageKey } from "../components/Layout";
import { StatusBadge } from "../components/StatusBadge";

interface EmployeeFormPageProps {
  datasetStatus: DatasetStatusResponse | null;
  agentState: AgentState | null;
  onStateUpdated: (state: AgentState) => void;
  onProcessingChange?: (busy: boolean) => void;
  onNavigate: (page: PageKey) => void;
}

export const EmployeeFormPage: React.FC<EmployeeFormPageProps> = ({
  datasetStatus,
  agentState,
  onStateUpdated,
  onProcessingChange,
  onNavigate,
}) => {
  const [employeeId, setEmployeeId] = useState(agentState?.employee_id || "E2001");
  const [employeeName, setEmployeeName] = useState(agentState?.employee_name || "");
  const [targetRole, setTargetRole] = useState(agentState?.target_role || "Business Analyst");
  const [weeklyHours, setWeeklyHours] = useState<string>(
    agentState?.available_weekly_hours !== null && agentState?.available_weekly_hours !== undefined
      ? String(agentState.available_weekly_hours)
      : "6"
  );
  const [budget, setBudget] = useState<string>(
    agentState?.available_budget !== null && agentState?.available_budget !== undefined
      ? String(agentState.available_budget)
      : "600"
  );

  const [recordedSkills, setRecordedSkills] = useState<Record<string, number>>({});
  const [completedCourses, setCompletedCourses] = useState<string[]>([]);
  const [availableSkills, setAvailableSkills] = useState<string[]>([
    "Python",
    "SQL",
    "Excel",
    "Data Visualisation",
    "Statistics",
    "Requirements Gathering",
    "Communication",
    "Data Governance",
  ]);
  const [overrideSkill, setOverrideSkill] = useState("");
  const [overrideLevel, setOverrideLevel] = useState<string>("");
  const [skillUpdateStatus, setSkillUpdateStatus] = useState<string | null>(null);
  const [skillUpdating, setSkillUpdating] = useState(false);

  const [loadingLookup, setLoadingLookup] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [lookupIsNotFound, setLookupIsNotFound] = useState(false);

  useEffect(() => {
    api
      .getCourses()
      .then((res) => {
        if (res.skills?.length) {
          setAvailableSkills(Array.from(new Set([...res.skills, "Data Governance"])));
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    const clean = employeeId.trim().toUpperCase();
    if (!clean) {
      setRecordedSkills({});
      setCompletedCourses([]);
      setLookupError(null);
      setLookupIsNotFound(false);
      return;
    }
    let cancelled = false;
    setLoadingLookup(true);
    setLookupError(null);
    setLookupIsNotFound(false);

    api
      .getEmployee(clean)
      .then((data) => {
        if (!cancelled) {
          setRecordedSkills(data.skills || {});
          setCompletedCourses(data.completed_courses || []);
        }
      })
      .catch((err: Error & { status?: number }) => {
        if (!cancelled) {
          setRecordedSkills({});
          setCompletedCourses([]);
          setLookupIsNotFound(err.status === 404);
          setLookupError(err.message);
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingLookup(false);
      });
    return () => {
      cancelled = true;
    };
  }, [employeeId]);

  const handleSkillUpdate = async (confirmOverride = false, clearOverride = false) => {
    const clean = employeeId.trim().toUpperCase();
    setFormError(null);
    setSkillUpdateStatus(null);
    if (!clean) {
      setFormError("Please enter an Employee ID before updating a skill.");
      return;
    }
    if (!clearOverride) {
      if (!overrideSkill.trim()) {
        setFormError("Please select or enter a skill name to update.");
        return;
      }
      if (overrideLevel === "" || Number(overrideLevel) < 0 || Number(overrideLevel) > 3) {
        setFormError("Please choose a valid proficiency level (0 to 3).");
        return;
      }
    }

    setSkillUpdating(true);
    onProcessingChange?.(true);
    try {
      const res = await api.updateEmployeeSkill(clean, {
        session_id: agentState?.session_id,
        skill: clearOverride ? undefined : overrideSkill.trim(),
        proficiency: clearOverride ? undefined : Number(overrideLevel),
        confirm_override: confirmOverride,
        clear_override: clearOverride,
      });
      onStateUpdated(res.state);
      if (clearOverride) {
        setOverrideSkill("");
        setOverrideLevel("");
      }
      if (res.conflict && res.conflict_detail) {
        setSkillUpdateStatus(res.conflict_detail.message);
      } else if (res.message) {
        setSkillUpdateStatus(res.message);
      }
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : "Failed to update skill.");
    } finally {
      setSkillUpdating(false);
      onProcessingChange?.(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent, confirmConflicts = false) => {
    e.preventDefault();
    setFormError(null);
    setSkillUpdateStatus(null);

    const hoursNum = Number(weeklyHours);
    const budgetNum = Number(budget);
    if (!employeeId.trim()) {
      setFormError("Employee ID is required.");
      return;
    }
    if (weeklyHours === "" || Number.isNaN(hoursNum) || hoursNum < 0) {
      setFormError("Please enter valid non-negative weekly learning hours.");
      return;
    }
    if (budget === "" || Number.isNaN(budgetNum) || budgetNum < 0) {
      setFormError("Please enter a valid non-negative learning budget (enter 0 for free courses only).");
      return;
    }

    const claimedSkills: Record<string, number> = { ...(agentState?.claimed_skills || {}) };
    if (overrideSkill && overrideLevel !== "") {
      claimedSkills[overrideSkill.trim()] = Number(overrideLevel);
    }

    setSubmitting(true);
    onProcessingChange?.(true);
    try {
      const updated = await api.analyzeAdvisory({
        session_id: agentState?.session_id,
        employee_id: employeeId.trim().toUpperCase(),
        employee_name: employeeName.trim() || undefined,
        target_role: targetRole.trim() || undefined,
        weekly_hours: hoursNum,
        budget: budgetNum,
        claimed_skills: Object.keys(claimedSkills).length > 0 ? claimedSkills : undefined,
        confirm_conflicts: confirmConflicts,
      });
      onStateUpdated(updated);
      if (
        updated.missing_info_questions.length === 0 &&
        updated.conflicts_detected.length === 0 &&
        updated.current_workflow_stage === "completed"
      ) {
        onNavigate("dashboard");
      }
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : "Failed to run advisory analysis.");
    } finally {
      setSubmitting(false);
      onProcessingChange?.(false);
    }
  };

  const roles = datasetStatus?.roles || [];
  const knownEmployees = datasetStatus?.employees || [];
  const activeOverrides = agentState?.confirmed_skill_overrides || {};

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-navy-900 text-white">
            <UserCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-navy-900">Employee Advisory Information Form</h2>
            <p className="text-xs text-slate-600">
              Your recorded skills and completed courses are automatically retrieved from corporate datasets.
            </p>
          </div>
        </div>

        <form onSubmit={(e) => handleSubmit(e, false)} className="mt-6 space-y-5">
          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-medium text-slate-700">
                Employee ID <span className="text-rose-600">*</span>
              </label>
              <input
                type="text"
                list="employee-ids-list"
                value={employeeId}
                onChange={(e) => setEmployeeId(e.target.value)}
                placeholder="e.g. E2001"
                className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-200"
              />
              <datalist id="employee-ids-list">
                {knownEmployees.map((eid) => (
                  <option key={eid} value={eid} />
                ))}
              </datalist>
              <p className="mt-1 text-xs text-slate-500">
                {knownEmployees.length > 0
                  ? `Dataset IDs: ${knownEmployees.join(", ")} (or enter another ID to test validation)`
                  : "Waiting for dataset employee list from backend..."}
              </p>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700">Employee Name (Optional)</label>
              <input
                type="text"
                value={employeeName}
                onChange={(e) => setEmployeeName(e.target.value)}
                placeholder="Auto-labeled if left blank"
                className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-200"
              />
              <p className="mt-1 text-xs text-slate-500">Used to personalize your dashboard and saved plan.</p>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700">
                Target Career Role <span className="text-rose-600">*</span>
              </label>
              <select
                value={targetRole}
                onChange={(e) => setTargetRole(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-200"
              >
                <option value="">-- Select Target Role --</option>
                {roles.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-xs text-slate-500">Defined in competency_matrix.xlsx and role_descriptions.pdf.</p>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700">
                  Weekly Hours <span className="text-rose-600">*</span>
                </label>
                <input
                  type="number"
                  step="0.5"
                  value={weeklyHours}
                  onChange={(e) => setWeeklyHours(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-200"
                />
                <p className="mt-1 text-[11px] text-slate-500">Policy: 2–8 hrs/wk (above 8 caps at 8).</p>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700">
                  Budget (CU) <span className="text-rose-600">*</span>
                </label>
                <input
                  type="number"
                  step="10"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-200"
                />
                <p className="mt-1 text-[11px] text-slate-500">Annual cap: 600 CU (0 = free only).</p>
              </div>
            </div>
          </div>

          {/* Dataset Preview Box */}
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-wider text-navy-900">
                Retrieved HR Dataset Profile ({employeeId.trim().toUpperCase() || "—"})
              </p>
              {loadingLookup && <Loader2 className="h-4 w-4 animate-spin text-navy-600" />}
            </div>
            {lookupError ? (
              <p className={`mt-2 text-xs ${lookupIsNotFound ? "text-amber-700" : "text-rose-700 font-medium"}`}>
                {lookupError}
              </p>
            ) : (
              <div className="mt-2 grid gap-3 sm:grid-cols-2">
                <div>
                  <p className="text-xs font-medium text-slate-600">HR Skills (employee_skills.csv)</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {Object.entries(recordedSkills).map(([sk, lvl]) => (
                      <StatusBadge key={sk} variant="blue">
                        {sk}: Level {lvl}
                      </StatusBadge>
                    ))}
                    {Object.keys(recordedSkills).length === 0 && (
                      <span className="text-xs text-slate-500">None recorded</span>
                    )}
                  </div>
                  {Object.keys(activeOverrides).length > 0 && (
                    <div className="mt-2">
                      <p className="text-[11px] font-medium text-amber-800">Session Self-Reported Overrides:</p>
                      <div className="mt-1 flex flex-wrap gap-1.5">
                        {Object.entries(activeOverrides).map(([sk, lvl]) => (
                          <StatusBadge key={sk} variant="amber">
                            {sk}: Level {lvl} (Confirmed Override)
                          </StatusBadge>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
                <div>
                  <p className="text-xs font-medium text-slate-600">Completed Courses (completed_courses.csv)</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {completedCourses.map((cid) => (
                      <StatusBadge key={cid} variant="emerald">
                        {cid}
                      </StatusBadge>
                    ))}
                    {completedCourses.length === 0 && (
                      <span className="text-xs text-slate-500">None recorded</span>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Self-Reported Skill Update (Phase 4) */}
          <div className="rounded-lg border border-slate-200 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-xs font-semibold text-navy-900">
                  Optional: Self-Report / Update a Skill Level (Session Only)
                </p>
                <p className="mt-0.5 text-xs text-slate-500">
                  Original HR records are preserved. If your stated level differs from HR records, confirmation is requested.
                </p>
              </div>
              {Object.keys(activeOverrides).length > 0 && (
                <button
                  type="button"
                  onClick={() => handleSkillUpdate(false, true)}
                  disabled={skillUpdating}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <RefreshCw className="h-3 w-3" />
                  Reset to HR Records
                </button>
              )}
            </div>

            <div className="mt-3 grid gap-3 sm:grid-cols-3">
              <select
                value={overrideSkill}
                onChange={(e) => setOverrideSkill(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
              >
                <option value="">-- Select Skill --</option>
                {availableSkills.map((sk) => (
                  <option key={sk} value={sk}>
                    {sk}
                  </option>
                ))}
              </select>
              <select
                value={overrideLevel}
                onChange={(e) => setOverrideLevel(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
              >
                <option value="">-- Select Proficiency --</option>
                <option value="0">Level 0 – No skill</option>
                <option value="1">Level 1 – Beginner</option>
                <option value="2">Level 2 – Intermediate</option>
                <option value="3">Level 3 – Advanced</option>
              </select>
              <button
                type="button"
                onClick={() => handleSkillUpdate(false, false)}
                disabled={skillUpdating}
                className="rounded-lg border border-navy-300 bg-navy-50 px-3 py-1.5 text-xs font-semibold text-navy-900 hover:bg-navy-100 disabled:opacity-50"
              >
                {skillUpdating ? "Validating..." : "Update Skill in Session"}
              </button>
            </div>
            {skillUpdateStatus && (
              <p className="mt-2 text-xs font-medium text-navy-800">{skillUpdateStatus}</p>
            )}
          </div>

          {formError && (
            <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{formError}</span>
            </div>
          )}

          {/* Missing Information Questions from Step 6 */}
          {agentState?.missing_info_questions && agentState.missing_info_questions.length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
              <div className="flex items-center gap-2 font-semibold">
                <HelpCircle className="h-4 w-4" />
                Additional Information Needed Before Planning
              </div>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs">
                {agentState.missing_info_questions.map((q) => (
                  <li key={q.field}>{q.question}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Conflict Confirmation Gate (Scenario T12 & Phase 4) */}
          {agentState?.conflicts_detected && agentState.conflicts_detected.length > 0 && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
              <div className="flex items-center gap-2 font-semibold">
                <AlertTriangle className="h-4 w-4 text-amber-700" />
                Conflicting Skill Record Detected
              </div>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs">
                {agentState.conflicts_detected.map((c) => (
                  <li key={c.skill}>{c.message}</li>
                ))}
              </ul>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => handleSkillUpdate(true, false)}
                  className="rounded-md bg-navy-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-navy-700"
                >
                  Confirm My Stated Level
                </button>
                <button
                  type="button"
                  onClick={() => handleSkillUpdate(false, true)}
                  className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Keep HR Dataset Record
                </button>
              </div>
            </div>
          )}

          <div className="flex items-center justify-end gap-3 pt-2">
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-lg bg-navy-800 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-700 disabled:opacity-60"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Running 10-Step Advisory Agent...
                </>
              ) : (
                <>
                  <CheckCircle2 className="h-4 w-4" />
                  Analyze &amp; Generate Learning Plan
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
