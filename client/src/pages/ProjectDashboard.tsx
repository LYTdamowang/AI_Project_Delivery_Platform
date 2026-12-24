import { useEffect, useState } from 'react';
import { fetchProjectStatus } from '../api';
import type { ArtifactItem, ProjectStatus } from '../types';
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

  useEffect(() => {
    setStatus(null);
    setError('');
    fetchProjectStatus(projectId)
      .then(setStatus)
      .catch((e) => setError(String(e)));
  }, [projectId]);

  if (error) return <div className="error">{error}</div>;
  if (!status) return <p>加载中…</p>;

  const { project, tasks, agent_runs, artifacts, recent_events } = status;

  return (
    <div>
      <a href="#/" className="back">← 返回项目列表</a>

      <div className="dashboard-header">
        <h2>{project.name}</h2>
        <span className={`badge status-${project.status}`}>
          {STATUS_LABELS[project.status] ?? project.status}
        </span>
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
        <EventTimeline events={recent_events} />
      </section>
    </div>
  );
}
