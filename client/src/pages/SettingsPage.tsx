import { FormEvent, useEffect, useState } from 'react';
import { fetchCodexSettings, testCodexConnection, updateCodexSettings } from '../api';
import type { CodexSettings, CodexTestResult } from '../types';
import { executorLabel } from '../utils';

export default function SettingsPage() {
  const [data, setData] = useState<CodexSettings | null>(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<CodexTestResult | null>(null);

  const [authMode, setAuthMode] = useState('chatgpt');
  const [executor, setExecutor] = useState('cli');
  const [cliPath, setCliPath] = useState('codex');
  const [maxConcurrency, setMaxConcurrency] = useState(1);
  const [apiKey, setApiKey] = useState('');

  const apply = (d: CodexSettings) => {
    setData(d);
    setAuthMode(d.auth_mode);
    setExecutor(d.executor);
    setCliPath(d.cli_path);
    setMaxConcurrency(d.max_concurrency);
  };

  const load = () => {
    setError('');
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
        executor,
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
      <h2>Codex 设置</h2>
      <p className="muted">
        默认使用 ChatGPT 账号登录态驱动 Codex CLI（支持免费版 / Plus 账号）：在本机终端运行{' '}
        <code>npm install -g @openai/codex</code> 与 <code>codex login</code> 登录后，
        平台直接复用该登录态，无需 API Key。平台不读取、不复制 Codex 的登录凭据文件。
      </p>

      <section className="panel">
        <h3>当前状态</h3>
        <div className="status-grid">
          <div className="status-item">
            <div className="status-label">Codex CLI</div>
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
            <div className="status-label">API Key</div>
            <div>{data.api_key_configured ? '已配置' : '未配置'}</div>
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
            {testing ? '执行中…' : '发一条只读测试指令（Ping）'}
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
            <span>执行器</span>
            <select value={executor} onChange={(e) => setExecutor(e.target.value)}>
              <option value="cli">Codex CLI（真实执行）</option>
              <option value="mock-demo">Mock 闭环演练（生成规范文档）</option>
              <option value="mock">Mock 测试替身（不写文件）</option>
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
            <span>Codex CLI 路径（仅允许 codex 可执行文件）</span>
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
