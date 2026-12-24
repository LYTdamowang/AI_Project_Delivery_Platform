import { FormEvent, useEffect, useState } from 'react';
import {
  cancelTask,
  createArtifact,
  createTask,
  fetchEvents,
  fetchProjectStatus,
  pauseTask,
  resumeTask,
} from '../api';
import type { ArtifactItem, EventItem, ProjectStatus, TaskItem } from '../types';
import ArtifactViewer from '../components/ArtifactViewer';
import Drawer from '../components/Drawer';
import EventTimeline from '../components/EventTimeline';
import {
  DOCUMENT_TYPES,
  STAGES,
  STATUS_LABELS,
  TASK_STATUS_LABELS,
  TASK_TYPES,
  documentTypeLabel,
  formatTime,
  stageLabel,
  statusTone,
  taskTypeLabel,
  technologyTypeLabel,
} from '../utils';

function stageClass(stageKey: string, current: string): string {
  if (current === 'cancelled') return 'stage-pending';
  const curIndex = STAGES.findIndex((s) => s.key === current);
  const idx = STAGES.findIndex((s) => s.key === stageKey);
  if (idx < curIndex) return 'stage-done';
  if (idx === curIndex) return 'stage-current';
  return 'stage-pending';
}

const RECENT_EVENTS_SHOWN = 8;

