import type { TaskItem } from '../types';
import { TASK_STATUS_LABELS, taskTypeLabel } from '../utils';

interface NodePos {
  task: TaskItem;
  x: number;
  y: number;
  layer: number;
}

const NODE_W = 190;
const NODE_H = 74;
const GAP_X = 56;
const GAP_Y = 20;
const PAD = 16;

function computeLayers(tasks: TaskItem[]): Map<number, number> {
  const byId = new Map<number, TaskItem>();
  for (const t of tasks) byId.set(t.id, t);

  const memo = new Map<number, number>();
  const visiting = new Set<number>();

  const depth = (id: number): number => {
    if (memo.has(id)) return memo.get(id)!;
    if (visiting.has(id)) return 0; // 防御环
    visiting.add(id);
    const task = byId.get(id);
    const deps = (task?.depends_on ?? []).filter((d) => byId.has(d));
    const d = deps.length === 0 ? 0 : 1 + Math.max(...deps.map(depth));
    visiting.delete(id);
    memo.set(id, d);
    return d;
  };

  for (const t of tasks) depth(t.id);
  return memo;
}

export default function TaskDagView({
  tasks,
  onSelectTask,
}: {
  tasks: TaskItem[];
  onSelectTask: (task: TaskItem) => void;
}) {
  if (tasks.length === 0) {
    return <p className="muted">暂无任务</p>;
  }

  const layersMap = computeLayers(tasks);
  const layers: TaskItem[][] = [];
  for (const t of tasks) {
    const l = layersMap.get(t.id) ?? 0;
    if (!layers[l]) layers[l] = [];
    layers[l].push(t);
  }

  const posMap = new Map<number, NodePos>();
  let maxRows = 1;
  layers.forEach((col, li) => {
    if (!col) return;
    maxRows = Math.max(maxRows, col.length);
    col.forEach((task, ri) => {
      posMap.set(task.id, {
        task,
        layer: li,
        x: PAD + li * (NODE_W + GAP_X),
        y: PAD + ri * (NODE_H + GAP_Y),
      });
    });
  });

  const width = PAD * 2 + layers.length * NODE_W + Math.max(0, layers.length - 1) * GAP_X;
  const height = PAD * 2 + maxRows * NODE_H + Math.max(0, maxRows - 1) * GAP_Y;

  const edges: { from: NodePos; to: NodePos }[] = [];
  for (const t of tasks) {
    const to = posMap.get(t.id);
    if (!to) continue;
    for (const depId of t.depends_on ?? []) {
      const from = posMap.get(depId);
      if (from) edges.push({ from, to });
    }
  }

  return (
    <div className="dag-scroll">
      <svg className="dag-svg" width={width} height={height} viewBox={`0 0 ${width} ${height}`}>
        <defs>
          <marker
            id="dag-arrow"
            markerWidth="8"
            markerHeight="8"
            refX="7"
            refY="4"
            orient="auto"
          >
            <path d="M0,1 L7,4 L0,7 Z" fill="#94a3b8" />
          </marker>
        </defs>
        {edges.map((e, i) => {
          const x1 = e.from.x + NODE_W;
          const y1 = e.from.y + NODE_H / 2;
          const x2 = e.to.x;
          const y2 = e.to.y + NODE_H / 2;
          const mx = (x1 + x2) / 2;
          const d = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
          return (
            <path
              key={i}
              d={d}
              fill="none"
              stroke="#94a3b8"
              strokeWidth={1.5}
              markerEnd="url(#dag-arrow)"
            />
          );
        })}
        {Array.from(posMap.values()).map((n) => (
          <g
            key={n.task.id}
            transform={`translate(${n.x}, ${n.y})`}
            className="dag-node"
            onClick={() => onSelectTask(n.task)}
          >
            <rect
              width={NODE_W}
              height={NODE_H}
              rx={8}
              className={`dag-rect dag-status-${n.task.status}`}
            />
            <foreignObject width={NODE_W} height={NODE_H}>
              <div className="dag-card">
                <div className="dag-card-title" title={n.task.name}>
                  #{n.task.id} {n.task.name}
                </div>
                <div className="dag-card-meta">
                  <span>{taskTypeLabel(n.task.task_type)}</span>
                  <span className={`task-status task-status-${n.task.status}`}>
                    {TASK_STATUS_LABELS[n.task.status] ?? n.task.status}
                  </span>
                </div>
                {n.task.files_scope.length > 0 && (
                  <div className="dag-card-scope" title={n.task.files_scope.join(', ')}>
                    {n.task.files_scope.join(', ')}
                  </div>
                )}
              </div>
            </foreignObject>
          </g>
        ))}
      </svg>
    </div>
  );
}
