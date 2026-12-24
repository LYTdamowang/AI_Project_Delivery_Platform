import type { ArtifactContent, CodexSettings, OverviewPage, Project, ProjectStatus } from './types';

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

export function createTask(
  projectId: number,
  payload: { name: string; task_type: string; priority?: number },
): Promise<unknown> {
  return request(`${BASE}/tasks`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ project_id: projectId, ...payload }),
  });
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

export function updateCodexSettings(
  payload: Partial<{
    auth_mode: string;
    cli_path: string;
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
