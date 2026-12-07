import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  GitBranch,
  Bug,
  History,
  Settings,
  ShieldAlert,
  GitPullRequest
} from 'lucide-react';

const navigation = [
  { name: 'Dashboard', href: '/dashboard', icon: LayoutDashboard },
  { name: 'New Analysis', href: '/analysis/new', icon: Bug },
  { name: 'Repositories', href: '/repositories', icon: GitBranch },
  { name: 'Run History', href: '/history', icon: History },
  { name: 'Settings', href: '/settings', icon: Settings },
];

export function Sidebar() {
  return (
    <aside className="w-64 border-r border-zinc-800/80 bg-[#0d0d14] flex flex-col justify-between shrink-0">
      <div>
        {/* Brand */}
        <div className="h-16 flex items-center px-6 border-b border-zinc-800/80 gap-3">
          <div className="w-8 h-8 rounded-lg bg-blue-600/20 border border-blue-500/40 flex items-center justify-center text-blue-400">
            <ShieldAlert className="w-5 h-5" />
          </div>
          <div>
            <span className="font-bold tracking-tight text-white text-base">PatchPilot</span>
            <span className="block text-[10px] text-zinc-500 tracking-wider font-mono">MULTI-AGENT AI</span>
          </div>
        </div>

        {/* Nav Items */}
        <nav className="p-4 space-y-1">
          {navigation.map((item) => (
            <NavLink
              key={item.name}
              to={item.href}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${
                  isActive
                    ? 'bg-blue-600/15 text-blue-400 border border-blue-500/20 shadow-sm'
                    : 'text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800/40'
                }`
              }
            >
              <item.icon className="w-4 h-4" />
              {item.name}
            </NavLink>
          ))}
        </nav>
      </div>

      {/* Safety & Academic Footer */}
      <div className="p-4 border-t border-zinc-800/80">
        <div className="p-3 rounded-lg bg-zinc-900/60 border border-zinc-800/60 text-xs">
          <div className="flex items-center gap-2 text-zinc-300 font-semibold mb-1">
            <span className="w-2 h-2 rounded-full bg-emerald-500" />
            Human Authority Gate
          </div>
          <p className="text-[11px] text-zinc-500 leading-tight">
            Auto-merge is disabled. Human developer retains final authority on all patches.
          </p>
        </div>
      </div>
    </aside>
  );
}
