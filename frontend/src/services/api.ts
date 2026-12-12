import type {
  AgentState,
  ChatResponse,
  CourseDetailResponse,
  CourseItem,
  DashboardOverviewResponse,
  DatasetStatusResponse,
  SavedPlanRecord,
} from "../types/api";

const API_BASE =
  (import.meta as unknown as { env?: { VITE_API_BASE_URL?: string } }).env?.VITE_API_BASE_URL || "/api";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options?.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const text = await res.text();
      if (text) {
        try {
          const body = JSON.parse(text);
          if (body?.detail) {
            detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
          }
        } catch {
          detail = `Server error (${res.status}): ${text.slice(0, 140)}`;
        }
      } else if (res.status >= 500) {
        detail = `Backend API unreachable or returned HTTP ${res.status}. Ensure the FastAPI backend is running on port 8000.`;
      }
    } catch {
      // ignore read failure
    }
    const err = new Error(detail) as Error & { status?: number };
    err.status = res.status;
    throw err;
  }
  return res.json() as Promise<T>;
}

export const api = {
  getDatasetStatus: () => request<DatasetStatusResponse>("/datasets/status"),
  getEmployees: () =>
    request<{
      employees: Array<{
        found: boolean;
        employee_id: string;
        skills: Record<string, number>;
        completed_courses: string[];
      }>;
    }>("/employees"),
  getEmployee: (employeeId: string) =>
    request<{
      found: boolean;
      employee_id: string;
      skills: Record<string, number>;
      completed_courses: string[];
      source: string;
    }>(`/employees/${encodeURIComponent(employeeId)}`),
  updateEmployeeSkill: (
    employeeId: string,
    payload: {
      session_id?: string | null;
      skill?: string;
      proficiency?: number;
      confirm_override?: boolean;
      clear_override?: boolean;
    }
  ) =>
    request<{
      updated: boolean;
      conflict: boolean;
      message?: string;
      conflict_detail?: {
        field: string;
        skill: string;
        user_stated_level: number;
        recorded_level: number;
        message: string;
      };
      recorded_skills: Record<string, number>;
      state: AgentState;
    }>(`/employees/${encodeURIComponent(employeeId)}/skills/update`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getRoles: () =>
    request<{
      roles: Array<{
        role: string;
        description: string;
        competencies: Array<{ skill: string; required_proficiency: number; matrix_order: number }>;
      }>;
    }>("/roles"),
  getCourses: (params?: {
    category?: string;
    skill?: string;
    level?: number;
    max_cost?: number;
    min_hours?: number;
    max_hours?: number;
    source_status?: string;
    search?: string;
    include_curated?: boolean;
  }) => {
    const qs = new URLSearchParams();
    if (params?.category) qs.set("category", params.category);
    if (params?.skill) qs.set("skill", params.skill);
    if (params?.level !== undefined) qs.set("level", String(params.level));
    if (params?.max_cost !== undefined) qs.set("max_cost", String(params.max_cost));
    if (params?.min_hours !== undefined) qs.set("min_hours", String(params.min_hours));
    if (params?.max_hours !== undefined) qs.set("max_hours", String(params.max_hours));
    if (params?.source_status) qs.set("source_status", params.source_status);
    if (params?.search) qs.set("search", params.search);
    if (params?.include_curated !== undefined) qs.set("include_curated", String(params.include_curated));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{
      courses: CourseItem[];
      categories: string[];
      skills: string[];
      count: number;
      total_catalog: number;
      official_count: number;
      curated_count: number;
    }>(`/courses${suffix}`);
  },
  getCourseDetail: (courseId: string) =>
    request<CourseDetailResponse>(`/courses/${encodeURIComponent(courseId)}`),
  getDashboardOverview: () => request<DashboardOverviewResponse>("/dashboard/overview"),
  addCourseToRoadmap: (sessionId: string, courseId: string) =>
    request<{ added: boolean; message: string; added_prerequisites: string[]; state: AgentState }>(
      "/advisory/roadmap/add-course",
      { method: "POST", body: JSON.stringify({ session_id: sessionId, course_id: courseId }) }
    ),
  removeCourseFromRoadmap: (sessionId: string, courseId: string) =>
    request<{ removed: boolean; message: string; state: AgentState }>(
      "/advisory/roadmap/remove-course",
      { method: "POST", body: JSON.stringify({ session_id: sessionId, course_id: courseId }) }
    ),
  getPolicy: () =>
    request<{
      policy: DatasetStatusResponse["policy"];
      sections: Array<{ section_id: string; title: string; content: string }>;
    }>("/policy"),
  analyzeAdvisory: (payload: {
    session_id?: string | null;
    employee_id?: string | null;
    employee_name?: string | null;
    target_role?: string | null;
    weekly_hours?: number | null;
    budget?: number | null;
    claimed_skills?: Record<string, number>;
    confirm_conflicts?: boolean;
  }) =>
    request<AgentState>("/advisory/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  saveRoadmap: (payload: {
    session_id?: string | null;
    employee_id: string;
    target_role: string;
    weekly_hours: number;
    budget: number;
    plan_type?: string;
    skill_overrides?: Record<string, number>;
  }) =>
    request<{
      saved: boolean;
      duplicate_prevented: boolean;
      plan_id: string;
      created_at: string;
      message: string;
    }>("/advisory/roadmap/save", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSavedRoadmaps: (employeeId?: string) =>
    request<{ plans: SavedPlanRecord[]; count: number }>(
      `/advisory/roadmap/saved${employeeId ? `?employee_id=${encodeURIComponent(employeeId)}` : ""}`
    ),
  createNewSession: () => request<AgentState>("/sessions/new", { method: "POST" }),
  resetSession: (sessionId: string) =>
    request<AgentState>(`/sessions/${encodeURIComponent(sessionId)}/reset`, { method: "POST" }),
  getSession: (sessionId: string) => request<AgentState>(`/sessions/${encodeURIComponent(sessionId)}`),
  sendChat: (sessionId: string | null, message: string) =>
    request<ChatResponse>("/chat", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, message }),
    }),
  clearChat: (sessionId: string) =>
    request<{ cleared: boolean; state: AgentState }>("/chat/clear", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    }),
};
