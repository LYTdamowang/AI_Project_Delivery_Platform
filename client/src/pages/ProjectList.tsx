import { FormEvent, useEffect, useState } from 'react';
import { createProject, fetchProjectsOverview } from '../api';
import type { OverviewPage } from '../types';
import { formatTime, STAGES, STATUS_LABELS } from '../utils';

const PAGE_SIZE = 4;

const PRIORITY_LABELS: Record<string, string> = {
  low: '低',
  normal: '普通',
  high: '高',
  critical: '紧急',
};

function stageProgress(status: string): number {
  if (status === 'cancelled') return 0;
  const idx = STAGES.findIndex((s) => s.key === status);
  if (idx < 0) return 0;
  return Math.round((idx / (STAGES.length - 1)) * 100);
}

export default function ProjectList() {
  const [data, setData] = useState<OverviewPage | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [name, setName] = useState('');

  const load = (p: number) => {
    setLoading(true);
    fetchProjectsOverview(p, PAGE_SIZE)
      .then((res) => {
        setData(res);
        // 若当前页超出总页数（如删项目后），回退到最后一页
        if (res.total_pages > 0 && p > res.total_pages) setPage(res.total_pages);
      })
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load(page);
  }, [page]);

  const onCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      await createProject({ name: name.trim() });
      setName('');
      setPage(1);
      load(1);
    } catch (err) {
      setError(String(err));
    }
  };

  const projects = data?.items ?? [];

  return (
    <div>
      <div className="toolbar">
        <h2>项目总览</h2>
        <form onSubmit={onCreate} className="inline-form">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="新项目名称"
          />
          <button type="submit">新建项目</button>
        </form>
      </div>
      {error && <div className="error">{error}</div>}
      {loading ? (
        <p>加载中…</p>
      ) : projects.length === 0 ? (
        <p className="muted">暂无项目</p>
      ) : (
        <>
          <div className="project-grid">
            {projects.map((p) => (
              <a key={p.id} className="project-card" href={`#/projects/${p.id}`}>
                <div className="card-top">
                  <span className="card-title">{p.name}</span>
                  <span className={`badge status-${p.status}`}>
                    {STATUS_LABELS[p.status] ?? p.status}
                  </span>
                </div>
                {p.description && <div className="card-desc">{p.description}</div>}
                <div className="card-meta">
                  <span>ID {p.id}</span>
                  {p.customer && <span>客户 {p.customer}</span>}
                  {p.technology_type && <span>{p.technology_type}</span>}
                  <span>优先级 {PRIORITY_LABELS[p.priority] ?? p.priority}</span>
                </div>
                <div className="progress-row">
                  <div className="progress-bar">
                    <div
                      className="progress-fill"
                      style={{ width: `${stageProgress(p.status)}%` }}
                    />
                  </div>
                  <span className="progress-label">
                    {STATUS_LABELS[p.status] ?? p.status}
                  </span>
                </div>
                <div className="card-stats">
                  <span>任务 {p.task_completed}/{p.task_total}</span>
                  <span>失败 {p.task_failed}</span>
                  <span>产物 {p.artifact_count}</span>
                  <span>执行 {p.agent_run_count}</span>
                </div>
                <div className="card-event">
                  {p.latest_event ? (
                    <>
                      <span className="event-type">{p.latest_event.event_type}</span>{' '}
                      {p.latest_event.message}
                    </>
                  ) : (
                    <span className="muted">暂无事件</span>
                  )}
                </div>
                <div className="card-footer">
                  <span className="muted">创建于 {formatTime(p.created_at)}</span>
                  <span className="enter-link">查看仪表盘 →</span>
                </div>
              </a>
            ))}
          </div>

          {data && data.total_pages > 1 && (
            <div className="pagination">
              <button disabled={page <= 1} onClick={() => setPage(page - 1)}>
                ← 上一页
              </button>
              <span className="page-info">
                第 {data.page} / {data.total_pages} 页 · 共 {data.total} 个项目
              </span>
              <button disabled={page >= data.total_pages} onClick={() => setPage(page + 1)}>
                下一页 →
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
