import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Header } from '@/components/layout/Header';
import { StatusBadge } from '@/components/common/StatusBadge';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { History, ExternalLink, Filter, RotateCcw } from 'lucide-react';
import { api } from '@/services/api';
import { AnalysisRunSummary } from '@/types';

export function RunHistoryPage() {
  const [runs, setRuns] = useState<AnalysisRunSummary[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    loadRuns();
  }, [statusFilter]);

  async function loadRuns() {
    setLoading(true);
    try {
      const data = await api.listRuns(statusFilter || undefined);
      setRuns(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background">
      <Header
        title="Analysis Run History"
        subtitle="Complete audit trail of previous multi-agent bug investigations, diffs, and verdicts"
      />

      <div className="p-8 space-y-6 overflow-y-auto">
        {/* Filter Toolbar */}
        <div className="flex items-center justify-between p-4 rounded-xl border border-zinc-800 bg-[#12121a]">
          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-zinc-500" />
            <span className="text-xs font-medium text-zinc-400">Filter by Status:</span>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="bg-zinc-900 border border-zinc-800 rounded-lg px-3 py-1.5 text-xs text-zinc-200 focus:outline-none focus:ring-1 focus:ring-blue-500"
            >
              <option value="">All Statuses</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
              <option value="no_change">No patch proposed</option>
              <option value="running">Running</option>
            </select>
          </div>
          <Button variant="ghost" size="sm" onClick={loadRuns} className="gap-1.5 text-xs">
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Refresh</span>
          </Button>
        </div>

        {/* Runs Table */}
        <Card>
          <CardContent className="p-0">
            {runs.length === 0 ? (
              <div className="p-16 text-center text-sm text-zinc-500">
                No runs found matching the filter criteria.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-zinc-900/60 text-zinc-400 border-b border-zinc-800/80 font-mono">
                    <tr>
                      <th className="py-3.5 px-6">Date</th>
                      <th className="py-3.5 px-6">Repository</th>
                      <th className="py-3.5 px-6">Issue Title</th>
                      <th className="py-3.5 px-6">Status</th>
                      <th className="py-3.5 px-6">Attempts</th>
                      <th className="py-3.5 px-6">Tokens</th>
                      <th className="py-3.5 px-6">Pull Request</th>
                      <th className="py-3.5 px-6 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/50">
                    {runs.map((r) => (
                      <tr key={r.id} className="hover:bg-zinc-800/30 transition-colors">
                        <td className="py-3.5 px-6 font-mono text-zinc-500">
                          {new Date(r.created_at).toLocaleDateString()}
                        </td>
                        <td className="py-3.5 px-6 font-mono font-medium text-zinc-300">
                          {r.repository_name || '—'}
                        </td>
                        <td className="py-3.5 px-6 text-zinc-200 font-medium max-w-xs truncate">
                          {r.issue_title || r.issue_url}
                        </td>
                        <td className="py-3.5 px-6">
                          <StatusBadge status={r.status} />
                        </td>
                        <td className="py-3.5 px-6 font-mono text-zinc-400">{r.current_attempt} / 3</td>
                        <td className="py-3.5 px-6 font-mono text-zinc-400">
                          {r.total_tokens.toLocaleString()}
                        </td>
                        <td className="py-3.5 px-6 font-mono">
                          {r.pr_url ? (
                            <a
                              href={r.pr_url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-purple-400 hover:underline flex items-center gap-1"
                            >
                              <span>PR Opened</span>
                              <ExternalLink className="w-3 h-3" />
                            </a>
                          ) : (
                            <span className="text-zinc-600">None</span>
                          )}
                        </td>
                        <td className="py-3.5 px-6 text-right">
                          <Link to={`/analysis/${r.id}`}>
                            <Button variant="ghost" size="sm" className="gap-1 text-xs">
                              <span>Inspect</span>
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
