import { FormEvent, useEffect, useState } from 'react';
import {
  fetchCodexQuota,
  fetchCodexSettings,
  testCodexConnection,
  updateCodexSettings,
} from '../api';
import type { CodexQuotaDashboard, CodexSettings, CodexTestResult } from '../types';
import { executorLabel, formatTime } from '../utils';

interface RateLimitWindow {
  usedPercent?: number;
  windowDurationMins?: number | null;
  resetsAt?: number | string | null;
}

interface LiveRateLimitsPayload {
  ordinaryUsageAllowed?: boolean;
  rateLimits?: {
    planType?: string | null;
    limitId?: string | null;
    limitName?: string | null;
    spendControlReached?: boolean;
    primary?: RateLimitWindow | null;
    secondary?: RateLimitWindow | null;
    credits?: {
      hasCredits?: boolean;
      unlimited?: boolean;
      balance?: number | string | null;
    } | null;
  };
}

function formatWindowDuration(mins?: number | null): string {
  if (!mins || mins <= 0) return '当前窗口';
  if (mins % 1440 === 0) return `${mins / 1440} 天窗口`;
  if (mins % 60 === 0) return `${mins / 60} 小时窗口`;
  return `${mins} 分钟窗口`;
}

function formatResetAt(val?: number | string | null): string {
  if (val == null || val === '') return '—';
  if (typeof val === 'number') {
    const ms = val < 1e12 ? val * 1000 : val;
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? String(val) : d.toLocaleString('zh-CN');
  }
  const d = new Date(val);
  return Number.isNaN(d.getTime()) ? val : d.toLocaleString('zh-CN');
}

function renderQuotaWindow(label: string, win: RateLimitWindow) {
  const used = Math.max(0, Math.min(100, Number(win.usedPercent ?? 0)));
  const remaining = Math.max(0, Math.round((100 - used) * 10) / 10);
  const tone = used >= 90 ? 'critical' : used >= 70 ? 'warning' : 'good';
  return (
    <div className="quota-window">
      <div className="quota-window-head">
        <span>
          <strong>{label}</strong>
          <span className="muted" style={{ marginLeft: 6 }}>
            （{formatWindowDuration(win.windowDurationMins)}）
          </span>
        </span>
        <span className={`quota-remain tone-${tone}`}>
          剩余 <strong>{remaining}%</strong>
          <span className="muted" style={{ marginLeft: 6 }}>已用 {used}%</span>
        </span>
      </div>
      <div className="quota-bar-track">
        <div className={`quota-bar-fill tone-${tone}`} style={{ width: `${used}%` }} />
      </div>
      <div className="quota-window-meta">
        <span>重置时间：{formatResetAt(win.resetsAt)}</span>
      </div>
    </div>
  );
}

function LiveRateLimitsCard({ data }: { data: unknown }) {
  const payload = (data && typeof data === 'object' ? data : {}) as LiveRateLimitsPayload;
  const rl = payload.rateLimits;
  const primary = rl?.primary;
  const secondary = rl?.secondary;
  const planType = rl?.planType || '未知';
  const allowed = payload.ordinaryUsageAllowed;
  const credits = rl?.credits;

  return (
    <div className="quota-live-content">
      <div className="quota-summary-row">
        <span className="meta-chip accent">套餐：{planType}</span>
        {typeof allowed === 'boolean' && (
          <span className={`badge ${allowed ? 'tone-good' : 'tone-critical'}`}>
            {allowed ? '常规额度可用' : '常规额度受限'}
          </span>
        )}
        {rl?.spendControlReached && <span className="badge tone-warning">已触及消费上限</span>}
        {credits && (
          <span className="meta-chip">
            Credits：
            {credits.unlimited
              ? '无限'
              : credits.hasCredits
                ? String(credits.balance ?? '可用')
                : '无'}
          </span>
        )}
      </div>

      {primary && renderQuotaWindow('主额度窗口', primary)}
      {secondary && renderQuotaWindow('次级额度窗口', secondary)}
      {!primary && !secondary && (
        <p className="muted" style={{ margin: '6px 0 0' }}>官方接口暂未返回窗口明细。</p>
      )}

      <details className="quota-raw-details">
        <summary>查看原始 JSON 响应</summary>
        <pre className="raw-content" style={{ marginTop: 8 }}>
          {JSON.stringify(data, null, 2)}
        </pre>
      </details>
    </div>
  );
}

