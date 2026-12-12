import React from "react";
import { AlertTriangle, CheckCircle2, Clock, Coins, FileText } from "lucide-react";
import type { AgentState } from "../types/api";
import type { PageKey } from "../components/Layout";
import { EmptyStateCard, StatusBadge } from "../components/StatusBadge";

interface ConstraintsPageProps {
  agentState: AgentState | null;
  onNavigate: (page: PageKey) => void;
}

export const ConstraintsPage: React.FC<ConstraintsPageProps> = ({ agentState, onNavigate }) => {
  if (!agentState || !agentState.final_roadmap) {
    return (
      <EmptyStateCard
        title="Time & Budget Validation Pending"
        description="Submit your Employee Profile with weekly hours and learning budget to evaluate policy compliance against learning_policy.pdf."
        actionLabel="Go to Employee Profile"
        onAction={() => onNavigate("profile")}
      />
    );
  }

  const full = agentState.full_roadmap;
  const active = agentState.final_roadmap;
  const fullC = full?.constraints || active.constraints;
  const activeC = active.constraints;

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-navy-900">Time &amp; Budget Policy Validation</h2>
            <p className="mt-1 text-xs text-slate-600">
              Evaluated directly against <code className="rounded bg-slate-100 px-1">learning_policy.pdf</code>{" "}
              (Rules R1, R2, R3, R7).
            </p>
          </div>
          <StatusBadge variant={activeC.all_constraints_satisfied ? "emerald" : "amber"}>
            Active Plan: {active.type === "reduced" ? "Reduced (Compliant)" : "Full (Compliant)"}
          </StatusBadge>
        </div>
      </div>

      {/* Notices from Policy R1 / R2 */}
      {(activeC.hours_notice || activeC.budget_notice) && (
        <div className="space-y-2 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          {activeC.hours_notice && (
            <p className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" />
              <span>{activeC.hours_notice}</span>
            </p>
          )}
          {activeC.budget_notice && (
            <p className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" />
              <span>{activeC.budget_notice}</span>
            </p>
          )}
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        {/* Time Validation Card */}
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Clock className="h-5 w-5 text-navy-700" />
              <h3 className="text-base font-semibold text-navy-900">Time Constraint Evaluation</h3>
            </div>
            <StatusBadge variant={fullC.within_time ? "emerald" : "amber"}>
              {fullC.within_time ? "Full Plan Fits" : "Full Plan Exceeds 26 Weeks"}
            </StatusBadge>
          </div>

          <dl className="mt-4 space-y-3 text-sm">
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-600">Full Roadmap Hours</dt>
              <dd className="font-semibold text-navy-900">{fullC.total_hours} hours</dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-600">Active Roadmap Hours</dt>
              <dd className="font-semibold text-navy-900">{activeC.total_hours} hours</dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-600">Effective Weekly Study Hours (Policy: 2–8)</dt>
              <dd className="font-semibold text-navy-900">{activeC.effective_weekly_hours} hrs/week</dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-600">Estimated Completion Duration</dt>
              <dd className="font-semibold text-navy-900">
                {activeC.estimated_weeks} weeks (Max: {activeC.max_duration_weeks} weeks)
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-600">Time Constraint Status</dt>
              <dd className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                <CheckCircle2 className="h-4 w-4" />
                {activeC.time_status}
              </dd>
            </div>
          </dl>
        </div>

        {/* Budget Validation Card */}
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Coins className="h-5 w-5 text-navy-700" />
              <h3 className="text-base font-semibold text-navy-900">Budget Constraint Evaluation</h3>
            </div>
            <StatusBadge variant={fullC.within_budget ? "emerald" : "amber"}>
              {fullC.within_budget ? "Full Plan Within Budget" : "Full Plan Over Budget"}
            </StatusBadge>
          </div>

          <dl className="mt-4 space-y-3 text-sm">
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-600">Full Roadmap Cost</dt>
              <dd className="font-semibold text-navy-900">
                {fullC.total_cost} {fullC.currency_unit}
              </dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-600">Active Roadmap Cost</dt>
              <dd className="font-semibold text-navy-900">
                {activeC.total_cost} {activeC.currency_unit}
              </dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-600">Effective Budget (Annual Cap: {activeC.annual_budget_cap} CU)</dt>
              <dd className="font-semibold text-navy-900">
                {activeC.effective_budget} {activeC.currency_unit}
              </dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-600">Remaining Budget</dt>
              <dd className="font-semibold text-emerald-700">
                {activeC.remaining_budget} {activeC.currency_unit}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-600">Budget Constraint Status</dt>
              <dd className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                <CheckCircle2 className="h-4 w-4" />
                {activeC.budget_status}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {/* Policy Assumptions */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2">
          <FileText className="h-4 w-4 text-navy-700" />
          <h3 className="text-sm font-semibold text-navy-900">Applied Policy Rules &amp; Assumptions</h3>
        </div>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-xs text-slate-600">
          {agentState.assumptions.map((a, idx) => (
            <li key={idx}>{a}</li>
          ))}
        </ul>
      </div>
    </div>
  );
};
