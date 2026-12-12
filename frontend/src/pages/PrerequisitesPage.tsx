import React from "react";
import { ArrowRight, CheckCircle2, ShieldAlert, ShieldCheck } from "lucide-react";
import type { AgentState } from "../types/api";
import type { PageKey } from "../components/Layout";
import { EmptyStateCard, StatusBadge } from "../components/StatusBadge";

interface PrerequisitesPageProps {
  agentState: AgentState | null;
  onNavigate: (page: PageKey) => void;
}

export const PrerequisitesPage: React.FC<PrerequisitesPageProps> = ({ agentState, onNavigate }) => {
  if (!agentState || !agentState.employee_id || !agentState.target_role) {
    return (
      <EmptyStateCard
        title="Prerequisite Validation Not Yet Run"
        description="Submit your Employee Profile first so the agent can validate course prerequisites against your completed courses and current skill proficiencies."
        actionLabel="Go to Employee Profile"
        onAction={() => onNavigate("profile")}
      />
    );
  }

  const records = agentState.prerequisite_validation || [];
  const sequence = agentState.full_roadmap?.courses || [];

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="h-5 w-5 text-navy-700" />
            <div>
              <h2 className="text-lg font-bold text-navy-900">Prerequisite Validation &amp; Sequencing</h2>
              <p className="text-xs text-slate-600">
                Policy Rules R5 &amp; R6: Foundation courses are automatically added and placed before dependent courses.
              </p>
            </div>
          </div>
          <StatusBadge variant="emerald">Zero Unmet Prerequisites Permitted</StatusBadge>
        </div>
      </div>

      {/* Recommended Prerequisite Sequence */}
      {sequence.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-sm font-semibold text-navy-900">Validated Learning Sequence</h3>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            {sequence.map((c, idx) => (
              <React.Fragment key={c.course_id}>
                <div className="rounded-lg border border-navy-200 bg-navy-50 px-3 py-2 text-xs">
                  <span className="font-bold text-navy-900">
                    {idx + 1}. {c.course_id}
                  </span>{" "}
                  <span className="text-slate-700">{c.title}</span>
                  {c.is_prerequisite_addon && (
                    <span className="ml-1.5 rounded bg-blue-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                      Prereq Added
                    </span>
                  )}
                </div>
                {idx < sequence.length - 1 && <ArrowRight className="h-4 w-4 text-slate-400" />}
              </React.Fragment>
            ))}
          </div>
        </div>
      )}

      {/* Detailed Validation Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 px-6 py-4">
          <h3 className="text-sm font-semibold text-navy-900">Per-Course Prerequisite Audit</h3>
        </div>
        {records.length === 0 ? (
          <p className="p-6 text-sm text-slate-600">
            No courses are required for this employee and target role.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                <tr>
                  <th className="px-6 py-3">Course</th>
                  <th className="px-6 py-3">Skill &amp; Level</th>
                  <th className="px-6 py-3">Required Prerequisite</th>
                  <th className="px-6 py-3">Validation Result</th>
                  <th className="px-6 py-3">Explanation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {records.map((r) => (
                  <tr key={r.course_id} className="hover:bg-slate-50">
                    <td className="px-6 py-4">
                      <p className="font-semibold text-navy-900">
                        {r.course_id} – {r.course_title}
                      </p>
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-700">
                      {r.skill} (Level {r.level})
                    </td>
                    <td className="px-6 py-4 text-xs">
                      {r.required_prerequisite ? (
                        <StatusBadge variant="blue">
                          {r.required_prerequisite}
                          {r.required_prerequisite_title ? ` (${r.required_prerequisite_title})` : ""}
                        </StatusBadge>
                      ) : (
                        <span className="text-slate-400">None</span>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      {r.available ? (
                        <StatusBadge variant="emerald">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          {r.status}
                        </StatusBadge>
                      ) : (
                        <StatusBadge variant="rose">
                          <ShieldAlert className="h-3.5 w-3.5" />
                          {r.status}
                        </StatusBadge>
                      )}
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-600">{r.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
