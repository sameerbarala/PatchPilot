import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { StatusBadge } from '@/components/common/StatusBadge';
import { ChevronDown, ChevronUp, Clock, Bot, Cpu } from 'lucide-react';
import { AgentExecution } from '@/types';

interface AgentCardProps {
  name: string;
  roleDescription: string;
  icon: React.ElementType;
  execution?: AgentExecution;
  isActive?: boolean;
}

export function AgentCard({ name, roleDescription, icon: Icon, execution, isActive }: AgentCardProps) {
  const [expanded, setExpanded] = useState<boolean>(false);

  // The persisted execution is the last completed attempt. During a new
  // attempt, the run stage is authoritative and must override that stale row.
  const status = isActive ? 'running' : execution?.status ?? 'waiting';
  const duration = isActive ? 'In progress' : execution ? `${execution.execution_time_ms}ms` : '--';

  return (
    <Card className={`transition-all duration-200 ${isActive ? 'border-blue-500/50 shadow-blue-500/10 ring-1 ring-blue-500/20' : 'border-zinc-800/80'}`}>
      <CardHeader className="py-4 px-6 flex flex-row items-center justify-between space-y-0">
        <div className="flex items-center gap-3">
          <div className={`p-2.5 rounded-lg border ${isActive ? 'bg-blue-600/20 border-blue-500/40 text-blue-400' : 'bg-zinc-800/40 border-zinc-700/40 text-zinc-400'}`}>
            <Icon className={`w-5 h-5 ${isActive ? 'animate-pulse' : ''}`} />
          </div>
          <div>
            <CardTitle className="text-sm font-semibold">{name}</CardTitle>
            <p className="text-xs text-zinc-400">{roleDescription}</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-xs text-zinc-500 font-mono">
            <Clock className="w-3.5 h-3.5" />
            <span>{duration}</span>
          </div>
          <StatusBadge status={status} />
          {execution && (
            <button
              onClick={() => setExpanded(!expanded)}
              className="p-1 rounded hover:bg-zinc-800 text-zinc-400 hover:text-white"
            >
              {expanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
            </button>
          )}
        </div>
      </CardHeader>

      <CardContent className="py-3 px-6 text-xs text-zinc-300 bg-zinc-950/40 border-t border-zinc-800/40">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <span className="text-zinc-500 font-medium block mb-0.5">Input Summary:</span>
            <p className="text-zinc-400 truncate">{execution?.input_summary || 'Waiting for input...'}</p>
          </div>
          <div>
            <span className="text-zinc-500 font-medium block mb-0.5">Output Summary:</span>
            <p className="text-zinc-300 truncate">{execution?.output_summary || 'No output generated yet.'}</p>
          </div>
        </div>

        {expanded && execution?.output_data && (
          <div className="mt-4 pt-4 border-t border-zinc-800/60 font-mono text-[11px]">
            <span className="text-zinc-400 font-semibold mb-2 block">Detailed Structured JSON Output:</span>
            <pre className="p-3 bg-[#0a0a0f] border border-zinc-800 rounded-lg overflow-x-auto text-blue-300 max-h-60 whitespace-pre-wrap">
              {JSON.stringify(execution.output_data, null, 2)}
            </pre>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
