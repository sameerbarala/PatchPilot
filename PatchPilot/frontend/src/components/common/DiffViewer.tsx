import React from 'react';

interface DiffViewerProps {
  diff: string;
}

export function DiffViewer({ diff }: DiffViewerProps) {
  if (!diff || !diff.trim()) {
    return (
      <div className="p-8 text-center text-sm text-zinc-500 bg-zinc-900/40 rounded-lg border border-zinc-800">
        No diff generated yet.
      </div>
    );
  }

  const lines = diff.split('\n');

  return (
    <div className="rounded-lg border border-zinc-800 bg-[#0d0d14] overflow-hidden font-mono text-xs">
      <div className="px-4 py-2 border-b border-zinc-800 bg-zinc-900/60 flex items-center justify-between">
        <span className="text-zinc-400 font-medium">Unified Diff</span>
        <span className="text-zinc-500">{lines.length} lines</span>
      </div>
      <div className="overflow-x-auto max-h-[480px] p-2 leading-relaxed">
        {lines.map((line, idx) => {
          let lineClass = 'text-zinc-300';
          let bgClass = 'hover:bg-zinc-800/20';

          if (line.startsWith('+++ ') || line.startsWith('--- ')) {
            lineClass = 'text-blue-400 font-semibold';
            bgClass = 'bg-blue-950/20';
          } else if (line.startsWith('@@')) {
            lineClass = 'text-purple-400 font-semibold';
            bgClass = 'bg-purple-950/20';
          } else if (line.startsWith('+')) {
            lineClass = 'text-emerald-400';
            bgClass = 'bg-emerald-950/30';
          } else if (line.startsWith('-')) {
            lineClass = 'text-rose-400';
            bgClass = 'bg-rose-950/30';
          }

          return (
            <div key={idx} className={`flex items-start px-2 py-0.5 rounded ${bgClass}`}>
              <span className="w-10 text-right pr-4 text-zinc-600 select-none">{idx + 1}</span>
              <pre className={`whitespace-pre ${lineClass}`}>{line}</pre>
            </div>
          );
        })}
      </div>
    </div>
  );
}
