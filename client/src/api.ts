import type {
  ApprovalRequestItem,
  ArtifactContent,
  CodexQuotaDashboard,
  CodexSettings,
  CodexTestResult,
  DriveStepResult,
  OverviewPage,
  Project,
  ProjectMetrics,
  ProjectStatus,
  RunLogsResponse,
  StageCheck,
  TaskReviewPreview,
} from './types';

const BASE = '/api/v1';

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export function fetchProjects(): Promise<Project[]> {
  return request<Project[]>(`${BASE}/projects`);
}

export function fetchProjectsOverview(page = 1, pageSize = 4): Promise<OverviewPage> {
  return request<OverviewPage>(`${BASE}/projects/overview?page=${page}&page_size=${pageSize}`);
}

export function createProject(payload: {
  name: string;
  customer?: string;
  priority?: string;
}): Promise<Project> {
  return request<Project>(`${BASE}/projects`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function fetchProjectStatus(projectId: number): Promise<ProjectStatus> {
  return request<ProjectStatus>(`${BASE}/projects/${projectId}/status`);
}

export function fetchArtifactContent(artifactId: number): Promise<ArtifactContent> {
  return request<ArtifactContent>(`${BASE}/artifacts/${artifactId}/content`);
}

export function fetchEvents(projectId: number, limit = 100): Promise<import('./types').EventItem[]> {
  return request(`${BASE}/events?project_id=${projectId}&limit=${limit}`);
}

export function pauseTask(taskId: number): Promise<unknown> {
  return request(`${BASE}/tasks/${taskId}/pause`, { method: 'POST' });
}

export function resumeTask(taskId: number): Promise<unknown> {
  return request(`${BASE}/tasks/${taskId}/resume`, { method: 'POST' });
}

export function cancelTask(taskId: number): Promise<unknown> {
  return request(`${BASE}/tasks/${taskId}/cancel`, { method: 'POST' });
}

export function acceptTask(taskId: number, autoContinue = false): Promise<unknown> {
  return request(`${BASE}/tasks/${taskId}/accept?auto_continue=${autoContinue}`, {
    method: 'POST',
  });
}

export function rejectTask(
  taskId: number,
  reason: string,
  autoContinue = false,
): Promise<unknown> {
  return request(`${BASE}/tasks/${taskId}/reject?auto_continue=${autoContinue}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reason }),
  });
}

export function fetchTaskReviewPreview(taskId: number): Promise<TaskReviewPreview> {
  return request<TaskReviewPreview>(`${BASE}/tasks/${taskId}/review-preview`);
}

export function createTask(
  projectId: number,
  payload: {
    name: string;
    task_type: string;
    priority?: number;
    stage?: string;
    requires_review?: boolean;
    files_scope?: string[];
    depends_on?: number[];
  },
): Promise<unknown> {
  return request(`${BASE}/tasks`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ project_id: projectId, ...payload }),
  });
}

// ─── V1.0 闭环驱动 / 恢复 / 交付 / 指标 / 日志 ───────────────────────────────

export function driveProject(projectId: number, useMock = true): Promise<DriveStepResult> {
  return request<DriveStepResult>(`${BASE}/projects/${projectId}/drive?use_mock=${useMock}`, {
    method: 'POST',
  });
}

export function startProjectDrive(
  projectId: number,
  useMock = false,
): Promise<{ project_id: number; started: boolean; running: boolean }> {
  return request(`${BASE}/projects/${projectId}/drive/start?use_mock=${useMock}`, {
    method: 'POST',
  });
}

export function stopProjectDrive(
  projectId: number,
): Promise<{ project_id: number; stopped: boolean; running: boolean }> {
  return request(`${BASE}/projects/${projectId}/drive/stop`, { method: 'POST' });
}

export function recoverProject(
  projectId: number,
): Promise<{ project_id: number; recovered_task_ids: number[] }> {
  return request(`${BASE}/projects/${projectId}/recover`, { method: 'POST' });
}

export function generateDeliveryPackage(
  projectId: number,
): Promise<{ project_id: number; files: string[]; zip_path: string; artifact_ids: number[] }> {
  return request(`${BASE}/projects/${projectId}/delivery-package`, { method: 'POST' });
}

export function fetchProjectMetrics(projectId: number): Promise<ProjectMetrics> {
  return request<ProjectMetrics>(`${BASE}/projects/${projectId}/metrics`);
}

export function fetchRunLogs(runId: number, offset = 0, limit = 200): Promise<RunLogsResponse> {
  return request<RunLogsResponse>(`${BASE}/agents/${runId}/logs?offset=${offset}&limit=${limit}`);
}

export function createArtifact(
  projectId: number,
  payload: {
    document_type: string;
    document_name: string;
    file_path: string;
    stage?: string;
  },
): Promise<unknown> {
  const params = new URLSearchParams({
    project_id: String(projectId),
    document_type: payload.document_type,
    document_name: payload.document_name,
    file_path: payload.file_path,
  });
  if (payload.stage) params.set('stage', payload.stage);
  return request(`${BASE}/artifacts?${params.toString()}`, { method: 'POST' });
}

export function fetchCodexSettings(): Promise<CodexSettings> {
  return request<CodexSettings>(`${BASE}/settings/codex`);
}

// ─── 阶段验收与推进（V0.5 修正设计）──────────────────────────────────────────

export function fetchStageCheck(projectId: number): Promise<StageCheck> {
  return request<StageCheck>(`${BASE}/projects/${projectId}/stage-check`);
}

export function advanceProject(projectId: number, target?: string): Promise<unknown> {
  const query = target ? `?target=${encodeURIComponent(target)}` : '';
  return request(`${BASE}/projects/${projectId}/advance${query}`, { method: 'POST' });
}

export function reviewProject(projectId: number, approved: boolean): Promise<unknown> {
  return request(`${BASE}/projects/${projectId}/review?approved=${approved}`, { method: 'POST' });
}

export function submitRequirementText(projectId: number, text: string): Promise<unknown> {
  return request(`${BASE}/projects/${projectId}/requirement`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
}

export function uploadRequirementFile(projectId: number, file: File): Promise<unknown> {
  const form = new FormData();
  form.append('file', file);
  return request(`${BASE}/projects/${projectId}/requirement/upload`, {
    method: 'POST',
    body: form,
  });
}

export function updateCodexSettings(
  payload: Partial<{
    auth_mode: string;
    cli_path: string;
    executor: string;
    approval_policy: string;
    max_concurrency: number;
    api_key: string;
  }>,
): Promise<CodexSettings> {
  return request<CodexSettings>(`${BASE}/settings/codex`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function testCodexConnection(runPing = false): Promise<CodexTestResult> {
  return request<CodexTestResult>(`${BASE}/settings/codex/test?run_ping=${runPing}`, {
    method: 'POST',
  });
}

export function fetchCodexQuota(): Promise<CodexQuotaDashboard> {
  return request<CodexQuotaDashboard>(`${BASE}/settings/codex/quota`);
}

export function fetchPendingApprovals(projectId?: number): Promise<ApprovalRequestItem[]> {
  const query = projectId !== undefined ? `?project_id=${projectId}` : '';
  return request<ApprovalRequestItem[]>(`${BASE}/approvals${query}`);
}

export function resolveApproval(
  approvalId: string,
  decision: 'accept' | 'acceptForSession' | 'decline',
): Promise<unknown> {
  return request(`${BASE}/approvals/${encodeURIComponent(approvalId)}/resolve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision }),
  });
}
