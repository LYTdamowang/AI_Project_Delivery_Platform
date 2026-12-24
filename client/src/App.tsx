import { useEffect, useState } from 'react';
import ProjectList from './pages/ProjectList';
import ProjectDashboard from './pages/ProjectDashboard';

type Route = { view: 'list' } | { view: 'dashboard'; id: number };

function parseRoute(): Route {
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
      </header>
      <main>
        {route.view === 'list' ? <ProjectList /> : <ProjectDashboard projectId={route.id} />}
      </main>
    </div>
  );
}
