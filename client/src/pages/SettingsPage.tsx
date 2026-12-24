import { FormEvent, useEffect, useState } from 'react';
import { fetchCodexSettings, updateCodexSettings } from '../api';
import type { CodexSettings } from '../types';
import { executorLabel } from '../utils';

export default function SettingsPage() {
  const [data, setData] = useState<CodexSettings | null>(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  const [authMode, setAuthMode] = useState('chatgpt');
  const [cliPath, setCliPath] = useState('codex');
  const [maxConcurrency, setMaxConcurrency] = useState(1);
  const [apiKey, setApiKey] = useState('');

  const apply = (d: CodexSettings) => {
    setData(d);
    setAuthMode(d.auth_mode);
    setCliPath(d.cli_path);
    setMaxConcurrency(d.max_concurrency);
  };

  const load = () => {
    fetchCodexSettings()
      .then(apply)
      .catch((e) => setError(String(e)));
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
        cli_path: cliPath,
        max_concurrency: maxConcurrency,
      };
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      const d = await updateCodexSettings(payload);
      apply(d);
      setApiKey('');
      setMessage('已保存');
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

  if (error && !data) return <div className="error">{error}</div>;
  if (!data) return <p>加载中…</p>;

  const status = data.status;

  return (
    <div>
      <h2>Codex 设置</h2>
      <p className="muted">
        V0.x 优先使用 ChatGPT Plus 账号驱动 Codex：在本机终端执行 <code>codex login</code>{' '}
        登录后，平台复用该登录态，不需要 API Key。API Key 方式作为可选后备保留。
        平台不读取、不复制 Codex 的登录凭据文件。
      </p>

      <section className="panel">
        <h3>当前状态</h3>
        <div className="status-grid">
          <div className="status-item">
            <div className="status-label">Codex CLI</div>
            <div className={status.installed ? 'status-ok' : 'status-bad'}>
              {status.installed ? '已安装' : '未检测到'}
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
            <div>{data.auth_mode === 'chatgpt' ? 'ChatGPT Plus 账号' : 'API Key'}</div>
          </div>
          <div className="status-item">
            <div className="status-label">执行器</div>
            <div>{executorLabel(data.executor)}</div>
          </div>
          <div className="status-item">
            <div className="status-label">API Key</div>
            <div>{data.api_key_configured ? '已配置' : '未配置'}</div>
          </div>
        </div>
        <p className="muted status-message">{status.message}</p>
        <button className="btn btn-secondary" onClick={load}>重新检测</button>
      </section>

      <section className="panel">
        <h3>配置</h3>
        {error && <div className="error">{error}</div>}
        {message && <div className="success">{message}</div>}
        <form onSubmit={onSubmit} className="settings-form">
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
                ChatGPT Plus 账号（推荐）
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
            <span>Codex CLI 路径</span>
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
