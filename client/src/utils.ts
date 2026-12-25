export const STATUS_LABELS: Record<string, string> = {
  initializing: '初始化',
  requirement_analysis: '需求分析',
  requirement_review: '需求评审',
  design: '技术方案',
  design_review: '方案评审',
  prototyping: '原型',
  developing: '开发',
  testing: '测试',
  fixing: '修复',
  delivering: '交付',
  completed: '已完成',
  cancelled: '已取消',
};

export const STAGES: { key: string; label: string }[] = [
  { key: 'initializing', label: '初始化' },
  { key: 'requirement_analysis', label: '需求分析' },
  { key: 'requirement_review', label: '需求评审' },
  { key: 'design', label: '技术方案' },
  { key: 'design_review', label: '方案评审' },
  { key: 'prototyping', label: '原型' },
  { key: 'developing', label: '开发' },
  { key: 'testing', label: '测试' },
  { key: 'fixing', label: '修复' },
  { key: 'delivering', label: '交付' },
  { key: 'completed', label: '完成' },
];

export function formatTime(iso: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso.endsWith('Z') ? iso : `${iso}Z`);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

export const TASK_STATUS_LABELS: Record<string, string> = {
  pending: '待执行',
  running: '执行中',
  completed: '已完成',
  failed: '失败',
  paused: '已暂停',
  review: '待验收',
  cancelled: '已取消',
};

export const TASK_TYPES: { value: string; label: string }[] = [
  { value: 'requirement_analysis', label: '需求分析' },
  { value: 'design', label: '技术方案' },
  { value: 'prototype', label: '原型' },
  { value: 'development', label: '开发' },
  { value: 'testing', label: '测试' },
  { value: 'documentation', label: '文档' },
];

export const DOCUMENT_TYPES: { value: string; label: string }[] = [
  { value: 'requirements', label: '需求文档' },
  { value: 'architecture', label: '架构文档' },
  { value: 'design', label: '设计文档' },
  { value: 'test_report', label: '测试报告' },
  { value: 'delivery', label: '交付文档' },
  { value: 'demo', label: 'Demo' },
];

/** 项目状态 → 徽章色调（good / accent / warning / critical / neutral） */
export function statusTone(status: string): 'good' | 'accent' | 'warning' | 'critical' | 'neutral' {
  if (status === 'completed') return 'good';
  if (status === 'cancelled' || status === 'initializing') return 'neutral';
  if (status === 'requirement_review' || status === 'design_review') return 'warning';
  return 'accent';
}

/** 技术类型 → 中文显示（未知值原样返回） */
export const TECHNOLOGY_TYPE_LABELS: Record<string, string> = {
  web: 'Web 应用',
  backend: '后端服务',
  mobile: '移动端',
  ai: 'AI Agent',
  unknown: '未知',
};

export function technologyTypeLabel(t: string | null): string {
  if (!t) return '未设置';
  return TECHNOLOGY_TYPE_LABELS[t] ?? t;
}

/** 任务类型 → 中文显示 */
export const TASK_TYPE_LABELS: Record<string, string> = {
  requirement_analysis: '需求分析',
  design: '技术方案',
  prototype: '原型',
  development: '开发',
  testing: '测试',
  documentation: '文档',
};

export function taskTypeLabel(t: string): string {
  return TASK_TYPE_LABELS[t] ?? t;
}

/** 文档类型 → 中文显示 */
export const DOCUMENT_TYPE_LABELS: Record<string, string> = {
  requirements: '需求文档',
  architecture: '架构文档',
  design: '设计文档',
  test_report: '测试报告',
  delivery: '交付文档',
  demo: 'Demo',
};

export function documentTypeLabel(t: string): string {
  return DOCUMENT_TYPE_LABELS[t] ?? t;
}

/** 阶段/状态 key → 中文显示 */
export function stageLabel(stage: string): string {
  return STATUS_LABELS[stage] ?? stage;
}

/** 事件类型 → 中文显示（未知类型原样返回） */
export const EVENT_TYPE_LABELS: Record<string, string> = {
  'project.created': '项目创建',
  'workspace.initialized': '工作区初始化',
  'workspace.imported': '工作区导入',
  'project.stage_advanced': '阶段推进',
  'project.stage_blocked': '阶段阻塞',
  'project.cancelled': '项目取消',
  'project.completed': '项目完成',
  'task.created': '任务创建',
  'task.ready': '任务就绪',
  'task.started': '任务开始',
  'task.completed': '任务完成',
  'task.failed': '任务失败',
  'task.circuit_broken': '任务熔断',
  'task.paused': '任务暂停',
  'task.resumed': '任务恢复',
  'task.cancelled': '任务取消',
  'task.review_required': '待验收',
  'task.accepted': '任务验收通过',
  'task.rejected': '任务打回',
  'task.scope_violation': '范围越界',
  'task.merge_conflict': '合并冲突',
  'recovery.resumed': '断点恢复',
  'delivery.packaged': '交付包生成',
  'approval.required': '待人工审批',
  'approval.resolved': '审批完成',
  'agent.started': 'Agent 启动',
  'agent.completed': 'Agent 完成',
  'agent.failed': 'Agent 失败',
  'agent.retrying': 'Agent 重试',
  'agent.timeout': 'Agent 超时',
  'agent.cancelled': 'Agent 取消',
  'tool.called': '调用工具',
  'command.executed': '执行命令',
  'file.changed': '文件变更',
  'quota.hit': '额度触达',
  'build.started': '构建开始',
  'build.passed': '构建通过',
  'build.failed': '构建失败',
  'test.started': '测试开始',
  'test.passed': '测试通过',
  'test.failed': '测试失败',
  'lint.completed': 'Lint 完成',
  'repo.linked': '仓库关联',
  'branch.created': '创建分支',
  'repo.pushed': '代码推送',
  'pr.created': '创建 PR',
  'pr.reviewed': 'PR 评审',
  'pr.merged': 'PR 合并',
  'artifact.created': '产物登记',
  'stage.report_updated': '阶段报告更新',
  'human_review.required': '待人工确认',
  'human_review.done': '人工确认完成',
  'requirement.submitted': '需求提交',
};

export function eventTypeLabel(type: string): string {
  return EVENT_TYPE_LABELS[type] ?? type;
}

/** 执行器类型 → 中文显示 */
export const EXECUTOR_LABELS: Record<string, string> = {
  app_server: 'Codex App Server',
  'mock-demo': 'Mock 闭环演练',
  mock: 'Mock 测试替身',
};

export function executorLabel(e: string): string {
  return EXECUTOR_LABELS[e] ?? e;
}
