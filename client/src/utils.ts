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
