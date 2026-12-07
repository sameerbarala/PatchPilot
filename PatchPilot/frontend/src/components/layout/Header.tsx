import React from 'react';
import { ShieldCheck, Cpu } from 'lucide-react';

interface HeaderProps {
  title: string;
  subtitle?: string;
  modelName?: string;
}

export function Header({ title, subtitle, modelName }: HeaderProps) {
  return (
    <header className="h-16 border-b border-zinc-800/80 bg-[#0d0d14]/60 backdrop-blur px-8 flex items-center justify-between">
      <div>
        <h1 className="text-base font-semibold text-white tracking-tight">{title}</h1>
        {subtitle && <p className="text-xs text-zinc-400">{subtitle}</p>}
      </div>
      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-zinc-900/80 border border-zinc-800 text-xs text-zinc-400 font-mono">
          <Cpu className="w-3.5 h-3.5 text-blue-400" />
          <span>{modelName ? `Gemini · ${modelName}` : 'Gemini provider'}</span>
        </div>
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-950/40 border border-emerald-800/40 text-xs text-emerald-400">
          <ShieldCheck className="w-3.5 h-3.5" />
          <span>Docker sandbox</span>
        </div>
      </div>
    </header>
  );
}
