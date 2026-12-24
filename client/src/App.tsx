import { useEffect, useState } from 'react';
import ProjectList from './pages/ProjectList';
import ProjectDashboard from './pages/ProjectDashboard';
import SettingsPage from './pages/SettingsPage';

type Route = { view: 'list' } | { view: 'dashboard'; id: number } | { view: 'settings' };

function parseRoute(): Route {
  if (window.location.hash.startsWith('#/settings')) return { view: 'settings' };
  const match = window.location.hash.match(/^#\/projects\/(\d+)/);
  if (match) return { view: 'dashboard', id: Number(match[1]) };
  return { view: 'list' };
}

export default function App() {
  const [route, setRoute] = useState<Route>(parseRoute);

  useEffect(() => {
    const onHash = () => setRoute(parseRoute());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  return (
    <div className="app">
      <header className="app-header">
        <a href="#/" className="brand">AI Project Delivery Platform</a>
        <span className="subtitle">项目仪表盘</span>
        <nav className="nav">
          <a href="#/" className="nav-link">项目总览</a>
          <a href="#/settings" className="nav-link">Codex 设置</a>
        </nav>
      </header>
      <main>
        {route.view === 'list' && <ProjectList />}
        {route.view === 'dashboard' && <ProjectDashboard projectId={route.id} />}
        {route.view === 'settings' && <SettingsPage />}
      </main>
    </div>
  );
}
