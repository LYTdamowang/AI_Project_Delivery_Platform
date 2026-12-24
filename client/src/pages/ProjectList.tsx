import { FormEvent, useEffect, useState } from 'react';
import { createProject, fetchProjects } from '../api';
import type { Project } from '../types';
import { formatTime, STATUS_LABELS } from '../utils';

export default function ProjectList() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [name, setName] = useState('');

  const load = () => {
    setLoading(true);
    fetchProjects()
      .then(setProjects)
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const onCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      await createProject({ name: name.trim() });
      setName('');
      load();
    } catch (err) {
      setError(String(err));
    }
  };

  return (
    <div>
      <div className="toolbar">
        <h2>项目列表</h2>
        <form onSubmit={onCreate} className="inline-form">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="新项目名称"
          />
          <button type="submit">新建项目</button>
        </form>
      </div>
      {error && <div className="error">{error}</div>}
      {loading ? (
        <p>加载中…</p>
      ) : projects.length === 0 ? (
        <p className="muted">暂无项目</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>ID</th>
              <th>名称</th>
              <th>状态</th>
              <th>优先级</th>
              <th>客户</th>
              <th>创建时间</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {projects.map((p) => (
              <tr key={p.id}>
                <td>{p.id}</td>
                <td>{p.name}</td>
                <td>
                  <span className={`badge status-${p.status}`}>
                    {STATUS_LABELS[p.status] ?? p.status}
                  </span>
                </td>
                <td>{p.priority}</td>
                <td>{p.customer ?? '—'}</td>
                <td>{formatTime(p.created_at)}</td>
                <td>
                  <a href={`#/projects/${p.id}`}>查看仪表盘 →</a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
