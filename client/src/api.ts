import type { ArtifactContent, OverviewPage, Project, ProjectStatus } from './types';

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

export function pauseTask(taskId: number): Promise<unknown> {
  return request(`${BASE}/tasks/${taskId}/pause`, { method: 'POST' });
}

export function resumeTask(taskId: number): Promise<unknown> {
  return request(`${BASE}/tasks/${taskId}/resume`, { method: 'POST' });
}

export function cancelTask(taskId: number): Promise<unknown> {
  return request(`${BASE}/tasks/${taskId}/cancel`, { method: 'POST' });
}
