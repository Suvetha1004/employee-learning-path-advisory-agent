export interface SkillComparison {
  skill: string;
  current_proficiency: number;
  current_label: string;
  required_proficiency: number;
  required_label: string;
  gap: number;
  gap_severity: "High" | "Moderate" | "Met";
  matrix_order: number;
  priority_rank?: number | null;
  why_required: string;
}

export interface CourseItem {
  course_id: string;
  title: string;
  category?: string;
  description?: string;
  skill: string;
  skills_covered?: string[];
  level: number;
  hours: number;
  cost: number;
  prerequisite_id: string | null;
  learning_objectives?: string[];
  recommended_roles?: string[];
  source_status?: string;
  is_official?: boolean;
  is_custom_added?: boolean;
  priority_rank?: number;
  skill_gap?: number;
  is_prerequisite_addon?: boolean;
  recommendation_reason?: string;
  exclusion_reason?: string;
  sequence_order?: number;
  phase?: string;
  start_week?: number;
  end_week?: number;
  expected_outcome?: string;
}

export interface CourseDetailResponse {
  found: boolean;
  course: CourseItem;
  prerequisite_chain: CourseItem[];
  related_courses: CourseItem[];
}

export interface DashboardOverviewResponse {
  total_employees: number;
  official_courses_count: number;
  curated_courses_count: number;
  roles_count: number;
  saved_plans_count: number;
  employees_directory: Array<{
    employee_id: string;
    skills: Record<string, number>;
    skills_count: number;
    avg_proficiency: number;
    completed_courses: string[];
    completed_count: number;
    saved_plans_count: number;
    progress_pct: number;
  }>;
  skills_distribution: Array<{
    skill: string;
    employees_count: number;
    avg_proficiency: number;
  }>;
  recent_activities: Array<{
    type: string;
    id: string;
    title: string;
    detail: string;
    timestamp: string;
  }>;
  saved_plans: SavedPlanRecord[];
}

export interface PrerequisiteValidationItem {
  course_id: string;
  course_title: string;
  skill: string;
  level: number;
  required_prerequisite: string | null;
  required_prerequisite_title: string | null;
  status: string;
  missing_prerequisite: string | null;
  reason: string;
  available: boolean;
}

export interface ConstraintEvaluation {
  total_hours: number;
  total_cost: number;
  requested_weekly_hours: number;
  effective_weekly_hours: number;
  hours_capped: boolean;
  hours_notice: string | null;
  estimated_weeks: number;
  max_duration_weeks: number;
  max_hours_allowed: number;
  requested_budget: number;
  effective_budget: number;
  annual_budget_cap: number;
  budget_capped: boolean;
  budget_notice: string | null;
  remaining_budget: number;
  within_budget: boolean;
  within_time: boolean;
  all_constraints_satisfied: boolean;
  budget_status: string;
  time_status: string;
  currency_unit: string;
}

export interface RoadmapPlan {
  type: "full" | "reduced";
  courses: CourseItem[];
  total_courses: number;
  total_hours: number;
  total_cost: number;
  estimated_weeks: number;
  excluded_courses: CourseItem[];
  uncovered_gaps: Array<{ skill: string; gap: number; reason: string; priority_rank?: number }>;
  constraints: ConstraintEvaluation;
  reason?: string;
}

export interface WorkflowTraceStep {
  step: number;
  node: string;
  outcome: string;
  detail: string;
}

export interface MissingQuestion {
  field: string;
  question: string;
}

export interface ConflictItem {
  field: string;
  skill: string;
  user_stated_level: number;
  recorded_level: number;
  message: string;
}

export interface AgentState {
  session_id: string;
  employee_id: string | null;
  employee_name: string | null;
  employee_info: Record<string, unknown>;
  current_skills: Record<string, number>;
  claimed_skills: Record<string, number>;
  confirmed_skill_overrides: Record<string, number>;
  completed_courses: string[];
  target_role: string | null;
  identified_skill_gaps: SkillComparison[];
  skill_comparisons: SkillComparison[];
  recommended_courses: CourseItem[];
  prerequisite_validation: PrerequisiteValidationItem[];
  available_weekly_hours: number | null;
  effective_weekly_hours: number | null;
  available_budget: number | null;
  effective_budget_cap: number | null;
  estimated_total_hours: number;
  estimated_total_cost: number;
  estimated_weeks: number;
  current_workflow_stage: string;
  session_status?: "Initializing" | "Ready" | "Processing" | "Completed" | "Failed";
  route_taken: string;
  workflow_trace: WorkflowTraceStep[];
  missing_info_questions: MissingQuestion[];
  conflicts_detected: ConflictItem[];
  retrieval_quality: Record<string, unknown>;
  full_roadmap: RoadmapPlan | null;
  reduced_roadmap: RoadmapPlan | null;
  final_roadmap: RoadmapPlan | null;
  unavailable_skills: Array<{ skill: string; message: string; gap: number }>;
  assumptions: string[];
  warnings: string[];
  saved_plan_id: string | null;
  custom_added_courses?: string[];
  messages: Array<{
    role: "user" | "assistant";
    content: string;
    timestamp: string;
    metadata?: Record<string, unknown>;
  }>;
}

export interface DatasetStatusResponse {
  valid: boolean;
  files_status: Record<string, { loaded: boolean; rows?: number; pages?: number; document_id?: string; error?: string }>;
  warnings: string[];
  errors: string[];
  employees: string[];
  roles: string[];
  courses_count: number;
  policy: {
    document_id: string;
    currency_unit: string;
    annual_budget_cap: number;
    min_weekly_hours: number;
    max_weekly_hours: number;
    max_duration_weeks: number;
    certification_requires_assessment: boolean;
    no_guarantee_statement: string;
  };
  test_scenarios: Array<Record<string, string>>;
}

export interface SavedPlanRecord {
  plan_id: string;
  employee_id: string;
  target_role: string;
  mode: string;
  weekly_hours: number;
  budget: number;
  total_hours: number;
  total_cost: number;
  estimated_weeks: number;
  courses: CourseItem[];
  assumptions: string[];
  created_at: string;
}

export interface ChatResponse {
  session_id: string;
  reply: string;
  mode: string;
  mode_label: string;
  config_notice?: string | null;
  llm_used: boolean;
  sources: string[];
  guardrail_triggered: boolean;
  suggested_questions: string[];
  suggested_links?: Array<{ label: string; page: string }>;
  state: AgentState;
}
