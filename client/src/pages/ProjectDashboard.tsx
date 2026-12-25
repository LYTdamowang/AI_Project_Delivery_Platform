import { ChangeEvent, FormEvent, useEffect, useRef, useState } from 'react';
import {
  acceptTask,
  advanceProject,
  cancelTask,
  createArtifact,
  createTask,
  driveProject,
  fetchEvents,
  fetchPendingApprovals,
  fetchProjectMetrics,
  fetchProjectStatus,
  fetchStageCheck,
  generateDeliveryPackage,
  pauseTask,
  recoverProject,
  rejectTask,
  resolveApproval,
  resumeTask,
  reviewProject,
  submitRequirementText,
  uploadRequirementFile,
} from '../api';
import type {
  AgentRunItem,
  ApprovalRequestItem,
  ArtifactItem,
  EventItem,
  ProjectMetrics,
  ProjectStatus,
  StageCheck,
  TaskItem,
} from '../types';
import ArtifactViewer from '../components/ArtifactViewer';
import Drawer from '../components/Drawer';
import EventTimeline from '../components/EventTimeline';
import RunLogDrawer from '../components/RunLogDrawer';
import TaskDagView from '../components/TaskDagView';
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

function checkConditionLabel(condition: string): string {
  const prefix = '已登记产物: ';
  if (condition.startsWith(prefix)) {
    return prefix + documentTypeLabel(condition.slice(prefix.length));
  }
  return condition;
}

