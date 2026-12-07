import React from 'react';
import { Link } from 'react-router-dom';
import {
  Compass,
  Code2,
  FlaskConical,
  ShieldAlert,
  ArrowRight,
  ShieldCheck,
  Cpu,
  Layers,
  Terminal,
  FileCheck2,
  Zap,
  Lock
} from 'lucide-react';
import { Button } from '@/components/ui/button';

export function LandingPage() {
  return (
    <div className="min-h-screen bg-background text-zinc-100 selection:bg-blue-600 selection:text-white">
      {/* Top Navbar */}
      <header className="border-b border-zinc-800/80 bg-[#0d0d14]/80 backdrop-blur sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-blue-600/20 border border-blue-500/40 flex items-center justify-center text-blue-400">
              <ShieldAlert className="w-5 h-5" />
            </div>
            <div>
              <span className="font-bold tracking-tight text-white text-lg">PatchPilot</span>
              <span className="text-[10px] text-zinc-400 font-mono ml-2 border border-zinc-800 px-1.5 py-0.5 rounded">v1.0</span>
            </div>
          </div>
          <div className="flex items-center gap-4">
            <Link to="/history" className="text-sm text-zinc-400 hover:text-white">Run History</Link>
            <Link to="/settings" className="text-sm text-zinc-400 hover:text-white">Settings</Link>
            <Link to="/dashboard">
              <Button size="sm">Go to Dashboard</Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative pt-24 pb-20 px-6 overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-blue-900/15 via-background to-background -z-10" />
        <div className="max-w-4xl mx-auto text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-950/60 border border-blue-800/50 text-blue-400 text-xs font-medium mb-6">
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Academic Mini Project 2026-27 &bull; BMSIT&amp;M Dept of CSBS</span>
          </div>
          <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-white leading-tight">
            Token-Efficient Multi-Agent <br />
            <span className="bg-gradient-to-r from-blue-400 via-indigo-300 to-purple-400 bg-clip-text text-transparent">
              Code Review &amp; Bug-Fix Assistant
            </span>
          </h1>
          <p className="mt-6 text-lg text-zinc-400 max-w-2xl mx-auto leading-relaxed">
            Automates the complete bug lifecycle for Python repositories. Four specialized AI agents triage, patch, execute isolated pytest suites in Docker, and conduct peer review before creating a GitHub pull request.
          </p>

          <div className="mt-10 flex items-center justify-center gap-4">
            <Link to="/analysis/new">
              <Button size="lg" className="gap-2 shadow-xl shadow-blue-600/25">
                <span>Start Bug Analysis</span>
                <ArrowRight className="w-4 h-4" />
              </Button>
            </Link>
            <Link to="/dashboard">
              <Button variant="secondary" size="lg">
                View Dashboard
              </Button>
            </Link>
          </div>

          <div className="mt-8 flex items-center justify-center gap-6 text-xs text-zinc-500 font-mono">
            <span className="flex items-center gap-1.5"><Lock className="w-3.5 h-3.5 text-emerald-400" /> Isolated Docker Sandbox</span>
            <span className="flex items-center gap-1.5"><Zap className="w-3.5 h-3.5 text-blue-400" /> Bounded 3-Attempt Retry Loop</span>
            <span className="flex items-center gap-1.5"><ShieldAlert className="w-3.5 h-3.5 text-purple-400" /> Zero Auto-Merge Guarantee</span>
          </div>
        </div>
      </section>

      {/* The 4 AI Agents */}
      <section className="py-20 px-6 border-t border-zinc-800/80 bg-[#0c0c12]">
        <div className="max-w-6xl mx-auto">
          <div className="text-center mb-16">
            <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">The Four Specialized AI Agents</h2>
            <p className="mt-2 text-sm text-zinc-400">Simulating a dedicated software engineering team coordinated as a stateful LangGraph.</p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            <div className="p-6 rounded-xl border border-zinc-800 bg-[#12121a] hover:border-blue-500/50 transition-all">
              <div className="w-10 h-10 rounded-lg bg-blue-950/60 border border-blue-800/50 flex items-center justify-center text-blue-400 mb-4">
                <Compass className="w-5 h-5" />
              </div>
              <h3 className="text-base font-semibold text-white">1. Planner Agent</h3>
              <p className="mt-2 text-xs text-zinc-400 leading-relaxed">
                Token-efficient repository exploration using AST summaries. Diagnoses root cause, ranks suspect files and functions, and drafts a structured fix plan. Strictly read-only.
              </p>
            </div>

            <div className="p-6 rounded-xl border border-zinc-800 bg-[#12121a] hover:border-emerald-500/50 transition-all">
              <div className="w-10 h-10 rounded-lg bg-emerald-950/60 border border-emerald-800/50 flex items-center justify-center text-emerald-400 mb-4">
                <Code2 className="w-5 h-5" />
              </div>
              <h3 className="text-base font-semibold text-white">2. Coder Agent</h3>
              <p className="mt-2 text-xs text-zinc-400 leading-relaxed">
                Generates minimal unified diff patches. Mechanically forbids modifying existing test suites. Adapts to feedback from failed test attempts or reviewer change requests.
              </p>
            </div>

            <div className="p-6 rounded-xl border border-zinc-800 bg-[#12121a] hover:border-amber-500/50 transition-all">
              <div className="w-10 h-10 rounded-lg bg-amber-950/60 border border-amber-800/50 flex items-center justify-center text-amber-400 mb-4">
                <FlaskConical className="w-5 h-5" />
              </div>
              <h3 className="text-base font-semibold text-white">3. Tester Agent</h3>
              <p className="mt-2 text-xs text-zinc-400 leading-relaxed">
                Generates a bug reproduction test, verifies failure on unpatched code, applies diff to fresh workspace, and executes pytest inside an isolated Docker sandbox with network disabled.
              </p>
            </div>

            <div className="p-6 rounded-xl border border-zinc-800 bg-[#12121a] hover:border-purple-500/50 transition-all">
              <div className="w-10 h-10 rounded-lg bg-purple-950/60 border border-purple-800/50 flex items-center justify-center text-purple-400 mb-4">
                <ShieldAlert className="w-5 h-5" />
              </div>
              <h3 className="text-base font-semibold text-white">4. Reviewer Agent</h3>
              <p className="mt-2 text-xs text-zinc-400 leading-relaxed">
                Conducts independent peer audit of the candidate patch. Verifies correctness, scope minimality, code style, and safety before approving pull request creation.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Tech Stack */}
      <section className="py-16 px-6 border-t border-zinc-800/80">
        <div className="max-w-5xl mx-auto">
          <h2 className="text-xl font-bold text-center text-white mb-8">Production Technology Stack</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-center">
            <div className="p-4 rounded-lg bg-zinc-900/40 border border-zinc-800">
              <p className="text-xs text-zinc-400">Agent Orchestration</p>
              <p className="text-sm font-semibold text-white mt-1">LangGraph &amp; Gemini 3</p>
            </div>
            <div className="p-4 rounded-lg bg-zinc-900/40 border border-zinc-800">
              <p className="text-xs text-zinc-400">Backend API</p>
              <p className="text-sm font-semibold text-white mt-1">FastAPI &amp; SQLAlchemy</p>
            </div>
            <div className="p-4 rounded-lg bg-zinc-900/40 border border-zinc-800">
              <p className="text-xs text-zinc-400">Frontend SaaS</p>
              <p className="text-sm font-semibold text-white mt-1">React, Vite &amp; Tailwind</p>
            </div>
            <div className="p-4 rounded-lg bg-zinc-900/40 border border-zinc-800">
              <p className="text-xs text-zinc-400">Sandbox Isolation</p>
              <p className="text-sm font-semibold text-white mt-1">Docker &amp; Pytest</p>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="py-8 px-6 border-t border-zinc-800/80 bg-[#09090e] text-center text-xs text-zinc-500">
        <p>PatchPilot &bull; Developed by Sameer Barala, Ayush Kumar, Harsh Jha, Himanshu Kaushik</p>
        <p className="mt-1">Guide: Prof. Udayaprasad P.K &bull; BMS Institute of Technology and Management, Bengaluru</p>
      </footer>
    </div>
  );
}
