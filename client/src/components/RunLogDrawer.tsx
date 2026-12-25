import { useEffect, useState } from 'react';
import { fetchRunLogs } from '../api';
import type { AgentRunItem, RunLogsResponse } from '../types';
import { formatTime } from '../utils';
import Drawer from './Drawer';

export default function RunLogDrawer({
  run,
  onClose,
}: {
  run: AgentRunItem;
  onClose: () => void;
}) {
  const [data, setData] = useState<RunLogsResponse | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setData(null);
    setError('');
    fetchRunLogs(run.id)
      .then(setData)
      .catch((e) => setError(String(e)));
  }, [run.id]);

  return (
    <Drawer title={`Agent 执行 #${run.id} 日志`} onClose={onClose}>
      <div className="detail-grid">
        <div className="detail-label">任务 ID</div>
        <div>#{run.task_id}</div>
        <div className="detail-label">Agent 类型</div>
        <div className="mono">{run.agent_type}</div>
        <div className="detail-label">状态</div>
        <div>
          <span className={`task-status task-status-${run.status}`}>{run.status}</span>
        </div>
        <div className="detail-label">Token 用量</div>
        <div>
          输入 {run.input_tokens} / 输出 {run.output_tokens}
        </div>
        <div className="detail-label">开始时间</div>
        <div><span className="time-chip">{formatTime(run.started_at)}</span></div>
        <div className="detail-label">结束时间</div>
        <div><span className="time-chip">{formatTime(run.completed_at)}</span></div>
        {run.error_message && (
          <>
            <div className="detail-label">错误信息</div>
            <div className="danger">{run.error_message}</div>
          </>
        )}
      </div>

      <div className="run-log-section">
        <h4>原始运行日志（JSONL · 已脱敏）</h4>
        {error && <div className="error">{error}</div>}
        {!data && !error && <p className="muted">加载中…</p>}
        {data && data.entries.length === 0 && (
          <p className="muted">暂无原始日志记录（该次执行可能未产生落盘日志）。</p>
        )}
        {data && data.entries.length > 0 && (
          <div className="run-log-list">
            {data.entries.map((entry, idx) => (
              <div key={idx} className={`run-log-item run-log-${entry.level ?? 'info'}`}>
                <div className="run-log-head">
                  <span className="mono">{entry.kind ?? 'log'}</span>
                  <span className="time-chip">{formatTime(entry.ts ?? null)}</span>
                </div>
                {entry.message && <div className="run-log-msg">{entry.message}</div>}
                {entry.details && Object.keys(entry.details).length > 0 && (
                  <pre className="run-log-details">
                    {JSON.stringify(entry.details, null, 2)}
                  </pre>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </Drawer>
  );
}
