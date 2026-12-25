import { ChangeEvent, FormEvent, useEffect, useRef, useState } from 'react';
import {
  acceptTask,
  cancelTask,
  createArtifact,
  createTask,
  fetchEvents,
  fetchPendingApprovals,
  fetchProjectMetrics,
  fetchProjectStatus,
  fetchStageCheck,
  fetchTaskReviewPreview,
  generateDeliveryPackage,
  pauseTask,
  recoverProject,
  rejectTask,
  resolveApproval,
  resumeTask,
  reviewProject,
  startProjectDrive,
  stopProjectDrive,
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
  TaskReviewPreview,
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

const REJECT_PRESETS = [
  '为所有函数和核心逻辑补充详细中文注释',
  '补充边界条件与异常测试',
  '精简实现并提升可读性',
  '补齐接口与文档说明',
];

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
  const loadRef = useRef<() => void>(() => {});
  const reloadTimerRef = useRef<number | null>(null);
  const [stageCheck, setStageCheck] = useState<StageCheck | null>(null);
  const [metrics, setMetrics] = useState<ProjectMetrics | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRequestItem[]>([]);
  const [reviewPreviews, setReviewPreviews] = useState<Record<number, TaskReviewPreview>>({});
  const [actionMsg, setActionMsg] = useState('');
  const [driving, setDriving] = useState(false);
  const [busyTaskId, setBusyTaskId] = useState<number | null>(null);
  const [rejectModalTask, setRejectModalTask] = useState<TaskItem | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [submittingReject, setSubmittingReject] = useState(false);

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
  loadRef.current = load;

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
    setReviewPreviews({});
    setReqMsg('');
    setActionMsg('');
    load();
  }, [projectId]);

  // 自动拉取待评审小任务的变更文件与汇报预览
  const reviewTaskIdsKey = (status?.task_list ?? [])
    .filter((t) => t.status === 'review')
    .map((t) => t.id)
    .join(',');
  useEffect(() => {
    if (!reviewTaskIdsKey) return;
    const ids = reviewTaskIdsKey.split(',').map(Number).filter((n) => n > 0);
    for (const tid of ids) {
      fetchTaskReviewPreview(tid)
        .then((preview) => {
          setReviewPreviews((prev) => ({ ...prev, [tid]: preview }));
        })
        .catch(() => {});
    }
  }, [reviewTaskIdsKey]);

  const onStopDrive = async () => {
    setError('');
    try {
      await stopProjectDrive(projectId);
      setActionMsg('已停止后台自动执行');
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  const onRecoverAndContinue = async () => {
    setDriving(true);
    setError('');
    try {
      const res = await recoverProject(projectId);
      await startProjectDrive(projectId, false);
      setActionMsg(`已恢复 ${res.recovered_task_ids.length} 个失败任务并重新开始执行`);
      load();
    } catch (e) {
      setError(String(e));
    } finally {
      setDriving(false);
    }
  };

  const onGenerateDelivery = async () => {
    setError('');
    try {
      const res = await generateDeliveryPackage(projectId);
      setActionMsg(`已导出交付压缩包：${res.zip_path}`);
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  const onReview = async (approved: boolean) => {
    setError('');
    try {
      await reviewProject(projectId, approved);
      if (approved) {
        await startProjectDrive(projectId, false);
        setActionMsg('评审通过，已自动继续执行下一步');
      } else {
        setActionMsg('已打回当前阶段重做');
      }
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
      setReqMsg('需求文本已保存并提交到仓库');
      load();
    } catch (e) {
      setError(String(e));
    }
  };

  const onSendAndStart = async () => {
    setDriving(true);
    setError('');
    setActionMsg('');
    try {
      if (reqText.trim()) {
        await submitRequirementText(projectId, reqText.trim());
        setReqText('');
        setReqMsg('需求已保存并发送给 Codex');
      }
      const res = await startProjectDrive(projectId, false);
      setActionMsg(
        res.started
          ? '已发送给 Codex 开始后台自动编排，每个小任务完成后会暂停推送评审'
          : '当前项目已在后台执行中',
      );
      load();
    } catch (e) {
      setError(String(e));
    } finally {
      setDriving(false);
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
        const shouldRefresh = [
          'task.review_required',
          'task.completed',
          'task.accepted',
          'task.rejected',
          'task.failed',
          'task.scope_violation',
          'task.circuit_broken',
          'task.merge_conflict',
          'task.worktree_failed',
          'recovery.resumed',
          'project.stage_advanced',
          'agent.completed',
          'agent.failed',
          'quota.hit',
          'approval.required',
          'approval.resolved',
          'workflow.error',
          'workflow.idle',
          'worktree.cleanup_deferred',
        ].includes(item.event_type);
        if (shouldRefresh) {
          if (reloadTimerRef.current !== null) window.clearTimeout(reloadTimerRef.current);
          reloadTimerRef.current = window.setTimeout(() => {
            reloadTimerRef.current = null;
            loadRef.current();
          }, 300);
        }
      } catch {
        /* 忽略非 JSON 消息 */
      }
    };
    return () => {
      es.close();
      if (reloadTimerRef.current !== null) {
        window.clearTimeout(reloadTimerRef.current);
        reloadTimerRef.current = null;
      }
    };
  }, [projectId]);

  const isBusyRunning = Boolean(status?.driver_running) || (status?.tasks.running ?? 0) > 0;
  useEffect(() => {
    if (!isBusyRunning) return;
    const timer = window.setInterval(() => {
      loadRef.current();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [isBusyRunning]);

  const onAcceptTask = async (taskId: number) => {
    setBusyTaskId(taskId);
    setError('');
    try {
      await acceptTask(taskId, true);
      setActionMsg('已通过该小任务评审，正在继续执行下一步');
      setSelectedTask(null);
      load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusyTaskId(null);
    }
  };

  const openRejectModal = (task: TaskItem) => {
    setRejectModalTask(task);
    setRejectReason('');
  };

  const closeRejectModal = () => {
    if (submittingReject) return;
    setRejectModalTask(null);
    setRejectReason('');
  };

  const appendRejectPreset = (preset: string) => {
    setRejectReason((prev) => {
      const trimmed = prev.trim();
      if (!trimmed) return preset;
      if (trimmed.includes(preset)) return prev;
      return `${trimmed}\n${preset}`;
    });
  };

  const onConfirmReject = async (e: FormEvent) => {
    e.preventDefault();
    if (!rejectModalTask) return;
    const trimmed = rejectReason.trim();
    if (!trimmed) return;
    setSubmittingReject(true);
    setError('');
    try {
      await rejectTask(rejectModalTask.id, trimmed, true);
      setActionMsg(`已打回 #${rejectModalTask.id}「${rejectModalTask.name}」，Codex 将按意见原地重做`);
      setRejectModalTask(null);
      setRejectReason('');
      setSelectedTask(null);
      load();
    } catch (err) {
      setError(String(err));
    } finally {
      setSubmittingReject(false);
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

  const { project, tasks, task_list, agent_runs, artifacts, recent_events } = status;
  const driverRunning = Boolean(status.driver_running);
  const reviewTasks = task_list.filter((t) => t.status === 'review');
  const hasRequirementDoc = artifacts.some((a) => a.document_type === 'requirements');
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

      {reviewTasks.length > 0 && (
        <section className="panel review-banner">
          <div className="panel-header">
            <h3>待评审小任务（步步评审 · {reviewTasks.length}）</h3>
            <span className="muted" style={{ fontSize: 12 }}>
              每个小任务完成后强制暂停，确认通过后再进入下一步
            </span>
          </div>
          <div className="approval-list">
            {reviewTasks.map((t) => {
              const preview = reviewPreviews[t.id];
              return (
                <div key={t.id} className="review-card">
                  <div className="review-card-head">
                    <div>
                      <strong>#{t.id} {t.name}</strong>
                      {t.stage && (
                        <span className="meta-chip" style={{ marginLeft: 8 }}>
                          {stageLabel(t.stage)}
                        </span>
                      )}
                    </div>
                    <div className="approval-actions">
                      <button
                        className="btn btn-primary btn-sm"
                        disabled={busyTaskId === t.id}
                        onClick={() => onAcceptTask(t.id)}
                      >
                        {busyTaskId === t.id ? '合并并推进中…' : '通过并执行下一步'}
                      </button>
                      <button
                        className="btn btn-danger btn-sm"
                        disabled={busyTaskId === t.id}
                        onClick={() => openRejectModal(t)}
                      >
                        打回重做
                      </button>
                    </div>
                  </div>
                  {t.acceptance.length > 0 && (
                    <div className="muted" style={{ fontSize: 12 }}>
                      验收标准：{t.acceptance.join('；')}
                    </div>
                  )}
                  {preview?.latest_run?.output_summary && (
                    <div className="review-summary">
                      <div className="review-section-title">
                        Codex 执行汇报（Run #{preview.latest_run.id} ·{' '}
                        {preview.latest_run.input_tokens + preview.latest_run.output_tokens} tok）
                      </div>
                      <pre className="run-log-details">{preview.latest_run.output_summary}</pre>
                    </div>
                  )}
                  {preview && preview.changed_files.length > 0 && (
                    <div className="review-files">
                      <div className="review-section-title">
                        变更文件（{preview.changed_files.length}）
                      </div>
                      {preview.changed_files.map((f) => (
                        <details key={f.path} className="review-file-item">
                          <summary className="mono">
                            {f.path}
                            {!f.exists ? '（已删除）' : f.is_binary ? '（二进制文件）' : f.truncated ? '（已截断）' : ''}
                          </summary>
                          {f.exists && !f.is_binary && f.content !== null && (
                            <pre className="run-log-details">{f.content}</pre>
                          )}
                        </details>
                      ))}
                    </div>
                  )}
                  {preview && preview.changed_files.length === 0 && !preview.latest_run?.output_summary && (
                    <p className="muted" style={{ margin: 0, fontSize: 12 }}>
                      本任务无新增文件改动，可核对上方执行记录后确认。
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      <section className="panel">
        <div className="panel-header">
          <h3>阶段进度</h3>
          <div className="stage-actions">
            {driverRunning && (
              <>
                <span className="badge tone-accent">Codex 执行中…</span>
                <button className="btn btn-danger btn-sm" onClick={onStopDrive}>
                  停止
                </button>
              </>
            )}
            {tasks.failed > 0 && !driverRunning && (
              <button
                className="btn btn-secondary btn-sm"
                disabled={driving}
                onClick={onRecoverAndContinue}
              >
                恢复失败任务并继续
              </button>
            )}
            <button className="btn btn-secondary btn-sm" onClick={onGenerateDelivery}>
              导出压缩包
            </button>
            {stageCheck?.is_review_state && reviewTasks.length === 0 && (
              <>
                <button
                  className="btn btn-primary btn-sm"
                  onClick={() => onReview(true)}
                >
                  通过并继续执行
                </button>
                <button
                  className="btn btn-danger btn-sm"
                  onClick={() => onReview(false)}
                >
                  打回重做
                </button>
              </>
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

      {(driverRunning || tasks.running > 0) && (
        <section className="panel live-progress-panel">
          <div className="panel-header">
            <h3>Codex 实时执行过程</h3>
            <span className="badge tone-accent">实时同步中 · 无需切换桌面端</span>
          </div>
          {events.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>正在等待 Codex 推送执行事件…</p>
          ) : (
            <ul className="live-progress-list">
              {events.slice(0, 15).map((ev) => (
                <li key={ev.id} className="live-progress-item">
                  <span className="time-chip">{formatTime(ev.created_at)}</span>
                  <span className="event-type">{ev.event_type}</span>
                  <span className="live-progress-msg">{ev.message}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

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
                onClick={onSendAndStart}
                disabled={
                  driving ||
                  driverRunning ||
                  reviewTasks.length > 0 ||
                  project.status === 'completed' ||
                  project.status === 'cancelled' ||
                  (!reqText.trim() && !hasRequirementDoc)
                }
              >
                {driving || driverRunning ? '正在发送/执行…' : '发送给 Codex 并开始执行'}
              </button>
              <button
                className="btn btn-secondary btn-sm"
                onClick={onSubmitReq}
                disabled={!reqText.trim()}
              >
                仅保存需求
              </button>
              {reviewTasks.length > 0 && (
                <span className="muted">请先在上方评审当前待确认小任务</span>
              )}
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
              <p className="muted">暂无任务，输入需求并点击「发送给 Codex 并开始执行」后自动编排</p>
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
                disabled={busyTaskId === selectedTask.id}
                onClick={() => onAcceptTask(selectedTask.id)}
              >
                {busyTaskId === selectedTask.id ? '合并并推进中…' : '通过并执行下一步'}
              </button>
            )}
            {(selectedTask.status === 'review' ||
              selectedTask.status === 'completed' ||
              selectedTask.status === 'failed') && (
              <button
                className="btn btn-danger"
                disabled={busyTaskId === selectedTask.id}
                onClick={() => openRejectModal(selectedTask)}
              >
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

      {/* 打回重做弹窗 */}
      {rejectModalTask && (
        <div className="modal-backdrop" onClick={closeRejectModal}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <h3>打回重做</h3>
                <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
                  #{rejectModalTask.id} {rejectModalTask.name}
                  {rejectModalTask.status === 'review' ? '（将保留已有代码，让 Codex 原地修改）' : ''}
                </div>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={closeRejectModal}
                disabled={submittingReject}
              >
                关闭
              </button>
            </div>
            <form onSubmit={onConfirmReject} className="modal-body">
              <div className="modal-label">常用快捷意见（点击追加）</div>
              <div className="preset-chips">
                {REJECT_PRESETS.map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    className="preset-chip"
                    onClick={() => appendRejectPreset(preset)}
                  >
                    + {preset}
                  </button>
                ))}
              </div>
              <label className="modal-label" htmlFor="reject-reason-input">
                具体修改要求
              </label>
              <textarea
                id="reject-reason-input"
                className="req-textarea modal-textarea"
                rows={4}
                autoFocus
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="请描述需要 Codex 调整或补充的内容，例如：为每个 API 函数和关键事务逻辑补齐详细中文注释…"
              />
              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={closeRejectModal}
                  disabled={submittingReject}
                >
                  取消
                </button>
                <button
                  type="submit"
                  className="btn btn-danger"
                  disabled={submittingReject || !rejectReason.trim()}
                >
                  {submittingReject ? '提交中…' : '确认打回并让 Codex 重做'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
