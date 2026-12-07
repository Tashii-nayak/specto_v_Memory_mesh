import React, { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  BrainCircuit,
  Clock,
  Database,
  FlaskConical,
  LayoutDashboard,
  Menu,
  MessageSquareText,
  Network,
  Search,
  X,
} from 'lucide-react';
import { useWorkspace } from '../hooks/useWorkspace';
import { api } from '../services/api';
import type { HealthStatus } from '../types/memory';
import { DemoBanner } from './StateViews';

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/chat', label: 'Memory Chat', icon: MessageSquareText },
  { to: '/explorer', label: 'Memory Explorer', icon: Search },
  { to: '/timeline', label: 'Memory Timeline', icon: Clock },
  { to: '/graph', label: 'Knowledge Graph', icon: Network },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/demo', label: 'Demo Workspace', icon: FlaskConical },
];

export const Layout: React.FC = () => {
  const { workspaceId, setWorkspaceId, isDemo } = useWorkspace();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    api
      .getHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div>
        <NavLink
          to="/"
          className="flex items-center gap-2.5 rounded-xl px-2 py-2 mb-6 group"
          onClick={() => setMobileOpen(false)}
        >
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-indigo-500 text-slate-950 shadow-lg shadow-cyan-500/20">
            <BrainCircuit className="w-5 h-5" />
          </div>
          <div>
            <span className="block text-base font-bold tracking-tight text-white">MemoryMesh</span>
            <span className="block text-[10px] uppercase tracking-widest text-cyan-400">
              Conflict-Aware AI
            </span>
          </div>
        </NavLink>

        <div className="mb-5 rounded-xl border border-slate-800 bg-navy-950/70 p-2">
          <p className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Active Workspace
          </p>
          <div className="grid grid-cols-2 gap-1">
            <button
              onClick={() => setWorkspaceId('default')}
              className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                workspaceId === 'default'
                  ? 'bg-cyan-500 text-slate-950 font-semibold'
                  : 'text-slate-400 hover:text-white hover:bg-slate-800/60'
              }`}
            >
              Live
            </button>
            <button
              onClick={() => setWorkspaceId('demo')}
              className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                workspaceId === 'demo'
                  ? 'bg-amber-400 text-slate-950 font-semibold'
                  : 'text-slate-400 hover:text-white hover:bg-slate-800/60'
              }`}
            >
              Demo Data
            </button>
          </div>
        </div>

        <nav className="space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? 'bg-gradient-to-r from-cyan-500/20 to-indigo-500/10 text-cyan-300 border border-cyan-500/30'
                    : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/50 border border-transparent'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </div>

      <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-3 text-xs space-y-1.5">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5 text-slate-400">
            <Database className="w-3.5 h-3.5" /> MongoDB
          </span>
          <span
            className={`font-semibold ${
              health?.mongodb?.connected ? 'text-emerald-400' : 'text-amber-400'
            }`}
          >
            {health ? (health.mongodb.connected ? 'Connected' : 'Disconnected') : 'Checking...'}
          </span>
        </div>
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5 text-slate-400">
            <Activity className="w-3.5 h-3.5" /> Gemini API
          </span>
          {(() => {
            if (!health) {
              return <span className="font-semibold text-slate-400">Checking...</span>;
            }
            const status =
              health.gemini_status ??
              (health.gemini_configured
                ? health.gemini_connected === false
                  ? 'connection_error'
                  : 'connected'
                : 'key_missing');
            if (status === 'connected') {
              return <span className="font-semibold text-emerald-400">Connected</span>;
            }
            if (status === 'connection_error') {
              return (
                <span
                  className="font-semibold text-rose-400"
                  title={health.gemini_error || 'Gemini API verification failed'}
                >
                  Connection Error
                </span>
              );
            }
            return <span className="font-semibold text-slate-400">Key Missing</span>;
          })()}
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-navy-950 text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-slate-800/80 bg-navy-900/70 backdrop-blur-xl sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 bg-navy-900 border-r border-slate-800 h-full">
            <div className="flex justify-end p-2">
              <button
                onClick={() => setMobileOpen(false)}
                className="p-2 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            {sidebarContent}
          </div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="lg:hidden flex items-center justify-between border-b border-slate-800 bg-navy-900/90 px-4 py-3 sticky top-0 z-30">
          <div className="flex items-center gap-2">
            <BrainCircuit className="w-5 h-5 text-cyan-400" />
            <span className="font-bold text-white">MemoryMesh</span>
          </div>
          <button
            onClick={() => setMobileOpen(true)}
            className="rounded-lg border border-slate-700 p-1.5 text-slate-300"
          >
            <Menu className="w-5 h-5" />
          </button>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {isDemo && <DemoBanner onSwitchLive={() => setWorkspaceId('default')} />}
          <Outlet />
        </main>
      </div>
    </div>
  );
};