export default function ProjectDashboard({ projectId }: { projectId: number }) {
  const [status, setStatus] = useState<ProjectStatus | null>(null);
  const [error, setError] = useState('');
  const [liveEvents, setLiveEvents] = useState<EventItem[]>([]);

  // 悬浮抽屉状态
  const [selectedArtifact, setSelectedArtifact] = useState<ArtifactItem | null>(null);
  const [selectedTask, setSelectedTask] = useState<TaskItem | null>(null);
  const [showAllEvents, setShowAllEvents] = useState(false);
  const [allEvents, setAllEvents] = useState<EventItem[] | null>(null);

  // 新建任务表单
  const [taskName, setTaskName] = useState('');
  const [taskType, setTaskType] = useState('development');

  // 登记产物表单
  const [showArtifactForm, setShowArtifactForm] = useState(false);
  const [docType, setDocType] = useState('requirements');
  const [docName, setDocName] = useState('');
  const [docPath, setDocPath] = useState('');
  const [docStage, setDocStage] = useState('');

  const load = () => {
    fetchProjectStatus(projectId)
      .then(setStatus)
      .catch((e) => setError(String(e)));
  };

  useEffect(() => {
    setStatus(null);
    setError('');
    setLiveEvents([]);
    setSelectedArtifact(null);
    setSelectedTask(null);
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
      setSelectedTask(null);
    } catch (e) {
      setError(String(e));
    }
  };

  const onCreateTask = async (e: FormEvent) => {
    e.preventDefault();
    if (!taskName.trim()) return;
    try {
      await createTask(projectId, { name: taskName.trim(), task_type: taskType });
      setTaskName('');
      load();
    } catch (err) {
      setError(String(err));
    }
  };

  const onCreateArtifact = async (e: FormEvent) => {
    e.preventDefault();
    if (!docName.trim() || !docPath.trim()) return;
    try {
      await createArtifact(projectId, {
        document_type: docType,
        document_name: docName.trim(),
        file_path: docPath.trim(),
        stage: docStage || undefined,
      });
      setDocName('');
      setDocPath('');
      setShowArtifactForm(false);
      load();
    } catch (err) {
      setError(String(err));
    }
  };

  const openAllEvents = () => {
    setShowAllEvents(true);
    setAllEvents(null);
    fetchEvents(projectId, 100)
      .then(setAllEvents)
      .catch((e) => setError(String(e)));
  };

  if (error && !status) return <div className="error">{error}</div>;
  if (!status) return <p>加载中…</p>;

  const { project, tasks, task_list, agent_runs, artifacts, recent_events } = status;

  // 合并初始事件与实时增量（按 id 去重）
  const merged = new Map<number, EventItem>();
  for (const e of [...liveEvents, ...recent_events]) merged.set(e.id, e);
  const events = Array.from(merged.values()).sort((a, b) => b.id - a.id);

  return (
    <div>
      <a href="#/" className="btn btn-secondary btn-sm back-btn">← 返回项目总览</a>

      <div className="dashboard-header">
        <h2>{project.name}</h2>
        <span className={`badge tone-${statusTone(project.status)}`}>
          {STATUS_LABELS[project.status] ?? project.status}
        </span>
        <span className="live-dot" title="实时事件已连接">实时</span>
      </div>
      <div className="dashboard-sub">
        <span>项目 ID {project.id}</span>
        <span>技术类型 {technologyTypeLabel(project.technology_type)}</span>
        <span>创建于 <span className="time-chip">{formatTime(project.created_at)}</span></span>
        <span>更新于 <span className="time-chip">{formatTime(project.updated_at)}</span></span>
        <span>工作区 <span className="mono">{project.project_path ?? '—'}</span></span>
      </div>
      {error && <div className="error">{error}</div>}

      <section className="panel">
        <h3>阶段进度</h3>
        <ol className="stepper">
          {STAGES.map((s) => (
            <li key={s.key} className={stageClass(s.key, project.status)}>
              {s.label}
            </li>
          ))}
        </ol>
      </section>

      <section className="kpi-grid">
        <div className="kpi tone-accent">
          <div className="kpi-value">{tasks.total}</div>
          <div className="kpi-label">任务总数</div>
        </div>
        <div className="kpi tone-good">
          <div className="kpi-value">{tasks.completed}</div>
          <div className="kpi-label">已完成任务</div>
        </div>
        <div className={`kpi${tasks.failed > 0 ? ' tone-critical' : ''}`}>
          <div className={`kpi-value${tasks.failed > 0 ? ' danger' : ''}`}>{tasks.failed}</div>
          <div className="kpi-label">失败任务</div>
        </div>
        <div className="kpi tone-violet">
          <div className="kpi-value">{agent_runs.total}</div>
          <div className="kpi-label">Agent 执行</div>
        </div>
      </section>

      <div className="dashboard-grid">
        <div className="dashboard-main">
          {/* 任务：主操作区（限高滚动，点击看详情抽屉） */}
          <section className="panel">
            <div className="panel-header">
              <h3>任务</h3>
              <form onSubmit={onCreateTask} className="inline-form">
                <input
                  value={taskName}
                  onChange={(e) => setTaskName(e.target.value)}
                  placeholder="新任务名称"
                />
                <select value={taskType} onChange={(e) => setTaskType(e.target.value)}>
                  {TASK_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
                <button type="submit" className="btn btn-primary">添加任务</button>
              </form>
            </div>
            {task_list.length === 0 ? (
              <p className="muted">暂无任务，用右上角表单添加</p>
            ) : (
              <div className="task-list panel-scroll">
                {task_list.map((t) => (
                  <div key={t.id} className="task-item clickable" onClick={() => setSelectedTask(t)}>
                    <div className="task-info">
                      <div className="task-name">{t.name}</div>
                      <div className="task-meta">
                        <span>#{t.id}</span>
                        <span>{taskTypeLabel(t.task_type)}</span>
                        <span>创建于 <span className="time-chip">{formatTime(t.created_at)}</span></span>
                      </div>
                    </div>
                    <span className={`task-status task-status-${t.status}`}>
                      {TASK_STATUS_LABELS[t.status] ?? t.status}
                    </span>
                    <div className="task-actions" onClick={(e) => e.stopPropagation()}>
                      {(t.status === 'pending' || t.status === 'running') && (
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => runTaskAction(pauseTask, t.id)}
                        >
                          暂停
                        </button>
                      )}
                      {t.status === 'paused' && (
                        <button
                          className="btn btn-primary btn-sm"
                          onClick={() => runTaskAction(resumeTask, t.id)}
                        >
                          恢复
                        </button>
                      )}
                      {t.status !== 'completed' && t.status !== 'cancelled' && (
                        <button
                          className="btn btn-danger btn-sm"
                          onClick={() => runTaskAction(cancelTask, t.id)}
                        >
                          取消
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* 文档与产物：主操作区（限高滚动，点击弹抽屉查看） */}
          <section className="panel">
            <div className="panel-header">
              <h3>文档与产物</h3>
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => setShowArtifactForm((v) => !v)}
              >
                {showArtifactForm ? '收起' : '+ 登记产物'}
              </button>
            </div>
            {showArtifactForm && (
              <form onSubmit={onCreateArtifact} className="artifact-form">
                <select value={docType} onChange={(e) => setDocType(e.target.value)}>
                  {DOCUMENT_TYPES.map((d) => (
                    <option key={d.value} value={d.value}>
                      {d.label}
                    </option>
                  ))}
                </select>
                <input
                  value={docName}
                  onChange={(e) => setDocName(e.target.value)}
                  placeholder="文档名称"
                />
                <input
                  value={docPath}
                  onChange={(e) => setDocPath(e.target.value)}
                  placeholder="文件路径（相对项目工作区，如 docs/req.md）"
                />
                <input
                  value={docStage}
                  onChange={(e) => setDocStage(e.target.value)}
                  placeholder="阶段（可选）"
                />
                <button type="submit" className="btn btn-primary btn-sm">登记</button>
              </form>
            )}
            {artifacts.length === 0 ? (
              <p className="muted">暂无产物，点「+ 登记产物」添加</p>
            ) : (
              <div className="artifact-grid panel-scroll">
                {artifacts.map((a) => (
                  <div
                    key={a.id}
                    className="artifact-card"
                    onClick={() => setSelectedArtifact(a)}
                  >
                    <div className={`doc-type doc-type-${a.document_type}`}>
                      {documentTypeLabel(a.document_type)}
                    </div>
                    <div className="artifact-name">{a.document_name}</div>
                    <div className="artifact-path">{a.file_path}</div>
                    {a.stage && <div className="artifact-stage">阶段: {stageLabel(a.stage)}</div>}
                    <div className="artifact-time">
                      登记于 <span className="time-chip">{formatTime(a.created_at)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        <aside className="dashboard-side">
          <section className="panel">
            <div className="panel-header">
              <h3>最近事件</h3>
              <button className="btn btn-secondary btn-sm" onClick={openAllEvents}>
                查看全部
              </button>
            </div>
            <div className="panel-scroll">
              <EventTimeline events={events.slice(0, RECENT_EVENTS_SHOWN)} />
            </div>
          </section>
        </aside>
      </div>

      {/* 悬浮抽屉：产物详情 */}
      {selectedArtifact && (
        <Drawer title={selectedArtifact.document_name} onClose={() => setSelectedArtifact(null)}>
          <ArtifactViewer artifact={selectedArtifact} />
        </Drawer>
      )}

      {/* 悬浮抽屉：任务详情 */}
      {selectedTask && (
        <Drawer title={selectedTask.name} onClose={() => setSelectedTask(null)}>
          <div className="detail-grid">
            <div className="detail-label">ID</div>
            <div>#{selectedTask.id}</div>
            <div className="detail-label">类型</div>
            <div>{taskTypeLabel(selectedTask.task_type)}</div>
            <div className="detail-label">状态</div>
            <div>
              <span className={`task-status task-status-${selectedTask.status}`}>
                {TASK_STATUS_LABELS[selectedTask.status] ?? selectedTask.status}
              </span>
            </div>
            <div className="detail-label">优先级</div>
            <div>{selectedTask.priority}</div>
            <div className="detail-label">创建时间</div>
            <div><span className="time-chip">{formatTime(selectedTask.created_at)}</span></div>
            <div className="detail-label">开始时间</div>
            <div><span className="time-chip">{formatTime(selectedTask.started_at)}</span></div>
            <div className="detail-label">完成时间</div>
            <div><span className="time-chip">{formatTime(selectedTask.completed_at)}</span></div>
          </div>
          <div className="drawer-actions">
            {(selectedTask.status === 'pending' || selectedTask.status === 'running') && (
              <button
                className="btn btn-secondary"
                onClick={() => runTaskAction(pauseTask, selectedTask.id)}
              >
                暂停
              </button>
            )}
            {selectedTask.status === 'paused' && (
              <button
                className="btn btn-primary"
                onClick={() => runTaskAction(resumeTask, selectedTask.id)}
              >
                恢复
              </button>
            )}
            {selectedTask.status !== 'completed' && selectedTask.status !== 'cancelled' && (
              <button
                className="btn btn-danger"
                onClick={() => runTaskAction(cancelTask, selectedTask.id)}
              >
                取消任务
              </button>
            )}
          </div>
        </Drawer>
      )}

      {/* 悬浮抽屉：全部事件 */}
      {showAllEvents && (
        <Drawer title="全部事件" onClose={() => setShowAllEvents(false)}>
          {allEvents === null ? (
            <p className="muted">加载中…</p>
          ) : (
            <EventTimeline events={allEvents} />
          )}
        </Drawer>
      )}
    </div>
  );
}
