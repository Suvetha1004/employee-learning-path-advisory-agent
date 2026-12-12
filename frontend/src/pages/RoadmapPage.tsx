import React, { useEffect, useState } from "react";
import { BookmarkCheck, CheckCircle2, Compass, Layers, Loader2, Trash2, XCircle } from "lucide-react";
import { api } from "../services/api";
import type { AgentState, SavedPlanRecord } from "../types/api";
import type { PageKey } from "../components/Layout";
import { EmptyStateCard, StatusBadge } from "../components/StatusBadge";

interface RoadmapPageProps {
  agentState: AgentState | null;
  onStateUpdated: (state: AgentState) => void;
  onNavigate: (page: PageKey) => void;
  onToast?: (type: "success" | "error", message: string) => void;
}

export const RoadmapPage: React.FC<RoadmapPageProps> = ({
  agentState,
  onStateUpdated,
  onNavigate,
  onToast,
}) => {
  const [selectedTab, setSelectedTab] = useState<"active" | "full" | "reduced">("active");
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [savedPlans, setSavedPlans] = useState<SavedPlanRecord[]>([]);
  const [confirmRemoveId, setConfirmRemoveId] = useState<string | null>(null);
  const [removing, setRemoving] = useState(false);

  useEffect(() => {
    api
      .getSavedRoadmaps(agentState?.employee_id || undefined)
      .then((res) => setSavedPlans(res.plans))
      .catch(() => {});
  }, [agentState?.employee_id, agentState?.saved_plan_id]);

  if (!agentState || !agentState.employee_id || !agentState.target_role || !agentState.final_roadmap) {
    return (
      <EmptyStateCard
        title="No Personalized Roadmap Generated Yet"
        description="Complete the Employee Profile form to generate both your Full Learning Roadmap and (if constraints are tight) your Reduced Learning Roadmap."
        actionLabel="Create Learning Roadmap"
        onAction={() => onNavigate("profile")}
      />
    );
  }

  const fullPlan = agentState.full_roadmap;
  const reducedPlan = agentState.reduced_roadmap;
  const displayedPlan =
    selectedTab === "full" && fullPlan
      ? fullPlan
      : selectedTab === "reduced" && reducedPlan
      ? reducedPlan
      : agentState.final_roadmap;

  const customAddedSet = new Set(agentState.custom_added_courses || []);

  const handleSave = async () => {
    if (!agentState.employee_id || !agentState.target_role) return;
    setSaving(true);
    setSaveMessage(null);
    try {
      const res = await api.saveRoadmap({
        session_id: agentState.session_id,
        employee_id: agentState.employee_id,
        target_role: agentState.target_role,
        weekly_hours: agentState.available_weekly_hours ?? 6,
        budget: agentState.available_budget ?? 600,
        plan_type: displayedPlan.type,
        skill_overrides: agentState.confirmed_skill_overrides,
      });
      setSaveMessage(res.message);
      onToast?.("success", res.message);
      onStateUpdated({ ...agentState, saved_plan_id: res.plan_id });
      const list = await api.getSavedRoadmaps(agentState.employee_id);
      setSavedPlans(list.plans);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to save roadmap.";
      setSaveMessage(msg);
      onToast?.("error", msg);
    } finally {
      setSaving(false);
    }
  };

  const handleConfirmRemove = async () => {
    if (!confirmRemoveId) return;
    setRemoving(true);
    try {
      const res = await api.removeCourseFromRoadmap(agentState.session_id, confirmRemoveId);
      onStateUpdated(res.state);
      onToast?.("success", res.message);
      setConfirmRemoveId(null);
    } catch (err: unknown) {
      onToast?.("error", err instanceof Error ? err.message : "Failed to remove course.");
    } finally {
      setRemoving(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div>
          <div className="flex items-center gap-2">
            <Compass className="h-5 w-5 text-navy-700" />
            <h2 className="text-lg font-bold text-navy-900">
              Personalized Learning Roadmap ({agentState.employee_id} → {agentState.target_role})
            </h2>
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Chronological sequence validated for prerequisites, study hours, and annual budget policy.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onNavigate("courses")}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-navy-800 hover:bg-slate-50"
          >
            + Browse &amp; Add Courses
          </button>
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1">
            <button
              type="button"
              onClick={() => setSelectedTab("active")}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                selectedTab === "active" ? "bg-navy-900 text-white" : "text-slate-600"
              }`}
            >
              Active ({agentState.final_roadmap.total_courses})
            </button>
            {fullPlan && (
              <button
                type="button"
                onClick={() => setSelectedTab("full")}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                  selectedTab === "full" ? "bg-navy-900 text-white" : "text-slate-600"
                }`}
              >
                Full ({fullPlan.total_courses})
              </button>
            )}
            {reducedPlan && (
              <button
                type="button"
                onClick={() => setSelectedTab("reduced")}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                  selectedTab === "reduced" ? "bg-navy-900 text-white" : "text-slate-600"
                }`}
              >
                Reduced ({reducedPlan.total_courses})
              </button>
            )}
          </div>

          <button
            type="button"
            onClick={handleSave}
            disabled={saving || displayedPlan.total_courses === 0}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-emerald-600 disabled:opacity-50"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <BookmarkCheck className="h-3.5 w-3.5" />}
            Agree &amp; Save Plan
          </button>
        </div>
      </div>

      {saveMessage && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-800">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{saveMessage}</span>
        </div>
      )}

      {displayedPlan.reason && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <strong>Reduced Roadmap Rationale:</strong> {displayedPlan.reason}
        </div>
      )}

      {/* Summary Bar */}
      <div className="grid gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-slate-500">Plan Mode</p>
          <p className="mt-1 text-lg font-bold capitalize text-navy-900">{displayedPlan.type} Roadmap</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-slate-500">Courses Scheduled</p>
          <p className="mt-1 text-lg font-bold text-navy-900">{displayedPlan.total_courses}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-slate-500">Total Learning Time</p>
          <p className="mt-1 text-lg font-bold text-navy-900">
            {displayedPlan.total_hours} hrs (~{displayedPlan.estimated_weeks} wks)
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-slate-500">Estimated Total Cost</p>
          <p className="mt-1 text-lg font-bold text-navy-900">
            {displayedPlan.total_cost} {displayedPlan.constraints.currency_unit}
          </p>
        </div>
      </div>

      {/* Chronological Timeline */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-navy-900">
          <Layers className="h-4 w-4 text-blue-600" />
          Chronological Learning Schedule
        </h3>

        {displayedPlan.courses.length === 0 ? (
          <p className="mt-4 text-sm text-slate-600">
            No courses scheduled (
            {agentState.identified_skill_gaps.length === 0
              ? "All role competencies already met."
              : "No courses fit current constraints."}
            ).
          </p>
        ) : (
          <div className="mt-5 space-y-4">
            {displayedPlan.courses.map((c) => {
              const isCustom = c.is_custom_added || customAddedSet.has(c.course_id);
              return (
                <div
                  key={c.course_id}
                  className="relative rounded-xl border border-slate-200 bg-slate-50/70 p-4 transition hover:border-navy-300"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge variant="navy">Step {c.sequence_order}</StatusBadge>
                        <StatusBadge variant="blue">{c.phase}</StatusBadge>
                        <StatusBadge variant="slate">
                          Weeks {c.start_week}–{c.end_week}
                        </StatusBadge>
                        {c.is_official === false ? (
                          <StatusBadge variant="amber">Curated Sample</StatusBadge>
                        ) : (
                          <StatusBadge variant="emerald">Official Catalogue</StatusBadge>
                        )}
                        {isCustom && <StatusBadge variant="blue">Added by You</StatusBadge>}
                      </div>
                      <h4 className="mt-2 text-base font-bold text-navy-900">
                        {c.course_id} – {c.title}
                      </h4>
                    </div>
                    <div className="flex items-center gap-3 text-right text-xs">
                      <div>
                        <p className="font-semibold text-navy-900">{c.hours} hours</p>
                        <p className="font-medium text-slate-600">
                          {c.cost === 0 ? "Free (0 CU)" : `${c.cost} CU`}
                        </p>
                      </div>
                      {isCustom && selectedTab === "active" && (
                        <button
                          type="button"
                          onClick={() => setConfirmRemoveId(c.course_id)}
                          title="Remove added course from roadmap"
                          className="rounded-lg border border-rose-200 bg-rose-50 p-1.5 text-rose-700 hover:bg-rose-100"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="mt-3 grid gap-2 text-xs text-slate-700 sm:grid-cols-3">
                    <p>
                      <strong>Skill Covered:</strong> {c.skill} (Level {c.level})
                    </p>
                    <p>
                      <strong>Prerequisites:</strong> {c.prerequisite_id || "None"}
                    </p>
                    <p>
                      <strong>Expected Outcome:</strong> {c.expected_outcome}
                    </p>
                  </div>
                  {c.recommendation_reason && (
                    <p className="mt-2 text-xs text-navy-800">
                      <strong>Selection Reason:</strong> {c.recommendation_reason}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Excluded Courses & Uncovered Gaps */}
      {(displayedPlan.excluded_courses.length > 0 || displayedPlan.uncovered_gaps.length > 0) && (
        <div className="grid gap-6 md:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-navy-900">
              <XCircle className="h-4 w-4 text-rose-600" />
              Excluded Courses &amp; Reasons
            </h3>
            <ul className="mt-3 space-y-2 text-xs text-slate-700">
              {displayedPlan.excluded_courses.map((ex) => (
                <li key={ex.course_id} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <p className="font-semibold text-navy-900">
                    {ex.course_id} – {ex.title} ({ex.hours}h, {ex.cost} CU)
                  </p>
                  <p className="mt-1 text-slate-600">{ex.exclusion_reason}</p>
                </li>
              ))}
              {displayedPlan.excluded_courses.length === 0 && (
                <li className="text-slate-500">No catalogue courses were excluded.</li>
              )}
            </ul>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h3 className="text-sm font-semibold text-navy-900">Remaining Uncovered Skill Gaps</h3>
            <ul className="mt-3 space-y-2 text-xs text-slate-700">
              {displayedPlan.uncovered_gaps.map((g) => (
                <li key={g.skill} className="rounded-lg border border-amber-200 bg-amber-50 p-3">
                  <p className="font-semibold text-amber-950">
                    {g.skill} (Gap: {g.gap})
                  </p>
                  <p className="mt-1 text-amber-900">{g.reason}</p>
                </li>
              ))}
              {displayedPlan.uncovered_gaps.length === 0 && (
                <li className="text-emerald-700">All skill gaps are covered by this roadmap.</li>
              )}
            </ul>
          </div>
        </div>
      )}

      {/* Saved Plans Audit History */}
      {savedPlans.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-sm font-semibold text-navy-900">Saved Learning Plans (Idempotent Audit Log)</h3>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-2">Plan ID</th>
                  <th className="px-4 py-2">Employee</th>
                  <th className="px-4 py-2">Target Role</th>
                  <th className="px-4 py-2">Mode</th>
                  <th className="px-4 py-2">Courses</th>
                  <th className="px-4 py-2">Hours / Weeks</th>
                  <th className="px-4 py-2">Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {savedPlans.map((p) => (
                  <tr key={p.plan_id}>
                    <td className="px-4 py-2.5 font-semibold text-navy-900">{p.plan_id}</td>
                    <td className="px-4 py-2.5">{p.employee_id}</td>
                    <td className="px-4 py-2.5">{p.target_role}</td>
                    <td className="px-4 py-2.5 capitalize">{p.mode}</td>
                    <td className="px-4 py-2.5">{p.courses.map((c) => c.course_id).join(", ")}</td>
                    <td className="px-4 py-2.5">
                      {p.total_hours}h / {p.estimated_weeks} wks
                    </td>
                    <td className="px-4 py-2.5">{p.total_cost} CU</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Confirm Remove Course Modal */}
      {confirmRemoveId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-xl">
            <h3 className="text-base font-bold text-navy-900">Remove Course {confirmRemoveId}?</h3>
            <p className="mt-2 text-xs text-slate-600">
              This removes {confirmRemoveId} from your active session roadmap and recalculates total hours, schedule,
              and remaining budget.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmRemoveId(null)}
                className="rounded-lg border border-slate-300 px-3.5 py-2 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={removing}
                onClick={handleConfirmRemove}
                className="rounded-lg bg-rose-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-600 disabled:opacity-50"
              >
                {removing ? "Removing..." : "Confirm Remove"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
