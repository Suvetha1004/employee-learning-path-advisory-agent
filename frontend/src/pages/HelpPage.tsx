import React, { useEffect, useState } from "react";
import { BookOpen, HelpCircle, ShieldCheck } from "lucide-react";
import { api } from "../services/api";
import type { DatasetStatusResponse } from "../types/api";

interface HelpPageProps {
  datasetStatus: DatasetStatusResponse | null;
}

const GUIDE_TOPICS = [
  {
    q: "1. What is this platform?",
    a: "The Employee Learning Path Advisory Agent is an AI-powered corporate Learning & Development support system. It evaluates an employee's current skills against a target career role, identifies missing skills, matches verified courses, checks prerequisites, validates time and budget rules, and builds a step-by-step learning roadmap.",
  },
  {
    q: "2. Who can use it?",
    a: "Employees planning their internal career growth (such as moving toward Data Analyst, Business Analyst, or Data Steward) and L&D / Managers reviewing training plans.",
  },
  {
    q: "3. How to enter employee information",
    a: "Open 'Employee Profile', choose or enter your Employee ID (e.g., E2001–E2006), select a Target Career Role, enter your weekly study hours (2–8 hrs/week) and budget in CU (up to 600 CU annual cap). Your recorded skills and completed courses load automatically from employee_skills.csv and completed_courses.csv.",
  },
  {
    q: "4. How skill-gap analysis works",
    a: "Each skill uses a 0–3 proficiency scale (0 = None, 1 = Beginner, 2 = Intermediate, 3 = Advanced). The agent compares your current level with the required level in competency_matrix.xlsx and ranks gaps by largest gap first (Rule R8).",
  },
  {
    q: "5. How course recommendations work",
    a: "Only real courses listed in courses.csv are recommended. Courses you already completed are skipped. If a required skill (such as Data Governance) has no course in courses.csv, the system transparently reports 'No course available'.",
  },
  {
    q: "6. What prerequisites mean",
    a: "Some courses require an earlier foundation course (for example, C205 Data Analysis with SQL requires C101 Python Basics). Per Rules R5 & R6, a prerequisite is met if you completed it, hold that skill at or above the prerequisite level, or the agent schedules the foundation course before the dependent course.",
  },
  {
    q: "7. How time and budget validation works",
    a: "Per learning_policy.pdf: Annual budget cap is 600 CU (Rule R1), weekly study hours must be 2 to 8 (Rule R2—values above 8 are capped at 8 with a notice), and total duration cannot exceed 26 weeks (Rule R3). Zero budget restricts recommendations to free (0 CU) courses only (Rule R7).",
  },
  {
    q: "8. How the learning roadmap is generated",
    a: "Validated courses are arranged in topological prerequisite order, divided into Phases (Foundations, Core Capabilities, Advanced Mastery), and mapped to weekly schedules.",
  },
  {
    q: "9. What a reduced roadmap means",
    a: "When the Full Learning Roadmap exceeds your budget or the 26-week duration limit, the system generates a Reduced Learning Roadmap. It prioritizes the biggest skill gaps first (Rule R8) while preserving prerequisite order, and clearly lists excluded courses and uncovered gaps.",
  },
  {
    q: "10. How to use the AI chatbot (Employee Learning Assistant)",
    a: "Click the floating chat button in the bottom-right corner on any page. Ask doubts about your skill gaps, prerequisites, weekly duration, budget, certification rules, or even update your constraints (e.g. 'I can do 8 hours per week') directly in conversation.",
  },
];

const FAQS = [
  {
    q: "Will completing a recommended course guarantee certification or promotion?",
    a: "No. Per Policy Rules R9 & R10, the advisory agent cannot guarantee certification or promotion. Certification requires both course completion and a separate passed assessment reviewed by the Learning team.",
  },
  {
    q: "Example: Why did E2002 get C101 before C205?",
    a: "E2002 needs SQL Level 2 for Business Analyst, which maps to C205 (Data Analysis with SQL). Because C205 requires C101 (Python Basics) and E2002 has neither completed C101 nor recorded Python proficiency, the agent automatically adds C101 ahead of C205.",
  },
  {
    q: "Example: What happens if my budget is 0 CU?",
    a: "Under Policy Rule R7, only courses with cost 0 CU (such as C101, C201, C301, C401, C501, C601, C701) are recommended, and any remaining paid-course gaps are listed under uncovered gaps.",
  },
];

export const HelpPage: React.FC<HelpPageProps> = ({ datasetStatus }) => {
  const [policySections, setPolicySections] = useState<Array<{ section_id: string; title: string; content: string }>>([]);

  useEffect(() => {
    api
      .getPolicy()
      .then((res) => setPolicySections(res.sections || []))
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2.5">
          <HelpCircle className="h-5 w-5 text-navy-700" />
          <div>
            <h2 className="text-lg font-bold text-navy-900">Help &amp; How the Platform Works</h2>
            <p className="text-xs text-slate-600">
              Complete self-service guide, corporate policy summary ({datasetStatus?.policy.document_id ?? "BL-DEMO-LD-01"}), and examples.
            </p>
          </div>
        </div>
      </div>

      {/* 10 Core Guide Sections */}
      <div className="grid gap-4 md:grid-cols-2">
        {GUIDE_TOPICS.map((item) => (
          <div key={item.q} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-sm font-bold text-navy-900">{item.q}</h3>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">{item.a}</p>
          </div>
        ))}
      </div>

      {/* FAQs & Examples */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-navy-700" />
          <h3 className="text-sm font-semibold text-navy-900">Frequently Asked Questions &amp; Scenarios</h3>
        </div>
        <div className="mt-4 space-y-3">
          {FAQS.map((f) => (
            <div key={f.q} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <p className="text-xs font-semibold text-navy-900">{f.q}</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">{f.a}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Extracted Learning Policy Reference */}
      {policySections.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-navy-700" />
            <h3 className="text-sm font-semibold text-navy-900">Extracted Policy Rules (learning_policy.pdf)</h3>
          </div>
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {policySections.slice(0, 10).map((sec) => (
              <div key={sec.section_id} className="rounded-lg border border-slate-200 p-3 text-xs">
                <p className="font-semibold text-navy-900">{sec.title}</p>
                <p className="mt-1 whitespace-pre-line text-slate-600 line-clamp-4">{sec.content}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
