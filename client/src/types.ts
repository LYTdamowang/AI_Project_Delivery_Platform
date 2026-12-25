export interface Project {
  id: number;
  name: string;
  description: string | null;
  customer: string | null;
  status: string;
  priority: string;
  technology_type: string | null;
  project_path: string | null;
  git_repository: string | null;
  needs_human_review: boolean;
  human_reviewed: boolean;
  created_at: string | null;
  updated_at: string | null;
  completed_at: string | null;
}

export interface ProjectOverview {
  id: number;
  name: string;
  description: string | null;
  customer: string | null;
  status: string;
  priority: string;
  technology_type: string | null;
  needs_human_review: boolean;
  created_at: string | null;
  updated_at: string | null;
  task_total: number;
  task_completed: number;
  task_failed: number;
  artifact_count: number;
  agent_run_count: number;
  latest_event: {
    event_type: string;
    message: string | null;
    severity: string;
    created_at: string | null;
  } | null;
}

export interface OverviewPage {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: ProjectOverview[];
}

export interface ArtifactItem {
  id: number;
  document_type: string;
  document_name: string;
  file_path: string;
  stage: string | null;
  version: string;
  created_at: string | null;
}

export interface EventItem {
  id: number;
  event_type: string;
  severity: string;
  message: string | null;
  task_id: number | null;
  agent_run_id: number | null;
  created_at: string | null;
}

export interface TaskItem {
  id: number;
  name: string;
  task_type: string;
  status: string;
  priority: number;
  depends_on?: number[];
  stage: string | null;
  requires_review: boolean;
  files_scope: string[];
  acceptance: string[];
  reject_reason: string | null;
  created_at: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface AgentRunItem {
  id: number;
  task_id: number;
  agent_type: string;
  run_type: string;
  status: string;
  input_tokens: number;
  output_tokens: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface RunLogEntry {
  ts?: string;
  level?: string;
  kind?: string;
  message?: string;
  details?: Record<string, unknown>;
}

export interface RunLogsResponse {
  run_id: number;
  task_id: number;
  project_id: number;
  status: string;
  total: number;
  entries: RunLogEntry[];
}

export interface ProjectMetrics {
  project_id: number;
  status: string;
  delivery_duration_seconds: number;
  task_total: number;
  task_completed: number;
  task_failed: number;
  task_review: number;
  task_completion_rate: number;
  human_interventions: number;
  rework_count: number;
  first_pass_test_rate: number | null;
  doc_completeness_rate: number;
  covered_doc_types: string[];
  missing_doc_types: string[];
  template_reused: boolean;
  total_runs: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
}

export interface DriveStepResult {
  project_id: number;
  status: string;
  created_task_ids: number[];
  started_task_ids: number[];
  advanced: boolean;
  awaiting_review: boolean;
  stage_check: StageCheck;
}

export interface ProjectStatus {
  project: Project;
  driver_running?: boolean;
  tasks: {
    total: number;
    pending: number;
    running: number;
    completed: number;
    failed: number;
    review?: number;
    paused?: number;
    cancelled?: number;
  };
  task_list: TaskItem[];
  agent_runs: {
    total: number;
    running: number;
    completed: number;
    failed: number;
  };
  recent_runs?: AgentRunItem[];
  artifacts: ArtifactItem[];
  recent_events: EventItem[];
}

export interface ArtifactContent {
  id: number;
  document_name: string;
  document_type: string;
  file_path: string;
  resolved_path: string | null;
  exists: boolean;
  content: string | null;
}

export interface StageCheckItem {
  condition: string;
  passed: boolean;
  detail: string;
}

export interface StageCheck {
  status: string;
  is_review_state: boolean;
  next_states: string[];
  target: string | null;
  checks: StageCheckItem[];
  can_advance: boolean;
}

export interface CodexSettings {
  auth_mode: string;
  cli_path: string;
  executor: string;
  approval_policy: string;
  max_concurrency: number;
  api_key_configured: boolean;
  status: {
    installed: boolean;
    authenticated: boolean;
    version?: string;
    message: string;
  };
}

export interface CodexTestResult {
  ok: boolean;
  installed: boolean;
  authenticated: boolean;
  version: string;
  executor: string;
  reply: string;
  rate_limits?: Record<string, unknown> | null;
  error: string;
  detail: string;
}

export interface QuotaBucket {
  runs: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
}

export interface CodexQuotaDashboard {
  active_runs: number;
  max_concurrency: number;
  live_rate_limits: {
    available: boolean;
    message: string;
    data: Record<string, unknown> | null;
  };
  today: QuotaBucket;
  last_7d: QuotaBucket;
  total: QuotaBucket;
  by_project: {
    project_id: number;
    project_name: string;
    runs: number;
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
  }[];
  quota_hit_count: number;
  recent_quota_hits: {
    id: number;
    project_id: number;
    project_name: string;
    task_id: number | null;
    message: string | null;
    created_at: string | null;
  }[];
}

export interface ApprovalRequestItem {
  approval_id: string;
  run_id: number;
  project_id: number;
  task_id: number;
  method: string;
  params: Record<string, unknown>;
  created_at: string;
}

export interface TaskReviewChangedFile {
  path: string;
  exists: boolean;
  is_binary: boolean;
  truncated: boolean;
  content: string | null;
}

export interface TaskReviewPreview {
  task_id: number;
  task_name: string;
  status: string;
  stage: string | null;
  files_scope: string[];
  acceptance: string[];
  changed_files: TaskReviewChangedFile[];
  latest_run: {
    id: number;
    agent_type: string;
    status: string;
    input_tokens: number;
    output_tokens: number;
    output_summary: string;
  } | null;
}
