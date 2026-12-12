import React from "react";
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
import { AlertCircle, CheckCircle2, TrendingUp } from "lucide-react";
import type { AgentState } from "../types/api";
import type { PageKey } from "../components/Layout";
import { EmptyStateCard, StatusBadge } from "../components/StatusBadge";

interface SkillGapPageProps {
  agentState: AgentState | null;
  onNavigate: (page: PageKey) => void;
}

export const SkillGapPage: React.FC<SkillGapPageProps> = ({ agentState, onNavigate }) => {
  if (!agentState || !agentState.employee_id || !agentState.target_role || agentState.skill_comparisons.length === 0) {
    return (
      <EmptyStateCard
        title="Skill Gap Analysis Pending"
        description="Submit your Employee Profile and Target Role to compare your current proficiency levels against the corporate competency matrix."
        actionLabel="Go to Employee Profile"
        onAction={() => onNavigate("profile")}
      />
    );
  }

  const chartData = agentState.skill_comparisons.map((c) => ({
    skill: c.skill,
    "Current Level": c.current_proficiency,
    "Required Level": c.required_proficiency,
    Gap: c.gap,
  }));

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-navy-900">
              Skill Gap Analysis: {agentState.employee_id} → {agentState.target_role}
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              Prioritized by largest proficiency gap first, then competency matrix order (Policy Rule R8).
            </p>
          </div>
          <StatusBadge variant={agentState.identified_skill_gaps.length === 0 ? "emerald" : "amber"}>
            {agentState.identified_skill_gaps.length === 0
              ? "All Role Benchmarks Met"
              : `${agentState.identified_skill_gaps.length} Skill Gap(s) Identified`}
          </StatusBadge>
        </div>

        <div className="mt-5 h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="skill" tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 3]} ticks={[0, 1, 2, 3]} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend />
              <Bar dataKey="Current Level" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              <Bar dataKey="Required Level" fill="#0f2447" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {agentState.unavailable_skills.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <div className="flex items-center gap-2 font-semibold">
            <AlertCircle className="h-4 w-4 text-amber-700" />
            Skills Without Catalogue Courses
          </div>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs">
            {agentState.unavailable_skills.map((u) => (
              <li key={u.skill}>{u.message}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="border-b border-slate-200 px-6 py-4">
          <h3 className="text-sm font-semibold text-navy-900">Detailed Competency Comparison</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-600">
              <tr>
                <th className="px-6 py-3">Priority</th>
                <th className="px-6 py-3">Skill</th>
                <th className="px-6 py-3">Current</th>
                <th className="px-6 py-3">Required</th>
                <th className="px-6 py-3">Gap</th>
                <th className="px-6 py-3">Why Required</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {agentState.skill_comparisons.map((c) => (
                <tr key={c.skill} className="hover:bg-slate-50">
                  <td className="px-6 py-4">
                    {c.priority_rank ? (
                      <StatusBadge variant="navy">#{c.priority_rank}</StatusBadge>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Met
                      </span>
                    )}
                  </td>
                  <td className="px-6 py-4 font-semibold text-navy-900">{c.skill}</td>
                  <td className="px-6 py-4">
                    <div className="text-xs font-medium text-slate-700">
                      Level {c.current_proficiency} ({c.current_label})
                    </div>
                    <div className="mt-1 h-1.5 w-24 rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-blue-500"
                        style={{ width: `${(c.current_proficiency / 3) * 100}%` }}
                      />
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <div className="text-xs font-medium text-slate-700">
                      Level {c.required_proficiency} ({c.required_label})
                    </div>
                    <div className="mt-1 h-1.5 w-24 rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-navy-800"
                        style={{ width: `${(c.required_proficiency / 3) * 100}%` }}
                      />
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <StatusBadge
                      variant={
                        c.gap_severity === "High"
                          ? "rose"
                          : c.gap_severity === "Moderate"
                          ? "amber"
                          : "emerald"
                      }
                    >
                      {c.gap > 0 ? `+${c.gap} (${c.gap_severity})` : "0 (Met)"}
                    </StatusBadge>
                  </td>
                  <td className="px-6 py-4 text-xs text-slate-600">{c.why_required}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => onNavigate("courses")}
          className="inline-flex items-center gap-2 rounded-lg bg-navy-800 px-4 py-2 text-sm font-medium text-white hover:bg-navy-700"
        >
          <TrendingUp className="h-4 w-4" />
          Explore Recommended Courses
        </button>
      </div>
    </div>
  );
};