export default function SettingsPage() {
  const [data, setData] = useState<CodexSettings | null>(null);
  const [quota, setQuota] = useState<CodexQuotaDashboard | null>(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<CodexTestResult | null>(null);

  const [authMode, setAuthMode] = useState('chatgpt');
  const [executor, setExecutor] = useState('app_server');
  const [approvalPolicy, setApprovalPolicy] = useState('on-request');
  const [cliPath, setCliPath] = useState('codex');
  const [maxConcurrency, setMaxConcurrency] = useState(1);
  const [apiKey, setApiKey] = useState('');

  const apply = (d: CodexSettings) => {
    setData(d);
    setAuthMode(d.auth_mode);
    setExecutor(d.executor);
    setApprovalPolicy(d.approval_policy || 'on-request');
    setCliPath(d.cli_path);
    setMaxConcurrency(d.max_concurrency);
  };

  const loadQuota = () => {
    fetchCodexQuota()
      .then(setQuota)
      .catch(() => setQuota(null));
  };

  const load = () => {
    setError('');
    fetchCodexSettings()
      .then(apply)
      .catch((e) => setError(String(e)));
    loadQuota();
  };

  useEffect(() => {
    load();
  }, []);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setMessage('');
    try {
      const payload: Record<string, unknown> = {
        auth_mode: authMode,
        executor,
        approval_policy: approvalPolicy,
        cli_path: cliPath,
        max_concurrency: maxConcurrency,
      };
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      const d = await updateCodexSettings(payload);
      apply(d);
      setApiKey('');
      setMessage('已保存');
      loadQuota();
    } catch (err) {
      setError(String(err));
    }
  };

  const onClearApiKey = async () => {
    setError('');
    setMessage('');
    try {
      const d = await updateCodexSettings({ api_key: '' });
      apply(d);
      setMessage('API Key 已清除');
    } catch (err) {
      setError(String(err));
    }
  };

  const onTest = async (runPing: boolean) => {
    setTesting(true);
    setError('');
    setTestResult(null);
    try {
      const res = await testCodexConnection(runPing);
      setTestResult(res);
      load();
    } catch (err) {
      setError(String(err));
    } finally {
      setTesting(false);
    }
  };

  if (error && !data) return <div className="error">{error}</div>;
  if (!data) return <p>加载中…</p>;

  const status = data.status;

  return (
    <div>
      <h2>Codex App Server 设置与额度看板</h2>
      <p className="muted">
        平台已统一采用 <strong>codex app-server</strong>（双向 JSON-RPC 2.0 over stdio），
        原生支持流式事件、会话恢复、高风险操作中途审批与实时额度查询。在本机终端运行{' '}
        <code>npm install -g @openai/codex</code> 与 <code>codex login</code> 登录后即可复用账号登录态。
      </p>

      {/* 额度与用量看板 */}
      <section className="panel">
        <div className="panel-header">
          <h3>额度与用量看板</h3>
          <button className="btn btn-secondary btn-sm" onClick={loadQuota}>刷新用量</button>
        </div>
        {!quota ? (
          <p className="muted">加载中…</p>
        ) : (
          <>
            <div className="kpi-grid" style={{ marginTop: 0 }}>
              <div className="kpi tone-accent">
                <div className="kpi-value">
                  {quota.active_runs} / {quota.max_concurrency}
                </div>
                <div className="kpi-label">当前并发占用</div>
              </div>
              <div className="kpi tone-good">
                <div className="kpi-value">{quota.today.total_tokens}</div>
                <div className="kpi-label">今日 Token（{quota.today.runs} 次）</div>
              </div>
              <div className="kpi tone-violet">
                <div className="kpi-value">{quota.last_7d.total_tokens}</div>
                <div className="kpi-label">近 7 天 Token（{quota.last_7d.runs} 次）</div>
              </div>
              <div className={`kpi${quota.quota_hit_count > 0 ? ' tone-critical' : ''}`}>
                <div className={`kpi-value${quota.quota_hit_count > 0 ? ' danger' : ''}`}>
                  {quota.quota_hit_count}
                </div>
                <div className="kpi-label">累计限流（quota.hit）</div>
              </div>
            </div>

            <div className="quota-live-box">
              <strong>官方实时额度（account/rateLimits/read）：</strong>
              {quota.live_rate_limits.available ? (
                <LiveRateLimitsCard data={quota.live_rate_limits.data} />
              ) : (
                <span className="muted"> {quota.live_rate_limits.message || '未连接'}</span>
              )}
            </div>

            {quota.by_project.length > 0 && (
              <div style={{ marginTop: 14 }}>
                <div className="artifact-group-title">按项目消耗排行</div>
                <div className="quota-table-wrap">
                  <table className="quota-table">
                    <thead>
                      <tr>
                        <th>项目</th>
                        <th>执行次数</th>
                        <th>输入 Token</th>
                        <th>输出 Token</th>
                        <th>合计 Token</th>
                      </tr>
                    </thead>
                    <tbody>
                      {quota.by_project.map((p) => (
                        <tr key={p.project_id}>
                          <td>
                            <a href={`#/projects/${p.project_id}`}>{p.project_name}</a>
                          </td>
                          <td>{p.runs}</td>
                          <td>{p.input_tokens}</td>
                          <td>{p.output_tokens}</td>
                          <td><strong>{p.total_tokens}</strong></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {quota.recent_quota_hits.length > 0 && (
              <div style={{ marginTop: 14 }}>
                <div className="artifact-group-title">最近限流记录（quota.hit）</div>
                <ul className="quota-hit-list">
                  {quota.recent_quota_hits.map((h) => (
                    <li key={h.id}>
                      <span className="time-chip">{formatTime(h.created_at)}</span>{' '}
                      <strong>{h.project_name}</strong>：{h.message}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </section>

      <section className="panel">
        <h3>当前连接状态</h3>
        <div className="status-grid">
          <div className="status-item">
            <div className="status-label">Codex 可执行文件</div>
            <div className={status.installed ? 'status-ok' : 'status-bad'}>
              {status.installed ? `已安装${status.version ? `（${status.version}）` : ''}` : '未检测到'}
            </div>
          </div>
          <div className="status-item">
            <div className="status-label">登录状态</div>
            <div className={status.authenticated ? 'status-ok' : 'status-bad'}>
              {status.authenticated ? '已登录' : '未登录'}
            </div>
          </div>
          <div className="status-item">
            <div className="status-label">认证方式</div>
            <div>{data.auth_mode === 'chatgpt' ? 'ChatGPT 账号' : 'API Key'}</div>
          </div>
          <div className="status-item">
            <div className="status-label">执行器</div>
            <div>{executorLabel(data.executor)}</div>
          </div>
          <div className="status-item">
            <div className="status-label">审批策略</div>
            <div className="mono">{data.approval_policy}</div>
          </div>
        </div>
        <p className="muted status-message">{status.message}</p>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button className="btn btn-secondary" onClick={load}>重新检测</button>
          <button
            className="btn btn-secondary"
            disabled={testing}
            onClick={() => onTest(false)}
          >
            {testing ? '检测中…' : '测试连接（检查登录）'}
          </button>
          <button
            className="btn btn-primary"
            disabled={testing}
            onClick={() => onTest(true)}
          >
            {testing ? '执行中…' : 'App Server 握手测试（Ping）'}
          </button>
        </div>
        {testResult && (
          <div className={testResult.ok ? 'success' : 'error'} style={{ marginTop: 12 }}>
            <div><strong>{testResult.ok ? '✅ 连通成功' : '❌ 连通失败'}</strong>：{testResult.detail}</div>
            {testResult.reply && <div className="mono" style={{ marginTop: 4 }}>回复：{testResult.reply}</div>}
            {testResult.error && !testResult.ok && (
              <div className="mono" style={{ marginTop: 4 }}>错误：{testResult.error}</div>
            )}
          </div>
        )}
      </section>

      <section className="panel">
        <h3>配置</h3>
        {error && <div className="error">{error}</div>}
        {message && <div className="success">{message}</div>}
        <form onSubmit={onSubmit} className="settings-form">
          <label className="field">
            <span>执行器（已统一采用 codex app-server）</span>
            <select value={executor} onChange={(e) => setExecutor(e.target.value)}>
              <option value="app_server">Codex App Server（JSON-RPC 2.0 正式执行）</option>
              <option value="mock-demo">Mock 闭环演练（生成规范文档）</option>
              <option value="mock">Mock 测试替身（不写文件）</option>
            </select>
          </label>

          <label className="field">
            <span>高风险操作审批策略</span>
            <select value={approvalPolicy} onChange={(e) => setApprovalPolicy(e.target.value)}>
              <option value="on-request">on-request（需要时在项目页弹窗审批，推荐）</option>
              <option value="untrusted">untrusted（未信任命令都要求审批）</option>
              <option value="never">never（仅靠沙箱限制，自动执行）</option>
            </select>
          </label>

          <label className="field">
            <span>认证方式</span>
            <div className="radio-row">
              <label>
                <input
                  type="radio"
                  name="auth_mode"
                  value="chatgpt"
                  checked={authMode === 'chatgpt'}
                  onChange={() => setAuthMode('chatgpt')}
                />
                ChatGPT 账号（推荐，复用 `codex login`）
              </label>
              <label>
                <input
                  type="radio"
                  name="auth_mode"
                  value="api_key"
                  checked={authMode === 'api_key'}
                  onChange={() => setAuthMode('api_key')}
                />
                API Key（可选后备）
              </label>
            </div>
          </label>

          <label className="field">
            <span>Codex 可执行文件路径（白名单校验）</span>
            <input value={cliPath} onChange={(e) => setCliPath(e.target.value)} placeholder="codex" />
          </label>

          <label className="field">
            <span>最大并发 AgentRun 数</span>
            <input
              type="number"
              min={1}
              max={20}
              value={maxConcurrency}
              onChange={(e) => setMaxConcurrency(Number(e.target.value))}
            />
          </label>

          <label className="field">
            <span>API Key（可选，留空表示不修改）</span>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={data.api_key_configured ? '已配置（留空不修改）' : '未配置'}
            />
          </label>

          <div className="form-actions">
            <button type="submit" className="btn btn-primary">保存设置</button>
            {data.api_key_configured && (
              <button type="button" className="btn btn-danger" onClick={onClearApiKey}>
                清除 API Key
              </button>
            )}
          </div>
        </form>
      </section>
    </div>
  );
}
