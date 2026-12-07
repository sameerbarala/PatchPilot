import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Header } from '@/components/layout/Header';
import { StatCard } from '@/components/common/StatCard';
import { StatusBadge } from '@/components/common/StatusBadge';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import {
  GitBranch,
  Bug,
  CheckCircle2,
  XCircle,
  GitPullRequest,
  Cpu,
  RotateCcw,
  ArrowRight,
  ExternalLink,
  Plus
} from 'lucide-react';
import { api } from '@/services/api';
import { DashboardStats, AnalysisRunSummary } from '@/types';

export function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [recentRuns, setRecentRuns] = useState<AnalysisRunSummary[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    async function loadData() {
      try {
        const [statsData, runsData] = await Promise.all([
          api.getDashboardStats(),
          api.listRuns()
        ]);
        setStats(statsData);
        setRecentRuns(runsData.slice(0, 8));
      } catch (err) {
        setLoadError(err instanceof Error ? err.message : 'Unable to load dashboard data.');
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background">
      <Header
        title="Dashboard"
        subtitle="Real-time multi-agent bug fixing performance and system metrics"
      />

      <div className="p-8 space-y-8 overflow-y-auto">
        {loadError && <div role="alert" className="rounded-lg border border-amber-800/50 bg-amber-950/20 px-4 py-3 text-sm text-amber-300">{loadError}</div>}
        {/* Call to action bar */}
        <div className="flex items-center justify-between p-6 rounded-xl border border-blue-500/20 bg-gradient-to-r from-blue-950/30 via-[#12121a] to-[#12121a]">
          <div>
            <h2 className="text-lg font-bold text-white">Automate Bug Fixing from GitHub Issues</h2>
            <p className="text-xs text-zinc-400 mt-1">Submit an issue URL to trigger Planner, Coder, Tester, and Reviewer multi-agent workflow.</p>
          </div>
          <Link to="/analysis/new">
            <Button size="md" className="gap-2">
              <Plus className="w-4 h-4" />
              <span>Start New Bug Analysis</span>
            </Button>
          </Link>
        </div>

        {/* 7 Core Statistical Metrics */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            title="Repositories"
            value={stats?.total_repos ?? 0}
            subtitle="Accessible in workspace"
            icon={GitBranch}
          />
          <StatCard
            title="Issues Analyzed"
            value={stats?.total_issues ?? 0}
            subtitle="Total bug runs executed"
            icon={Bug}
          />
          <StatCard
            title="Successful Fixes"
            value={stats?.successful_fixes ?? 0}
            subtitle="Verified by tests & review"
            icon={CheckCircle2}
          />
          <StatCard
            title="Failed Attempts"
            value={stats?.failed_attempts ?? 0}
            subtitle="Exceeded 3 retry budget"
            icon={XCircle}
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <StatCard
            title="Pull Requests Opened"
            value={stats?.prs_created ?? 0}
            subtitle="Awaiting human developer review"
            icon={GitPullRequest}
          />
          <StatCard
            title="Tokens Consumed"
            value={(stats?.total_tokens ?? 0).toLocaleString()}
            subtitle="Across all LLM agent calls"
            icon={Cpu}
          />
          <StatCard
            title="Avg Attempts per Fix"
            value={stats?.avg_attempts ? stats.avg_attempts.toFixed(1) : '1.0'}
            subtitle="Bounded by max 3 attempts"
            icon={RotateCcw}
          />
        </div>
        <p className="-mt-6 text-[11px] text-zinc-500">Token totals use provider-reported usage only; unavailable measurements are never estimated.</p>

        {/* Recent Bug-Fixing Runs Table */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Bug-Fixing Runs</CardTitle>
              <p className="text-xs text-zinc-400 mt-0.5">Audit log of multi-agent investigations and patches</p>
            </div>
            <Link to="/history" className="text-xs text-blue-400 hover:text-blue-300 flex items-center gap-1">
              <span>View all runs</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            {recentRuns.length === 0 ? (
              <div className="p-12 text-center text-sm text-zinc-500">
                No analysis runs recorded yet. Click "Start New Bug Analysis" to begin.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-zinc-900/60 text-zinc-400 border-b border-zinc-800/80 font-mono">
                    <tr>
                      <th className="py-3 px-6">Repository</th>
                      <th className="py-3 px-6">Issue Title</th>
                      <th className="py-3 px-6">Status</th>
                      <th className="py-3 px-6">Attempts</th>
                      <th className="py-3 px-6">Tokens</th>
                      <th className="py-3 px-6 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/50">
                    {recentRuns.map((r) => (
                      <tr key={r.id} className="hover:bg-zinc-800/30 transition-colors">
                        <td className="py-3.5 px-6 font-mono font-medium text-zinc-300">{r.repository_name || '—'}</td>
                        <td className="py-3.5 px-6 text-zinc-200 font-medium max-w-xs truncate">{r.issue_title || r.issue_url}</td>
                        <td className="py-3.5 px-6">
                          <StatusBadge status={r.status} />
                        </td>
                        <td className="py-3.5 px-6 font-mono text-zinc-400">{r.current_attempt} / 3</td>
                        <td className="py-3.5 px-6 font-mono text-zinc-400">{r.total_tokens.toLocaleString()}</td>
                        <td className="py-3.5 px-6 text-right">
                          <Link to={`/analysis/${r.id}`}>
                            <Button variant="ghost" size="sm" className="gap-1 text-xs">
                              <span>Open Workspace</span>
                              <ExternalLink className="w-3.5 h-3.5" />
                            </Button>
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