export default function ProjectDashboard({ projectId }: { projectId: number }) {
  const [status, setStatus] = useState<ProjectStatus | null>(null);
  const [error, setError] = useState('');
  const [liveEvents, setLiveEvents] = useState<EventItem[]>([]);
  const [liveState, setLiveState] = useState<'connecting' | 'connected' | 'disconnected'>('connecting');
  const lastEventIdRef = useRef(0);
  const [stageCheck, setStageCheck] = useState<StageCheck | null>(null);
  const [metrics, setMetrics] = useState<ProjectMetrics | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRequestItem[]>([]);
  const [actionMsg, setActionMsg] = useState('');
  const [driving, setDriving] = useState(false);

  // 需求输入
  const [reqText, setReqText] = useState('');
  const [reqMsg, setReqMsg] = useState('');

  // 视图切换
  const [taskView, setTaskView] = useState<'list' | 'dag'>('list');
  const [artifactView, setArtifactView] = useState<'all' | 'grouped'>('all');

  // 悬浮抽屉状态
  const [selectedArtifact, setSelectedArtifact] = useState<ArtifactItem | null>(null);
  const [selectedTask, setSelectedTask] = useState<TaskItem | null>(null);
  const [selectedRun, setSelectedRun] = useState<AgentRunItem | null>(null);
  const [showAllEvents, setShowAllEvents] = useState(false);
  const [allEvents, setAllEvents] = useState<EventItem[] | null>(null);

  // 新建任务表单
  const [taskName, setTaskName] = useState('');
  const [taskType, setTaskType] = useState('development');
  const [showTaskAdvanced, setShowTaskAdvanced] = useState(false);
  const [taskStage, setTaskStage] = useState('');
  const [taskScope, setTaskScope] = useState('');
  const [taskDeps, setTaskDeps] = useState('');
  const [taskRequiresReview, setTaskRequiresReview] = useState(false);

  // 登记产物表单
  const [showArtifactForm, setShowArtifactForm] = useState(false);
  const [docType, setDocType] = useState('requirements');
  const [docName, setDocName] = useState('');
  const [docPath, setDocPath] = useState('');
  const [docStage, setDocStage] = useState('');

  const load = () => {
    fetchProjectStatus(projectId)
      .then((res) => {
        setStatus(res);
        const maxId = res.recent_events.reduce((m, e) => Math.max(m, e.id), 0);
        if (maxId > lastEventIdRef.current) lastEventIdRef.current = maxId;
      })
      .catch((e) => setError(String(e)));
    fetchStageCheck(projectId)
      .then(setStageCheck)
      .catch(() => setStageCheck(null));
    fetchProjectMetrics(projectId)
      .then(setMetrics)
      .catch(() => setMetrics(null));
    fetchPendingApprovals(projectId)
      .then(setApprovals)
      .catch(() => setApprovals([]));
  };

  const onResolveApproval = async (
    approvalId: string,
    decision: 'accept' | 'acceptForSession' | 'decline',
  ) => {
    setError('');
    try {
      await resolveApproval(approvalId, decision);
      setActionMsg(
        decision === 'decline' ? '已拒绝该高风险操作' : '已批准，Codex 继续执行',
      );
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  useEffect(() => {
    setStatus(null);
    setError('');
    setLiveEvents([]);
    lastEventIdRef.current = 0;
    setSelectedArtifact(null);
    setSelectedTask(null);
    setSelectedRun(null);
    setStageCheck(null);
    setMetrics(null);
    setReqMsg('');
    setActionMsg('');
    load();
  }, [projectId]);

  const onDrive = async (useMock: boolean) => {
    setDriving(true);
    setError('');
    setActionMsg('');
    try {
      const res = await driveProject(projectId, useMock);
      if (res.awaiting_review) {
        setActionMsg(`当前处于「${stageLabel(res.status)}」，等待人工验收通过或打回`);
      } else if (res.advanced) {
        setActionMsg(`已自动推进到「${stageLabel(res.status)}」（执行 ${res.started_task_ids.length} 个任务）`);
      } else {
        setActionMsg(
          `已执行一步（新建 ${res.created_task_ids.length} 个任务，运行 ${res.started_task_ids.length} 个任务）`,
        );
      }
      load();
    } catch (e) {
      setError(String(e));
    } finally {
      setDriving(false);
    }
  };

  const onRecover = async () => {
    setError('');
    try {
      const res = await recoverProject(projectId);
      setActionMsg(`已恢复 ${res.recovered_task_ids.length} 个失败任务`);
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  const onGenerateDelivery = async () => {
    setError('');
    try {
      const res = await generateDeliveryPackage(projectId);
      setActionMsg(`已生成交付包：${res.zip_path}`);
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  const onAdvance = async (target?: string) => {
    setError('');
    try {
      await advanceProject(projectId, target);
      load();
    } catch (e) {
      setError(String(e));
      load();
    }
  };

  const onReview = async (approved: boolean) => {
    setError('');
    try {
      await reviewProject(projectId, approved);
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  const onSubmitReq = async () => {
    if (!reqText.trim()) return;
    setError('');
    try {
      await submitRequirementText(projectId, reqText.trim());
      setReqText('');
      setReqMsg('需求文本已保存并登记为产物');
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  const onReqFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError('');
    try {
      await uploadRequirementFile(projectId, file);
      setReqMsg(`需求文档已上传：${file.name}`);
      load();
    } catch (err) {
      setError(String(err));
    } finally {
      e.target.value = '';
    }
  };

  // 实时事件（SSE）：仅在切换项目时建立连接，避免每次刷新页面状态都断开重连
  useEffect(() => {
    setLiveState('connecting');
    const es = new EventSource(
      `/api/v1/stream/events?project_id=${projectId}&after_id=${lastEventIdRef.current}`,
    );
    es.onopen = () => setLiveState('connected');
    es.onerror = () => setLiveState('disconnected');
    es.onmessage = (ev) => {
      try {
        const item = JSON.parse(ev.data) as EventItem;
        if (item.id > lastEventIdRef.current) lastEventIdRef.current = item.id;
        setLiveState('connected');
        setLiveEvents((prev) =>
          prev.some((x) => x.id === item.id) ? prev : [item, ...prev].slice(0, 50),
        );
        if (item.event_type === 'approval.required' || item.event_type === 'approval.resolved') {
          fetchPendingApprovals(projectId)
            .then(setApprovals)
            .catch(() => {});
        }
      } catch {
        /* 忽略非 JSON 消息 */
      }
    };
    return () => es.close();
  }, [projectId]);

  const runTaskAction = async (action: (id: number) => Promise<unknown>, id: number) => {
    setError('');
    try {
      await action(id);
      load();
      setSelectedTask(null);
    } catch (e) {
      setError(String(e));
    }
  };

  const onRejectTask = async (task: TaskItem) => {
    const reason = window.prompt('打回原因（将作为下次执行的提示）', '');
    if (reason === null) return;
    setError('');
    try {
      await rejectTask(task.id, reason);
      setSelectedTask(null);
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  const onCreateTask = async (e: FormEvent) => {
    e.preventDefault();
    if (!taskName.trim()) return;
    setError('');
    try {
      const files_scope = taskScope
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const depends_on = taskDeps
        .split(',')
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isInteger(n) && n > 0);
      await createTask(projectId, {
        name: taskName.trim(),
        task_type: taskType,
        stage: taskStage || undefined,
        requires_review: taskRequiresReview || undefined,
        files_scope: files_scope.length > 0 ? files_scope : undefined,
        depends_on: depends_on.length > 0 ? depends_on : undefined,
      });
      setTaskName('');
      setTaskStage('');
      setTaskScope('');
      setTaskDeps('');
      setTaskRequiresReview(false);
      load();
    } catch (err) {
      setError(String(err));
    }
  };

  const onCreateArtifact = async (e: FormEvent) => {
    e.preventDefault();
    if (!docName.trim() || !docPath.trim()) return;
    setError('');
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
  const recentRuns = status.recent_runs ?? [];

  // 按阶段分组产物（供「按阶段分组」视图）
  const groupedArtifacts = (() => {
    const groups = new Map<string, ArtifactItem[]>();
    for (const a of artifacts) {
      const key = a.stage || 'unassigned';
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key)!.push(a);
    }
    const order = [...STAGES.map((s) => s.key), 'unassigned'];
    return Array.from(groups.entries()).sort((a, b) => {
      const ia = order.indexOf(a[0]);
      const ib = order.indexOf(b[0]);
      return (ia < 0 ? 999 : ia) - (ib < 0 ? 999 : ib);
    });
  })();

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
        <span
          className={`live-dot${liveState === 'connected' ? '' : liveState === 'connecting' ? ' is-connecting' : ' is-off'}`}
          title={liveState === 'connected' ? '实时事件已连接' : liveState === 'connecting' ? '正在连接实时事件' : '实时事件已断开，正在重连'}
        >
          {liveState === 'connected' ? '实时' : liveState === 'connecting' ? '连接中' : '已断开'}
        </span>
      </div>
      <div className="dashboard-sub">
        <span>项目 ID {project.id}</span>
        <span>技术类型 {technologyTypeLabel(project.technology_type)}</span>
        <span>创建于 <span className="time-chip">{formatTime(project.created_at)}</span></span>
        <span>更新于 <span className="time-chip">{formatTime(project.updated_at)}</span></span>
        <span>工作区 <span className="mono">{project.project_path ?? '—'}</span></span>
      </div>
      {error && <div className="error">{error}</div>}

      {approvals.length > 0 && (
        <section className="panel approval-banner">
          <div className="panel-header">
            <h3>待人工审批的高风险操作（{approvals.length}）</h3>
          </div>
          <div className="approval-list">
            {approvals.map((a) => (
              <div key={a.approval_id} className="approval-item">
                <div className="approval-info">
                  <div className="mono">
                    <strong>{a.method}</strong> · 任务 #{a.task_id} · Run #{a.run_id}
                  </div>
                  <pre className="run-log-details">{JSON.stringify(a.params, null, 2)}</pre>
                </div>
                <div className="approval-actions">
                  <button
                    className="btn btn-primary btn-sm"
                    onClick={() => onResolveApproval(a.approval_id, 'accept')}
                  >
                    批准本次
                  </button>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => onResolveApproval(a.approval_id, 'acceptForSession')}
                  >
                    本会话自动批准
                  </button>
                  <button
                    className="btn btn-danger btn-sm"
                    onClick={() => onResolveApproval(a.approval_id, 'decline')}
                  >
                    拒绝
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="panel">
        <div className="panel-header">
          <h3>阶段进度</h3>
          <div className="stage-actions">
            {project.status !== 'completed' && project.status !== 'cancelled' && (
              <>
                <button
                  className="btn btn-primary btn-sm"
                  disabled={driving}
                  onClick={() => onDrive(false)}
                >
                  {driving ? '执行中…' : '用当前执行器执行一步'}
                </button>
                <button
                  className="btn btn-secondary btn-sm"
                  disabled={driving}
                  onClick={() => onDrive(true)}
                >
                  Mock 闭环演练
                </button>
              </>
            )}
            {tasks.failed > 0 && (
              <button className="btn btn-secondary btn-sm" onClick={onRecover}>
                恢复失败任务
              </button>
            )}
            <button className="btn btn-secondary btn-sm" onClick={onGenerateDelivery}>
              生成交付包
            </button>
            {stageCheck && (
              stageCheck.is_review_state ? (
                <>
                  <button
                    className="btn btn-primary btn-sm"
                    onClick={() => onReview(true)}
                  >
                    通过并进入下一阶段
                  </button>
                  <button
                    className="btn btn-danger btn-sm"
                    onClick={() => onReview(false)}
                  >
                    打回重做
                  </button>
                </>
              ) : stageCheck.next_states.length > 1 ? (
                stageCheck.next_states.map((s) => (
                  <button
                    key={s}
                    className="btn btn-secondary btn-sm"
                    onClick={() => onAdvance(s)}
                  >
                    进入{stageLabel(s)}
                  </button>
                ))
              ) : (
                <button
                  className="btn btn-secondary btn-sm"
                  disabled={!stageCheck.can_advance}
                  onClick={() => onAdvance(stageCheck.target ?? undefined)}
                >
                  推进到下一阶段
                  {stageCheck.target ? `：${stageLabel(stageCheck.target)}` : ''}
                </button>
              )
            )}
          </div>
        </div>
        {actionMsg && <div className="success" style={{ marginBottom: 10 }}>{actionMsg}</div>}
        <ol className="stepper">
          {STAGES.map((s) => (
            <li key={s.key} className={stageClass(s.key, project.status)}>
              {s.label}
            </li>
          ))}
        </ol>
        {stageCheck && stageCheck.checks.length > 0 && (
          <div className="gate-checks">
            <div className="gate-title">
              下一阶段验收条件
              {stageCheck.target ? `（${stageLabel(stageCheck.target)}）` : ''}
            </div>
            <ul>
              {stageCheck.checks.map((c, i) => (
                <li key={i} className={c.passed ? 'gate-ok' : 'gate-bad'}>
                  <span className="gate-icon">{c.passed ? '✓' : '✗'}</span>
                  {checkConditionLabel(c.condition)}
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <section className="kpi-grid">
        <div className="kpi tone-accent">
          <div className="kpi-value">{tasks.total}</div>
          <div className="kpi-label">
            任务总数
            {((tasks.review ?? 0) > 0 || (tasks.paused ?? 0) > 0) && (
              <span>
                （待验收 {tasks.review ?? 0} / 暂停 {tasks.paused ?? 0}）
              </span>
            )}
          </div>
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

      {metrics && (
        <section className="panel metrics-bar">
          <div className="metrics-grid">
            <div className="metric-item">
              <span className="metric-label">文档完整率</span>
              <strong>{Math.round(metrics.doc_completeness_rate * 100)}%</strong>
            </div>
            <div className="metric-item">
              <span className="metric-label">任务完成率</span>
              <strong>{Math.round(metrics.task_completion_rate * 100)}%</strong>
            </div>
            <div className="metric-item">
              <span className="metric-label">人工介入</span>
              <strong>{metrics.human_interventions} 次</strong>
            </div>
            <div className="metric-item">
              <span className="metric-label">返工次数</span>
              <strong>{metrics.rework_count} 次</strong>
            </div>
            <div className="metric-item">
              <span className="metric-label">总 Token</span>
              <strong>{metrics.total_tokens}</strong>
            </div>
          </div>
        </section>
      )}

      <div className="dashboard-grid">
        <div className="dashboard-main">
          {/* 需求输入：文本 + 文档 */}
          <section className="panel">
            <div className="panel-header">
              <h3>需求输入</h3>
              <label className="btn btn-secondary btn-sm file-btn">
                上传需求文档
                <input
                  type="file"
                  style={{ display: 'none' }}
                  onChange={onReqFileChange}
                />
              </label>
            </div>
            <textarea
              className="req-textarea"
              rows={4}
              value={reqText}
              onChange={(e) => setReqText(e.target.value)}
              placeholder="粘贴客户需求描述，或点击右上角上传需求文档（md / txt / docx / pdf）"
            />
            <div className="req-actions">
              <button
                className="btn btn-primary btn-sm"
                onClick={onSubmitReq}
                disabled={!reqText.trim()}
              >
                保存需求文本
              </button>
              {reqMsg && <span className="muted">{reqMsg}</span>}
            </div>
          </section>

          {/* 任务：主操作区（列表 / DAG 依赖图切换） */}
          <section className="panel">
            <div className="panel-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <h3>任务</h3>
                <div className="segmented">
                  <button
                    type="button"
                    className={`btn btn-sm ${taskView === 'list' ? 'btn-primary' : 'btn-secondary'}`}
                    onClick={() => setTaskView('list')}
                  >
                    列表
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${taskView === 'dag' ? 'btn-primary' : 'btn-secondary'}`}
                    onClick={() => setTaskView('dag')}
                  >
                    DAG 图
                  </button>
                </div>
              </div>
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
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setShowTaskAdvanced((v) => !v)}
                >
                  {showTaskAdvanced ? '收起' : '高级'}
                </button>
                <button type="submit" className="btn btn-primary">添加任务</button>
              </form>
            </div>
            {showTaskAdvanced && (
              <div className="artifact-form">
                <input
                  value={taskStage}
                  onChange={(e) => setTaskStage(e.target.value)}
                  placeholder="所属阶段（如 developing）"
                />
                <input
                  value={taskScope}
                  onChange={(e) => setTaskScope(e.target.value)}
                  placeholder="files_scope（逗号分隔，如 src/api/）"
                />
                <input
                  value={taskDeps}
                  onChange={(e) => setTaskDeps(e.target.value)}
                  placeholder="前置依赖任务 ID（逗号分隔）"
                />
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
                  <input
                    type="checkbox"
                    checked={taskRequiresReview}
                    onChange={(e) => setTaskRequiresReview(e.target.checked)}
                  />
                  需人工验收
                </label>
              </div>
            )}
            {task_list.length === 0 ? (
              <p className="muted">暂无任务，用右上角表单添加或点击「自动执行当前阶段」</p>
            ) : taskView === 'dag' ? (
              <TaskDagView tasks={task_list} onSelectTask={setSelectedTask} />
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

          {/* 文档与产物：主操作区（支持全部 / 按阶段分组切换） */}
          <section className="panel">
            <div className="panel-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <h3>文档与产物</h3>
                <div className="segmented">
                  <button
                    type="button"
                    className={`btn btn-sm ${artifactView === 'all' ? 'btn-primary' : 'btn-secondary'}`}
                    onClick={() => setArtifactView('all')}
                  >
                    全部
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${artifactView === 'grouped' ? 'btn-primary' : 'btn-secondary'}`}
                    onClick={() => setArtifactView('grouped')}
                  >
                    按阶段分组
                  </button>
                </div>
              </div>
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
            ) : artifactView === 'grouped' ? (
              <div className="panel-scroll artifact-groups">
                {groupedArtifacts.map(([stageKey, items]) => (
                  <div key={stageKey} className="artifact-group">
                    <div className="artifact-group-title">
                      {stageKey === 'unassigned' ? '未指定阶段' : stageLabel(stageKey)}（{items.length}）
                    </div>
                    <div className="artifact-grid">
                      {items.map((a) => (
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
                          <div className="artifact-time">
                            登记于 <span className="time-chip">{formatTime(a.created_at)}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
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

          <section className="panel">
            <div className="panel-header">
              <h3>Agent 执行记录</h3>
              <span className="muted" style={{ fontSize: 12 }}>点击查看日志</span>
            </div>
            {recentRuns.length === 0 ? (
              <p className="muted">暂无执行记录</p>
            ) : (
              <div className="run-list panel-scroll">
                {recentRuns.map((r) => (
                  <div
                    key={r.id}
                    className="run-item clickable"
                    onClick={() => setSelectedRun(r)}
                  >
                    <div className="run-item-top">
                      <span className="mono">#{r.id} · {r.agent_type}</span>
                      <span className={`task-status task-status-${r.status}`}>{r.status}</span>
                    </div>
                    <div className="run-item-meta">
                      <span>任务 #{r.task_id}</span>
                      <span>{r.input_tokens + r.output_tokens} tok</span>
                      <span className="time-chip">{formatTime(r.started_at)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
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
            {selectedTask.stage && (
              <>
                <div className="detail-label">阶段</div>
                <div>{stageLabel(selectedTask.stage)}</div>
              </>
            )}
            {selectedTask.files_scope.length > 0 && (
              <>
                <div className="detail-label">文件范围</div>
                <div className="mono">{selectedTask.files_scope.join('、')}</div>
              </>
            )}
            {selectedTask.acceptance.length > 0 && (
              <>
                <div className="detail-label">验收标准</div>
                <div>{selectedTask.acceptance.join('；')}</div>
              </>
            )}
            {selectedTask.reject_reason && (
              <>
                <div className="detail-label">打回原因</div>
                <div>{selectedTask.reject_reason}</div>
              </>
            )}
            <div className="detail-label">创建时间</div>
            <div><span className="time-chip">{formatTime(selectedTask.created_at)}</span></div>
            <div className="detail-label">开始时间</div>
            <div><span className="time-chip">{formatTime(selectedTask.started_at)}</span></div>
            <div className="detail-label">完成时间</div>
            <div><span className="time-chip">{formatTime(selectedTask.completed_at)}</span></div>
          </div>
          <div className="drawer-actions">
            {selectedTask.status === 'review' && (
              <button
                className="btn btn-primary"
                onClick={() => runTaskAction(acceptTask, selectedTask.id)}
              >
                通过
              </button>
            )}
            {(selectedTask.status === 'review' ||
              selectedTask.status === 'completed' ||
              selectedTask.status === 'failed') && (
              <button className="btn btn-danger" onClick={() => onRejectTask(selectedTask)}>
                打回重做
              </button>
            )}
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
            {selectedTask.status !== 'completed' &&
              selectedTask.status !== 'cancelled' &&
              selectedTask.status !== 'review' && (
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

      {/* 悬浮抽屉：Agent 执行日志 */}
      {selectedRun && (
        <RunLogDrawer run={selectedRun} onClose={() => setSelectedRun(null)} />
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
