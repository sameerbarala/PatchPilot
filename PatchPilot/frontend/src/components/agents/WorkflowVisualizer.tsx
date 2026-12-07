import React from 'react';
import { Compass, Code2, FlaskConical, ShieldAlert, ArrowRight, RotateCcw } from 'lucide-react';
import { RunStatus } from '@/types';

interface WorkflowVisualizerProps {
  currentStage: RunStatus | string;
  attempt: number;
  maxAttempts: number;
}

export function WorkflowVisualizer({ currentStage, attempt, maxAttempts }: WorkflowVisualizerProps) {
  const stage = currentStage.toLowerCase();

  const stages = [
    { id: 'planner', name: 'Planner Agent', icon: Compass, desc: 'Fault Localization' },
    { id: 'coder', name: 'Coder Agent', icon: Code2, desc: 'Minimal Unified Diff' },
    { id: 'tester', name: 'Tester Agent', icon: FlaskConical, desc: 'Isolated Sandbox' },
    { id: 'reviewer', name: 'Reviewer Agent', icon: ShieldAlert, desc: 'Quality & Safety Audit' },
  ];
  const activeStageId = ({
    planning: 'planner',
    coding: 'coder',
    testing: 'tester',
    reviewing: 'reviewer',
  } as Record<string, string>)[stage];
  const activeIndex = stages.findIndex((item) => item.id === activeStageId);
  const isWorkflowActive = activeIndex >= 0;
  const progressPercent = stage === 'completed'
    ? 100
    : isWorkflowActive
      ? (activeIndex / (stages.length - 1)) * 100
      : 0;

  return (
    <div className="rounded-xl border border-zinc-800 bg-[#101018] p-6 shadow-xl">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-sm font-semibold text-white tracking-wide uppercase">Multi-Agent Stateful Graph</h2>
          <p className="text-xs text-zinc-400 mt-0.5">LangGraph Directed Cycle with Bounded Retry Loop</p>
        </div>
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-xs">
          <RotateCcw className="w-3.5 h-3.5 text-amber-400" />
          <span className="text-zinc-400">Attempt:</span>
          <span className="font-semibold text-amber-400 font-mono">{attempt} / {maxAttempts}</span>
        </div>
      </div>

      <div className="relative flex items-center justify-between">
        {/* The progress fill and marker advance only as backend stages advance. */}
        <div aria-hidden="true" className="absolute left-6 right-6 top-6 h-0.5 bg-zinc-800">
          <div
            className={`h-full bg-emerald-500/80 transition-[width] duration-700 ease-out ${isWorkflowActive ? 'animate-pulse' : ''}`}
            style={{ width: `${progressPercent}%` }}
          />
          {isWorkflowActive && (
            <div
              className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-blue-300 bg-blue-500 shadow-[0_0_12px_rgba(96,165,250,0.8)] transition-[left] duration-700 ease-in-out"
              style={{ left: `${progressPercent}%` }}
            >
              <span className="absolute inset-0 rounded-full bg-blue-400/70 animate-ping" />
            </div>
          )}
        </div>

        {stages.map((st, i) => {
          const isActive = activeStageId === st.id;
          const isPast =
            stage === 'completed' ||
            (stage === 'reviewer' && i < 3) ||
            (stage === 'testing' && i < 2) ||
            (stage === 'coding' && i < 1);

          return (
            <div key={st.id} className="relative z-10 flex flex-col items-center">
              <div
                className={`w-12 h-12 rounded-xl flex items-center justify-center border transition-all duration-300 ${
                  isActive
                    ? 'bg-blue-600 text-white border-blue-400 shadow-lg shadow-blue-500/30 scale-110 ring-4 ring-blue-500/20'
                    : isPast
                    ? 'bg-emerald-950/80 text-emerald-400 border-emerald-700/60'
                    : 'bg-zinc-900 text-zinc-500 border-zinc-800'
                }`}
              >
                <st.icon className="w-5 h-5" />
              </div>
              <span className={`text-xs font-semibold mt-3 ${isActive ? 'text-blue-400' : isPast ? 'text-emerald-400' : 'text-zinc-400'}`}>
                {st.name}
              </span>
              <span className="text-[10px] text-zinc-500 mt-0.5">{st.desc}</span>
            </div>
          );
        })}
      </div>

      {/* Feedback Loop Indicator */}
      <div className="mt-6 pt-4 border-t border-zinc-800/60 flex items-center justify-between text-[11px] text-zinc-500 font-mono">
        <span className="flex items-center gap-1.5 text-zinc-400">
          <ArrowRight className="w-3.5 h-3.5 text-blue-400" />
          Linear Pipeline: Planner &rarr; Coder &rarr; Tester &rarr; Reviewer
        </span>
        <span className="flex items-center gap-1.5 text-amber-400/90">
          <RotateCcw className="w-3.5 h-3.5" />
          Feedback Edge: Tester/Reviewer Failure &rarr; Coder (Bounded by 3 Attempts)
        </span>
      </div>
    </div>
  );
}
