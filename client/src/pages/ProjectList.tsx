import { FormEvent, useEffect, useState } from 'react';
import { createProject, fetchProjectsOverview } from '../api';
import type { OverviewPage } from '../types';
import {
  eventTypeLabel,
  formatTime,
  STAGES,
  STATUS_LABELS,
  statusTone,
  technologyTypeLabel,
} from '../utils';

const PAGE_SIZE = 4;

const PRIORITY_LABELS: Record<string, string> = {
  low: '低',
  normal: '普通',
  high: '高',
  critical: '紧急',
};

function stageIndex(status: string): number {
  const idx = STAGES.findIndex((s) => s.key === status);
  return idx < 0 ? 0 : idx;
}

function stageProgress(status: string): number {
  if (status === 'cancelled') return 0;
  return Math.round((stageIndex(status) / (STAGES.length - 1)) * 100);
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
          <button type="submit" className="btn btn-primary">新建项目</button>
        </form>
      </div>
      {error && <div className="error">{error}</div>}
      {loading ? (
        <p className="muted">加载中…</p>
      ) : projects.length === 0 ? (
        <p className="muted">暂无项目</p>
      ) : (
        <>
          <div className="project-grid">
            {projects.map((p) => (
              <a key={p.id} className="project-card" href={`#/projects/${p.id}`}>
                <div className="card-top">
                  <div className="card-title-wrap">
                    <span className="card-title">{p.name}</span>
                    {p.customer && <span className="card-customer">客户 · {p.customer}</span>}
                  </div>
                  <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                    {p.needs_human_review && (
                      <span className="badge tone-warning">待人工确认</span>
                    )}
                    <span className={`badge tone-${statusTone(p.status)}`}>
                      {STATUS_LABELS[p.status] ?? p.status}
                    </span>
                  </div>
                </div>

                {p.description && <p className="card-desc">{p.description}</p>}

                <div className="card-meta">
                  <span className="meta-chip">#{p.id}</span>
                  {p.technology_type && (
                    <span className="meta-chip accent">
                      {technologyTypeLabel(p.technology_type)}
                    </span>
                  )}
                  <span className={`meta-chip priority-${p.priority}`}>
                    优先级 {PRIORITY_LABELS[p.priority] ?? p.priority}
                  </span>
                </div>

                <div className="card-progress">
                  <div className="card-progress-head">
                    <span>阶段进度</span>
                    <strong>
                      {STATUS_LABELS[p.status] ?? p.status} ·{' '}
                      {p.status === 'cancelled' ? '—' : `${stageIndex(p.status) + 1}/${STAGES.length}`}
                    </strong>
                  </div>
                  <div className="progress-track">
                    <div
                      className="progress-fill"
                      style={{ width: `${stageProgress(p.status)}%` }}
                    />
                  </div>
                </div>

                <div className="card-stats">
                  <div className="card-stat">
                    <div className="card-stat-value tone-accent">
                      {p.task_completed}/{p.task_total}
                    </div>
                    <div className="card-stat-label">任务完成</div>
                  </div>
                  <div className="card-stat">
                    <div className={`card-stat-value${p.task_failed > 0 ? ' danger' : ''}`}>
                      {p.task_failed}
                    </div>
                    <div className="card-stat-label">失败任务</div>
                  </div>
                  <div className="card-stat">
                    <div className="card-stat-value tone-good">{p.artifact_count}</div>
                    <div className="card-stat-label">产物</div>
                  </div>
                  <div className="card-stat">
                    <div className="card-stat-value tone-violet">{p.agent_run_count}</div>
                    <div className="card-stat-label">Agent 执行</div>
                  </div>
                </div>

                <div className="card-event">
                  {p.latest_event ? (
                    <>
                      <span className={`severity-dot severity-${p.latest_event.severity}`} />
                      <span className="event-type" title={p.latest_event.event_type}>
                        {eventTypeLabel(p.latest_event.event_type)}
                      </span>
                      <span className="event-message">{p.latest_event.message}</span>
                      <span className="event-time time-chip">{formatTime(p.latest_event.created_at)}</span>
                    </>
                  ) : (
                    <span className="muted">暂无事件</span>
                  )}
                </div>

                <div className="card-footer">
                  <span className="card-time">
                    更新于 <span className="time-chip">{formatTime(p.updated_at ?? p.created_at)}</span>
                  </span>
                  <span className="enter-link">查看仪表盘 →</span>
                </div>
              </a>
            ))}
          </div>

          {data && data.total_pages > 1 && (
            <div className="pagination">
              <button
                className="btn btn-secondary"
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
              >
                ← 上一页
              </button>
              <span className="page-info">
                第 {data.page} / {data.total_pages} 页 · 共 {data.total} 个项目
              </span>
              <button
                className="btn btn-secondary"
                disabled={page >= data.total_pages}
                onClick={() => setPage(page + 1)}
              >
                下一页 →
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
