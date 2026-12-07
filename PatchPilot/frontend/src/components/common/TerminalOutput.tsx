import React from 'react';
import { Terminal } from 'lucide-react';

interface TerminalOutputProps {
  logs?: string;
  title?: string;
}

export function TerminalOutput({ logs, title = 'Pytest Sandbox Output' }: TerminalOutputProps) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-[#09090e] overflow-hidden font-mono text-xs shadow-2xl">
      <div className="px-4 py-2 border-b border-zinc-800 bg-zinc-900/70 flex items-center justify-between">
        <div className="flex items-center gap-2 text-zinc-400">
          <Terminal className="w-4 h-4 text-zinc-500" />
          <span className="font-semibold text-zinc-300">{title}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-rose-500/80" />
          <span className="w-2.5 h-2.5 rounded-full bg-amber-500/80" />
          <span className="w-2.5 h-2.5 rounded-full bg-emerald-500/80" />
        </div>
      </div>
      <div className="p-4 overflow-x-auto max-h-[360px] text-zinc-300 leading-relaxed whitespace-pre-wrap select-text">
        {logs || 'Waiting for container execution logs...'}
      </div>
    </div>
  );
}
