import React, { useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  Filter,
  GitCompare,
  Loader2,
  PlusCircle,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../services/api";
import type { AgentState, CourseDetailResponse, CourseItem } from "../types/api";
import type { PageKey } from "../components/Layout";
import { StatusBadge } from "../components/StatusBadge";

interface CourseCatalogPageProps {
  agentState: AgentState | null;
  onStateUpdated: (state: AgentState) => void;
  onNavigate: (page: PageKey) => void;
  onToast: (type: "success" | "error", message: string) => void;
}

export const CourseCatalogPage: React.FC<CourseCatalogPageProps> = ({
  agentState,
  onStateUpdated,
  onNavigate,
  onToast,
}) => {
  const [catalog, setCatalog] = useState<CourseItem[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [skills, setSkills] = useState<string[]>([]);
  const [counts, setCounts] = useState({ official: 17, curated: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [viewMode, setViewMode] = useState<"recommended" | "all">(
    agentState?.recommended_courses?.length ? "recommended" : "all"
  );
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [sourceFilter, setSourceFilter] = useState<string>("all");
  const [skillFilter, setSkillFilter] = useState<string>("all");
  const [levelFilter, setLevelFilter] = useState<string>("all");
  const [durationFilter, setDurationFilter] = useState<string>("all");
  const [costFilter, setCostFilter] = useState<string>("all");
  const [sortBy, setSortBy] = useState<"sequence" | "title" | "cost" | "hours" | "level">("sequence");
  const [query, setQuery] = useState("");

  // Course detail modal & comparison state
  const [detailLoading, setDetailLoading] = useState(false);
  const [selectedDetail, setSelectedDetail] = useState<CourseDetailResponse | null>(null);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [planBusyId, setPlanBusyId] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    api
      .getCourses({ include_curated: true })
      .then((res) => {
        setCatalog(res.courses);
        setCategories(res.categories || []);
        setSkills(res.skills || []);
        setCounts({ official: res.official_count ?? 17, curated: res.curated_count ?? 0 });
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const activePlanIds = useMemo(
    () => new Set((agentState?.final_roadmap?.courses || []).map((c) => c.course_id)),
    [agentState?.final_roadmap]
  );
  const customAddedIds = useMemo(
    () => new Set(agentState?.custom_added_courses || []),
    [agentState?.custom_added_courses]
  );
  const completedIds = useMemo(
    () => new Set(agentState?.completed_courses || []),
    [agentState?.completed_courses]
  );

  const sourceList: CourseItem[] = useMemo(() => {
    if (viewMode === "recommended" && agentState) {
      const activeCourses = agentState.final_roadmap?.courses || agentState.recommended_courses || [];
      const catalogMap = new Map(catalog.map((c) => [c.course_id, c]));
      return activeCourses.map((c) => ({ ...(catalogMap.get(c.course_id) || {}), ...c }));
    }
    return catalog;
  }, [viewMode, agentState, catalog]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return sourceList
      .filter((c) => (categoryFilter === "all" ? true : (c.category || "General") === categoryFilter))
      .filter((c) =>
        sourceFilter === "official"
          ? c.is_official !== false
          : sourceFilter === "curated"
          ? c.is_official === false
          : true
      )
      .filter((c) =>
        skillFilter === "all"
          ? true
          : c.skill === skillFilter || (c.skills_covered || []).includes(skillFilter)
      )
      .filter((c) => (levelFilter === "all" ? true : c.level === Number(levelFilter)))
      .filter((c) =>
        durationFilter === "short"
          ? c.hours <= 10
          : durationFilter === "medium"
          ? c.hours > 10 && c.hours <= 20
          : durationFilter === "long"
          ? c.hours > 20
          : true
      )
      .filter((c) =>
        costFilter === "free"
          ? c.cost === 0
          : costFilter === "under100"
          ? c.cost <= 100
          : costFilter === "under200"
          ? c.cost <= 200
          : costFilter === "paid"
          ? c.cost > 0
          : true
      )
      .filter(
        (c) =>
          !q ||
          c.course_id.toLowerCase().includes(q) ||
          c.title.toLowerCase().includes(q) ||
          (c.category || "").toLowerCase().includes(q) ||
          c.skill.toLowerCase().includes(q) ||
          (c.description || "").toLowerCase().includes(q)
      )
      .sort((a, b) => {
        if (sortBy === "cost") return a.cost - b.cost;
        if (sortBy === "hours") return a.hours - b.hours;
        if (sortBy === "level") return a.level - b.level;
        if (sortBy === "title") return a.title.localeCompare(b.title);
        return (a.sequence_order ?? 999) - (b.sequence_order ?? 999);
      });
  }, [sourceList, categoryFilter, sourceFilter, skillFilter, levelFilter, durationFilter, costFilter, query, sortBy]);

  const openCourseDetail = async (courseId: string) => {
    setDetailLoading(true);
    try {
      const detail = await api.getCourseDetail(courseId);
      setSelectedDetail(detail);
    } catch (err: unknown) {
      onToast("error", err instanceof Error ? err.message : "Failed to load course details.");
    } finally {
      setDetailLoading(false);
    }
  };

  const toggleCompare = (courseId: string) => {
    setCompareIds((prev) => {
      if (prev.includes(courseId)) return prev.filter((id) => id !== courseId);
      if (prev.length >= 3) {
        onToast("error", "You can compare up to 3 courses side by side.");
        return prev;
      }
      return [...prev, courseId];
    });
  };

  const handleAddToPlan = async (courseId: string) => {
    if (!agentState?.session_id) return;
    if (!agentState.employee_id) {
      onToast("error", "Please select an Employee Profile before adding courses to a learning plan.");
      onNavigate("profile");
      return;
    }
    setPlanBusyId(courseId);
    try {
      const res = await api.addCourseToRoadmap(agentState.session_id, courseId);
      onStateUpdated(res.state);
      onToast("success", res.message);
    } catch (err: unknown) {
      onToast("error", err instanceof Error ? err.message : "Unable to add course to plan.");
    } finally {
      setPlanBusyId(null);
    }
  };

  const handleRemoveFromPlan = async (courseId: string) => {
    if (!agentState?.session_id) return;
    setPlanBusyId(courseId);
    try {
      const res = await api.removeCourseFromRoadmap(agentState.session_id, courseId);
      onStateUpdated(res.state);
      onToast("success", res.message);
    } catch (err: unknown) {
      onToast("error", err instanceof Error ? err.message : "Unable to remove course.");
    } finally {
      setPlanBusyId(null);
    }
  };

  const compareCourses = useMemo(
    () => catalog.filter((c) => compareIds.includes(c.course_id)),
    [catalog, compareIds]
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div>
          <h2 className="text-lg font-bold text-navy-900">Course Recommendations &amp; Expanded Catalog</h2>
          <p className="mt-1 text-xs text-slate-600">
            Includes <strong>{counts.official} Official Corporate Courses</strong> (<code className="rounded bg-slate-100 px-1">courses.csv</code>) and{" "}
            <strong>{counts.curated} Curated Sample Courses</strong> across Programming, Web, Data &amp; AI, Cloud, Security, and Professional Skills.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {compareIds.length >= 2 && (
            <button
              type="button"
              onClick={() => setCompareOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
            >
              <GitCompare className="h-3.5 w-3.5" />
              Compare ({compareIds.length})
            </button>
          )}
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1">
            <button
              type="button"
              onClick={() => setViewMode("recommended")}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                viewMode === "recommended" ? "bg-navy-900 text-white" : "text-slate-600 hover:text-navy-900"
              }`}
            >
              Active Plan ({agentState?.final_roadmap?.courses?.length ?? agentState?.recommended_courses?.length ?? 0})
            </button>
            <button
              type="button"
              onClick={() => setViewMode("all")}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                viewMode === "all" ? "bg-navy-900 text-white" : "text-slate-600 hover:text-navy-900"
              }`}
            >
              Full Catalog ({catalog.length})
            </button>
          </div>
        </div>
      </div>

      {/* Rich Search & Multi-Facet Filters */}
      <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-4">
        <div className="relative sm:col-span-2">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by course ID, title, category, skill, or description..."
            className="w-full rounded-lg border border-slate-300 py-1.5 pl-9 pr-3 text-sm"
          />
        </div>

        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="all">All Categories</option>
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {cat}
            </option>
          ))}
        </select>

        <select
          value={sourceFilter}
          onChange={(e) => setSourceFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="all">All Course Sources</option>
          <option value="official">Official Corporate Catalogue ({counts.official})</option>
          <option value="curated">Curated Sample Courses ({counts.curated})</option>
        </select>

        <select
          value={skillFilter}
          onChange={(e) => setSkillFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="all">All Skills</option>
          {skills.map((sk) => (
            <option key={sk} value={sk}>
              {sk}
            </option>
          ))}
        </select>

        <select
          value={levelFilter}
          onChange={(e) => setLevelFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="all">All Difficulty Levels</option>
          <option value="1">Level 1 (Beginner)</option>
          <option value="2">Level 2 (Intermediate)</option>
          <option value="3">Level 3 (Advanced)</option>
        </select>

        <select
          value={durationFilter}
          onChange={(e) => setDurationFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="all">All Durations</option>
          <option value="short">Short (≤ 10 hrs)</option>
          <option value="medium">Medium (11–20 hrs)</option>
          <option value="long">Comprehensive (&gt; 20 hrs)</option>
        </select>

        <div className="flex items-center gap-2">
          <select
            value={costFilter}
            onChange={(e) => setCostFilter(e.target.value)}
            className="w-1/2 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
          >
            <option value="all">All Budgets</option>
            <option value="free">Free (0 CU)</option>
            <option value="under100">≤ 100 CU</option>
            <option value="under200">≤ 200 CU</option>
            <option value="paid">Paid (&gt; 0 CU)</option>
          </select>
          <div className="flex w-1/2 items-center gap-1.5">
            <Filter className="h-4 w-4 shrink-0 text-slate-400" />
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
            >
              <option value="sequence">Sort: Order</option>
              <option value="title">Title A–Z</option>
              <option value="level">Level</option>
              <option value="hours">Hours</option>
              <option value="cost">Cost (CU)</option>
            </select>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">{error}</div>
      )}

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          Loading corporate and curated courses...
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          {viewMode === "recommended" && !agentState?.employee_id
            ? "Select an Employee Profile first to view personalized recommendations, or switch to Full Catalog."
            : "No courses match your current filters."}
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((c) => {
            const inPlan = activePlanIds.has(c.course_id);
            const isCustom = customAddedIds.has(c.course_id);
            const isCompleted = completedIds.has(c.course_id);
            const isComparing = compareIds.includes(c.course_id);

            return (
              <div
                key={c.course_id}
                className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-navy-400 hover:shadow-md"
              >
                <div onClick={() => openCourseDetail(c.course_id)} className="cursor-pointer">
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <div className="flex items-center gap-1.5">
                      <StatusBadge variant="navy">{c.course_id}</StatusBadge>
                      <StatusBadge variant={c.is_official !== false ? "emerald" : "amber"}>
                        {c.is_official !== false ? "Official" : "Curated Sample"}
                      </StatusBadge>
                    </div>
                    <StatusBadge variant={c.cost === 0 ? "emerald" : "blue"}>
                      {c.cost === 0 ? "Free (0 CU)" : `${c.cost} CU`}
                    </StatusBadge>
                  </div>

                  <h3 className="mt-3 flex items-start gap-2 text-base font-semibold text-navy-900 hover:underline">
                    <BookOpen className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
                    <span>{c.title}</span>
                  </h3>

                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {c.category && <StatusBadge variant="blue">{c.category}</StatusBadge>}
                    <StatusBadge variant="slate">{c.skill}</StatusBadge>
                    <StatusBadge variant="slate">Level {c.level}</StatusBadge>
                    <StatusBadge variant="slate">{c.hours} hrs</StatusBadge>
                  </div>

                  {c.description && (
                    <p className="mt-2.5 line-clamp-2 text-xs text-slate-600">{c.description}</p>
                  )}

                  <p className="mt-2 text-xs text-slate-500">
                    <strong>Prerequisite:</strong> {c.prerequisite_id || "None"}
                  </p>
                  {c.recommendation_reason && (
                    <p className="mt-2 rounded-lg bg-navy-50/70 p-2 text-xs text-navy-900">
                      {c.recommendation_reason}
                    </p>
                  )}
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openCourseDetail(c.course_id)}
                      className="text-xs font-semibold text-navy-800 hover:underline"
                    >
                      Details
                    </button>
                    <button
                      type="button"
                      onClick={() => toggleCompare(c.course_id)}
                      className={`rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                        isComparing
                          ? "border-blue-600 bg-blue-50 text-blue-700"
                          : "border-slate-200 text-slate-600 hover:bg-slate-50"
                      }`}
                    >
                      {isComparing ? "Comparing" : "Compare"}
                    </button>
                  </div>

                  {isCompleted ? (
                    <StatusBadge variant="emerald">Completed</StatusBadge>
                  ) : isCustom ? (
                    <button
                      type="button"
                      disabled={planBusyId === c.course_id}
                      onClick={() => handleRemoveFromPlan(c.course_id)}
                      className="inline-flex items-center gap-1 rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100"
                    >
                      <Trash2 className="h-3 w-3" />
                      Remove
                    </button>
                  ) : inPlan ? (
                    <StatusBadge variant="blue">
                      <CheckCircle2 className="h-3 w-3" />
                      In Roadmap
                    </StatusBadge>
                  ) : (
                    <button
                      type="button"
                      disabled={planBusyId === c.course_id}
                      onClick={() => handleAddToPlan(c.course_id)}
                      className="inline-flex items-center gap-1 rounded-md bg-navy-800 px-2.5 py-1 text-xs font-semibold text-white hover:bg-navy-700 disabled:opacity-50"
                    >
                      {planBusyId === c.course_id ? (
                        <Loader2 className="h-3 w-3 animate-spin" />
                      ) : (
                        <PlusCircle className="h-3 w-3" />
                      )}
                      Add to Plan
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Course Detail Modal */}
      {(selectedDetail || detailLoading) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[88vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            {detailLoading || !selectedDetail ? (
              <div className="flex items-center justify-center p-12 text-sm text-slate-600">
                <Loader2 className="mr-2 h-5 w-5 animate-spin text-navy-700" />
                Loading course details...
              </div>
            ) : (
              <>
                <div className="flex items-start justify-between border-b border-slate-200 bg-navy-900 px-6 py-4 text-white">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge variant="blue">{selectedDetail.course.course_id}</StatusBadge>
                      <StatusBadge variant={selectedDetail.course.is_official !== false ? "emerald" : "amber"}>
                        {selectedDetail.course.source_status}
                      </StatusBadge>
                      {selectedDetail.course.category && (
                        <span className="text-xs text-blue-200">{selectedDetail.course.category}</span>
                      )}
                    </div>
                    <h3 className="mt-2 text-lg font-bold">{selectedDetail.course.title}</h3>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedDetail(null)}
                    className="rounded p-1 hover:bg-navy-800"
                  >
                    <X className="h-5 w-5" />
                  </button>
                </div>

                <div className="flex-1 space-y-5 overflow-y-auto p-6 text-sm">
                  <p className="leading-relaxed text-slate-700">{selectedDetail.course.description}</p>

                  <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-4">
                    <div>
                      <p className="text-slate-500">Difficulty</p>
                      <p className="font-bold text-navy-900">Level {selectedDetail.course.level}</p>
                    </div>
                    <div>
                      <p className="text-slate-500">Duration</p>
                      <p className="font-bold text-navy-900">{selectedDetail.course.hours} hours</p>
                    </div>
                    <div>
                      <p className="text-slate-500">Estimated Cost</p>
                      <p className="font-bold text-navy-900">
                        {selectedDetail.course.cost === 0 ? "Free (0 CU)" : `${selectedDetail.course.cost} CU`}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">Prerequisites</p>
                      <p className="font-bold text-navy-900">{selectedDetail.course.prerequisite_id || "None"}</p>
                    </div>
                  </div>

                  {selectedDetail.course.is_official === false && (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                      <strong>Curated Sample Notice:</strong> This course is part of the supplemental curated catalog (
                      <code>curated_courses_catalog.csv</code>) and is not an officially approved corporate catalogue course.
                    </div>
                  )}

                  {selectedDetail.course.skills_covered && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-navy-900">Skills Covered</p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {selectedDetail.course.skills_covered.map((s) => (
                          <StatusBadge key={s} variant="blue">
                            {s}
                          </StatusBadge>
                        ))}
                      </div>
                    </div>
                  )}

                  {selectedDetail.course.learning_objectives && selectedDetail.course.learning_objectives.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-navy-900">
                        Learning Objectives
                      </p>
                      <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-700">
                        {selectedDetail.course.learning_objectives.map((obj, idx) => (
                          <li key={idx}>{obj}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {selectedDetail.course.recommended_roles && selectedDetail.course.recommended_roles.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-navy-900">
                        Recommended Roles
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {selectedDetail.course.recommended_roles.map((r) => (
                          <StatusBadge key={r} variant="slate">
                            {r}
                          </StatusBadge>
                        ))}
                      </div>
                    </div>
                  )}

                  {selectedDetail.prerequisite_chain.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-navy-900">
                        Prerequisite Chain
                      </p>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {selectedDetail.prerequisite_chain.map((p) => (
                          <button
                            key={p.course_id}
                            type="button"
                            onClick={() => openCourseDetail(p.course_id)}
                            className="rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-navy-900 hover:bg-blue-100"
                          >
                            {p.course_id} – {p.title}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {selectedDetail.related_courses.length > 0 && (
                    <div>
                      <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-navy-900">
                        <Sparkles className="h-3.5 w-3.5 text-blue-600" />
                        Related Courses
                      </p>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        {selectedDetail.related_courses.map((rc) => (
                          <button
                            key={rc.course_id}
                            type="button"
                            onClick={() => openCourseDetail(rc.course_id)}
                            className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-left text-xs transition hover:border-navy-300"
                          >
                            <p className="font-semibold text-navy-900">
                              {rc.course_id} – {rc.title}
                            </p>
                            <p className="text-[11px] text-slate-500">
                              Level {rc.level} · {rc.hours}h · {rc.cost} CU
                            </p>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-6 py-4">
                  <button
                    type="button"
                    onClick={() => setSelectedDetail(null)}
                    className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
                  >
                    Close
                  </button>
                  {completedIds.has(selectedDetail.course.course_id) ? (
                    <StatusBadge variant="emerald">Already Completed by Employee</StatusBadge>
                  ) : activePlanIds.has(selectedDetail.course.course_id) ? (
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedDetail(null);
                        onNavigate("roadmap");
                      }}
                      className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-600"
                    >
                      In Roadmap — View Schedule →
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={planBusyId === selectedDetail.course.course_id}
                      onClick={() => handleAddToPlan(selectedDetail.course.course_id)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-navy-800 px-4 py-2 text-xs font-semibold text-white hover:bg-navy-700 disabled:opacity-50"
                    >
                      <PlusCircle className="h-4 w-4" />
                      Add to Learning Plan
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Course Comparison Modal */}
      {compareOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 bg-navy-900 px-6 py-4 text-white">
              <div>
                <h3 className="text-base font-bold">Side-by-Side Course Comparison</h3>
                <p className="text-xs text-blue-200">Comparing {compareCourses.length} selected courses</p>
              </div>
              <button type="button" onClick={() => setCompareOpen(false)} className="rounded p-1 hover:bg-navy-800">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="overflow-x-auto p-6">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-2.5">Attribute</th>
                    {compareCourses.map((c) => (
                      <th key={c.course_id} className="px-4 py-2.5 text-navy-900">
                        {c.course_id} – {c.title}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  <tr>
                    <td className="px-4 py-2.5 font-semibold">Source Status</td>
                    {compareCourses.map((c) => (
                      <td key={c.course_id} className="px-4 py-2.5">
                        <StatusBadge variant={c.is_official !== false ? "emerald" : "amber"}>
                          {c.source_status || "Official Corporate Catalogue"}
                        </StatusBadge>
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-semibold">Category</td>
                    {compareCourses.map((c) => (
                      <td key={c.course_id} className="px-4 py-2.5">{c.category || "—"}</td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-semibold">Primary Skill</td>
                    {compareCourses.map((c) => (
                      <td key={c.course_id} className="px-4 py-2.5">{c.skill}</td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-semibold">Difficulty Level</td>
                    {compareCourses.map((c) => (
                      <td key={c.course_id} className="px-4 py-2.5">Level {c.level}</td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-semibold">Duration</td>
                    {compareCourses.map((c) => (
                      <td key={c.course_id} className="px-4 py-2.5">{c.hours} hours</td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-semibold">Cost</td>
                    {compareCourses.map((c) => (
                      <td key={c.course_id} className="px-4 py-2.5">{c.cost === 0 ? "Free (0 CU)" : `${c.cost} CU`}</td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-semibold">Prerequisites</td>
                    {compareCourses.map((c) => (
                      <td key={c.course_id} className="px-4 py-2.5">{c.prerequisite_id || "None"}</td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-semibold">Description</td>
                    {compareCourses.map((c) => (
                      <td key={c.course_id} className="px-4 py-2.5 text-slate-600">{c.description}</td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="flex justify-between border-t border-slate-200 bg-slate-50 px-6 py-3">
              <button
                type="button"
                onClick={() => {
                  setCompareIds([]);
                  setCompareOpen(false);
                }}
                className="text-xs font-medium text-rose-700 hover:underline"
              >
                Clear Comparison
              </button>
              <button
                type="button"
                onClick={() => setCompareOpen(false)}
                className="rounded-lg bg-navy-800 px-4 py-1.5 text-xs font-semibold text-white"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
