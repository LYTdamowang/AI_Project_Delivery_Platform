import { useEffect, useState } from 'react';
import { cancelTask, fetchProjectStatus, pauseTask, resumeTask } from '../api';
import type { ArtifactItem, EventItem, ProjectStatus, TaskItem } from '../types';
import ArtifactViewer from '../components/ArtifactViewer';
import EventTimeline from '../components/EventTimeline';
import { STAGES, STATUS_LABELS } from '../utils';

function stageClass(stageKey: string, current: string): string {
  if (current === 'cancelled') return 'stage-pending';
  const curIndex = STAGES.findIndex((s) => s.key === current);
  const idx = STAGES.findIndex((s) => s.key === stageKey);
  if (idx < curIndex) return 'stage-done';
  if (idx === curIndex) return 'stage-current';
  return 'stage-pending';
}

export default function ProjectDashboard({ projectId }: { projectId: number }) {
  const [status, setStatus] = useState<ProjectStatus | null>(null);
  const [error, setError] = useState('');
  const [selectedArtifact, setSelectedArtifact] = useState<ArtifactItem | null>(null);
  const [liveEvents, setLiveEvents] = useState<EventItem[]>([]);

  const load = () => {
    fetchProjectStatus(projectId)
      .then(setStatus)
      .catch((e) => setError(String(e)));
  };

  useEffect(() => {
    setStatus(null);
    setError('');
    setLiveEvents([]);
    load();
  }, [projectId]);

  // 实时事件（SSE）：连接后只接收比当前最新事件更新的增量
  useEffect(() => {
    if (!status) return;
    const maxId = status.recent_events.reduce((m, e) => Math.max(m, e.id), 0);
    const es = new EventSource(`/api/v1/stream/events?project_id=${projectId}&after_id=${maxId}`);
    es.onmessage = (ev) => {
      try {
        const item = JSON.parse(ev.data) as EventItem;
        setLiveEvents((prev) =>
          prev.some((x) => x.id === item.id) ? prev : [item, ...prev].slice(0, 50),
        );
      } catch {
        /* 忽略非 JSON 消息 */
      }
    };
    return () => es.close();
  }, [projectId, status]);

  const runTaskAction = async (action: (id: number) => Promise<unknown>, id: number) => {
    try {
      await action(id);
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  if (error) return <div className="error">{error}</div>;
  if (!status) return <p>加载中…</p>;

  const { project, tasks, task_list, agent_runs, artifacts, recent_events } = status;

  // 合并初始事件与实时增量（按 id 去重）
  const merged = new Map<number, EventItem>();
  for (const e of [...liveEvents, ...recent_events]) merged.set(e.id, e);
  const events = Array.from(merged.values()).sort((a, b) => b.id - a.id);

  return (
    <div>
      <a href="#/" className="back">← 返回项目列表</a>

      <div className="dashboard-header">
        <h2>{project.name}</h2>
        <span className={`badge status-${project.status}`}>
          {STATUS_LABELS[project.status] ?? project.status}
        </span>
        <span className="live-dot" title="实时事件已连接">● 实时</span>
      </div>
      <p className="muted">
        项目 ID: {project.id} · 技术类型: {project.technology_type ?? '未设置'} · 工作区:{' '}
        {project.project_path ?? '—'}
      </p>

      <section>
        <h3>阶段进度</h3>
        <ol className="stepper">
          {STAGES.map((s) => (
            <li key={s.key} className={stageClass(s.key, project.status)}>
              {s.label}
            </li>
          ))}
        </ol>
      </section>

      <section className="stats">
        <div className="stat">
          <div className="stat-num">{tasks.total}</div>
          <div>任务总数</div>
        </div>
        <div className="stat">
          <div className="stat-num">{tasks.completed}</div>
          <div>已完成任务</div>
        </div>
        <div className="stat">
          <div className="stat-num">{tasks.failed}</div>
          <div>失败任务</div>
        </div>
        <div className="stat">
          <div className="stat-num">{agent_runs.total}</div>
          <div>Agent 执行</div>
        </div>
      </section>

      <section>
        <h3>任务</h3>
        {task_list.length === 0 ? (
          <p className="muted">暂无任务</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>名称</th>
                <th>类型</th>
                <th>状态</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {task_list.map((t: TaskItem) => (
                <tr key={t.id}>
                  <td>{t.id}</td>
                  <td>{t.name}</td>
                  <td>{t.task_type}</td>
                  <td>{t.status}</td>
                  <td className="actions">
                    {(t.status === 'pending' || t.status === 'running') && (
                      <button onClick={() => runTaskAction(pauseTask, t.id)}>暂停</button>
                    )}
                    {t.status === 'paused' && (
                      <button onClick={() => runTaskAction(resumeTask, t.id)}>恢复</button>
                    )}
                    {t.status !== 'completed' && t.status !== 'cancelled' && (
                      <button onClick={() => runTaskAction(cancelTask, t.id)}>取消</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section>
        <h3>文档与产物</h3>
        {artifacts.length === 0 ? (
          <p className="muted">暂无产物</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>类型</th>
                <th>名称</th>
                <th>路径</th>
                <th>阶段</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {artifacts.map((a) => (
                <tr
                  key={a.id}
                  className={selectedArtifact?.id === a.id ? 'clickable selected' : 'clickable'}
                  onClick={() => setSelectedArtifact(a)}
                >
                  <td>{a.document_type}</td>
                  <td>{a.document_name}</td>
                  <td>{a.file_path}</td>
                  <td>{a.stage ?? '—'}</td>
                  <td>查看</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {selectedArtifact && (
          <ArtifactViewer artifact={selectedArtifact} onClose={() => setSelectedArtifact(null)} />
        )}
      </section>

      <section>
        <h3>最近事件</h3>
        <EventTimeline events={events} />
      </section>
    </div>
  );
}
