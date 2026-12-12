import React from "react";
import {
  ArrowRight,
  Award,
  CheckCircle2,
  Compass,
  Database,
  FileText,
  Layers,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import type { DatasetStatusResponse } from "../types/api";
import type { PageKey } from "../components/Layout";
import { StatusBadge } from "../components/StatusBadge";

interface LandingPageProps {
  datasetStatus: DatasetStatusResponse | null;
  onNavigate: (page: PageKey) => void;
}

const WORKFLOW_STEPS = [
  { step: "1", title: "Employee Profile", desc: "Enter your Employee ID, target career role, weekly hours, and budget." },
  { step: "2", title: "Skill Retrieval", desc: "Retrieve current proficiency levels & completed courses from HR datasets." },
  { step: "3", title: "Skill Gap Analysis", desc: "Compare your profile against the corporate Competency Matrix." },
  { step: "4", title: "Course Matching", desc: "Map missing skills strictly to verified catalogue courses." },
  { step: "5", title: "Prerequisite Check", desc: "Validate foundation dependencies and sequence courses accurately." },
  { step: "6", title: "Policy & Constraints", desc: "Apply budget cap (600 CU), study hours (2–8h/wk), and 26-week limit." },
  { step: "7", title: "Roadmap & Assistant", desc: "Generate Full or Reduced roadmap and explore doubts with AI Assistant." },
];

export const LandingPage: React.FC<LandingPageProps> = ({ datasetStatus, onNavigate }) => {
  return (
    <div className="space-y-8">
      {/* Hero Banner */}
      <section className="rounded-2xl border border-navy-800 bg-navy-900 px-6 py-10 text-white shadow-sm sm:px-10">
        <div className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-blue-400/30 bg-navy-800 px-3 py-1 text-xs font-medium text-blue-200">
            <Sparkles className="h-3.5 w-3.5 text-blue-400" />
            Corporate Learning &amp; Development Advisory Platform
          </div>
          <h2 className="mt-4 text-3xl font-bold tracking-tight sm:text-4xl">
            Employee Learning Path Advisory Agent
          </h2>
          <p className="mt-4 text-base leading-relaxed text-slate-200">
            Plan your next career step with precision. Our advisory agent evaluates your recorded skills,
            compares them against corporate role competencies, validates course prerequisites, checks
            policy budget and study-hour limits, and builds a personalized learning roadmap.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => onNavigate("profile")}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-500 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-blue-400"
            >
              Get Started
              <ArrowRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => onNavigate("dashboard")}
              className="inline-flex items-center gap-2 rounded-lg border border-blue-300/30 bg-navy-800 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-700"
            >
              Open Dashboard
            </button>
            <button
              type="button"
              onClick={() => onNavigate("help")}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-500/40 px-4 py-2.5 text-sm font-medium text-slate-200 transition hover:bg-navy-800"
            >
              How It Works
            </button>
          </div>
        </div>
      </section>

      {/* Live Dataset Integration Status */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Database className="h-5 w-5 text-navy-700" />
            <h3 className="text-base font-semibold text-navy-900">Integrated Corporate Data Sources</h3>
          </div>
          <StatusBadge variant={datasetStatus?.valid ? "emerald" : "amber"}>
            {datasetStatus?.valid ? "All 4 Primary Sources Verified" : "Checking Sources..."}
          </StatusBadge>
        </div>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              file: "employee_skills.csv",
              title: "Employee Skills",
              meta: `${datasetStatus?.employees.length ?? 6} employees indexed`,
            },
            {
              file: "courses.csv",
              title: "Course Catalogue",
              meta: `${datasetStatus?.courses_count ?? 17} verified courses`,
            },
            {
              file: "competency_matrix.xlsx",
              title: "Competency Matrix",
              meta: `${datasetStatus?.roles.length ?? 3} target roles`,
            },
            {
              file: "learning_policy.pdf",
              title: "Learning Policy",
              meta: `Doc ${datasetStatus?.policy.document_id ?? "BL-DEMO-LD-01"} · Cap ${datasetStatus?.policy.annual_budget_cap ?? 600} CU`,
            },
          ].map((src) => {
            const loaded = datasetStatus?.files_status?.[src.file]?.loaded ?? true;
            return (
              <div key={src.file} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                <div className="flex items-center justify-between">
                  <FileText className="h-4 w-4 text-navy-700" />
                  <StatusBadge variant={loaded ? "emerald" : "rose"}>
                    {loaded ? "Loaded" : "Missing"}
                  </StatusBadge>
                </div>
                <p className="mt-2 text-sm font-semibold text-navy-900">{src.title}</p>
                <p className="text-xs text-slate-500">{src.file}</p>
                <p className="mt-1 text-xs font-medium text-navy-700">{src.meta}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Key Features & Benefits */}
      <section className="grid gap-4 md:grid-cols-3">
        {[
          {
            icon: Layers,
            title: "Precision Skill Gap Analysis",
            desc: "Automatically compares employee proficiency (Level 0–3) against target role benchmarks and ranks gaps by impact.",
          },
          {
            icon: ShieldCheck,
            title: "Strict Prerequisite & Policy Guardrails",
            desc: "Never recommends courses with unmet prerequisites, skips completed training, and enforces corporate budget and time rules.",
          },
          {
            icon: Compass,
            title: "Full & Reduced Roadmaps",
            desc: "Builds an end-to-end chronological roadmap, and automatically produces a prioritized reduced roadmap when constraints are tight.",
          },
        ].map(({ icon: Icon, title, desc }) => (
          <div key={title} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-navy-50 text-navy-700">
              <Icon className="h-5 w-5" />
            </div>
            <h3 className="mt-4 text-base font-semibold text-navy-900">{title}</h3>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">{desc}</p>
          </div>
        ))}
      </section>

      {/* Step-by-step workflow */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2">
          <Award className="h-5 w-5 text-navy-700" />
          <h3 className="text-base font-semibold text-navy-900">How the AI Advisory Workflow Operates</h3>
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-7">
          {WORKFLOW_STEPS.map((s) => (
            <div key={s.step} className="flex flex-col rounded-lg border border-slate-200 bg-slate-50 p-3.5">
              <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-navy-900 text-xs font-bold text-white">
                {s.step}
              </span>
              <p className="mt-2.5 text-sm font-semibold text-navy-900">{s.title}</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">{s.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Employee Benefits */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h3 className="text-base font-semibold text-navy-900">Benefits for Employees &amp; L&amp;D Teams</h3>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {[
            "Eliminates manual course searching across disconnected spreadsheets and PDFs.",
            "Organizes skills, prerequisites, weekly schedules, and budgets in a single transparent view.",
            "Applies corporate learning policy consistently without bias or hidden assumptions.",
            "Provides an interactive Employee Learning Assistant to clarify doubts using real session data.",
          ].map((benefit) => (
            <div key={benefit} className="flex items-start gap-2.5 rounded-lg bg-slate-50 p-3">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <p className="text-sm text-slate-700">{benefit}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
