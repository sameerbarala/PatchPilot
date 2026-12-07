import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { Header } from '@/components/layout/Header';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  GitPullRequest,
  CheckCircle2,
  XCircle,
  ExternalLink,
  ShieldAlert,
  ArrowLeft,
  AlertTriangle
} from 'lucide-react';
import { api } from '@/services/api';
import { PullRequest, AnalysisRun } from '@/types';

export function PullRequestPage() {
  const { runId } = useParams<{ runId: string }>();
  const [pr, setPr] = useState<PullRequest | null>(null);
  const [run, setRun] = useState<AnalysisRun | null>(null);
  const [decisionComment, setDecisionComment] = useState<string>('');
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [actionResult, setActionResult] = useState<string | null>(null);

  useEffect(() => {
    async function loadData() {
      if (!runId) return;
      try {
        const [prData, runData] = await Promise.all([
          api.getPullRequest(runId).catch(() => null),
          api.getRunStatus(runId)
        ]);
        setPr(prData);
        setRun(runData);
      } catch (err) {
        console.error(err);
      }
    }
    loadData();
  }, [runId]);

  async function handleApprove() {
    if (!runId) return;
    setSubmitting(true);
    try {
      const updated = await api.approvePullRequest(runId, decisionComment);
      setPr(updated);
      setActionResult('Approved! Pull Request is ready for a human maintainer to merge on GitHub.');
    } catch (err: any) {
      alert('Error approving PR: ' + err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReject() {
    if (!runId) return;
    setSubmitting(true);
    try {
      const updated = await api.rejectPullRequest(runId, decisionComment);
      setPr(updated);
      setActionResult('Rejected. The Pull Request was closed on GitHub with your feedback comment.');
    } catch (err: any) {
      alert('Error rejecting PR: ' + err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background">
      <Header
        title="Pull Request Governance"
        subtitle="Human-in-the-Loop Approval Gate: PatchPilot NEVER automatically merges pull requests."
      />

      <div className="p-8 space-y-6 overflow-y-auto max-w-4xl mx-auto w-full">
        {/* Navigation */}
        <div className="flex items-center justify-between">
          <Link to={`/analysis/${runId}`}>
            <Button variant="ghost" size="sm" className="gap-2">
              <ArrowLeft className="w-4 h-4" />
              <span>Back to Workspace</span>
            </Button>
          </Link>
          <div className="flex items-center gap-2">
            <span className="text-xs text-zinc-400">PR Status:</span>
            <Badge variant={pr?.status === 'approved' ? 'success' : pr?.status === 'rejected' ? 'error' : 'default'}>
              {pr?.status || 'Open'}
            </Badge>
          </div>
        </div>

        {/* PR Details Card */}
        <Card className="border-purple-500/30">
          <CardHeader className="bg-purple-950/20 border-b border-purple-900/30">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-lg bg-purple-950 border border-purple-800 text-purple-400">
                  <GitPullRequest className="w-5 h-5" />
                </div>
                <div>
                  <CardTitle className="text-base text-white">
                    {pr?.title || `Fix: ${run?.issue_title} (PatchPilot PR)`}
                  </CardTitle>
                  <p className="text-xs text-zinc-400 font-mono mt-0.5">
                    Branch: {pr?.branch_name || 'patchpilot/fix-issue-42'} &bull; Target: main
                  </p>
                </div>
              </div>
              {pr?.github_pr_url && (
                <a
                  href={pr.github_pr_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs text-zinc-200 border border-zinc-700"
                >
                  <span>View on GitHub</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              )}
            </div>
          </CardHeader>
          <CardContent className="space-y-6 pt-6">
            {/* PR Description Body */}
            <div>
              <span className="text-xs font-semibold text-zinc-400 uppercase tracking-wider block mb-2">
                Automated Pull Request Description:
              </span>
              <div className="p-4 rounded-lg bg-zinc-950 border border-zinc-800 text-xs text-zinc-300 whitespace-pre-wrap font-mono leading-relaxed max-h-56 overflow-y-auto">
                {pr?.body || run?.issue_body || 'Pull request details.'}
              </div>
            </div>

            {/* Zero Auto-Merge Banner */}
            <div className="p-4 rounded-lg bg-amber-950/30 border border-amber-800/40 text-xs text-amber-300 flex items-start gap-3">
              <ShieldAlert className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold">Human Authority Requirement (R4):</p>
                <p className="mt-0.5 text-amber-200/80 leading-relaxed">
                  The system has no code path capable of calling GitHub's merge endpoint. Approving this PR records developer sign-off, leaving the branch in place for a human repository maintainer to merge.
                </p>
              </div>
            </div>

            {/* Decision Controls */}
            {pr?.human_verdict ? (
              <div className="p-4 rounded-lg bg-zinc-900 border border-zinc-800 text-xs space-y-1">
                <span className="text-zinc-400 font-medium">Recorded Human Decision:</span>
                <p className="text-sm font-semibold text-white capitalize">{pr.human_verdict}</p>
                {pr.human_comment && <p className="text-zinc-400 italic mt-1">"{pr.human_comment}"</p>}
              </div>
            ) : (
              <div className="space-y-4 pt-2 border-t border-zinc-800">
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Reviewer Sign-off / Rejection Comment:
                  </label>
                  <textarea
                    rows={3}
                    placeholder="Provide developer feedback, sign-off notes, or reason for rejection..."
                    value={decisionComment}
                    onChange={(e) => setDecisionComment(e.target.value)}
                    className="w-full rounded-lg border border-zinc-800 bg-zinc-900/90 p-3 text-xs text-zinc-200 placeholder:text-zinc-500 focus:outline-none focus:ring-2 focus:ring-blue-500/50"
                  />
                </div>

                <div className="flex items-center justify-end gap-3">
                  <Button
                    variant="destructive"
                    onClick={handleReject}
                    disabled={submitting}
                    className="gap-2"
                  >
                    <XCircle className="w-4 h-4" />
                    <span>Reject &amp; Close PR</span>
                  </Button>
                  <Button
                    variant="primary"
                    onClick={handleApprove}
                    disabled={submitting}
                    className="gap-2 bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/20"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    <span>Approve Pull Request</span>
                  </Button>
                </div>
              </div>
            )}

            {actionResult && (
              <div className="p-3 rounded-lg bg-emerald-950/40 text-emerald-400 border border-emerald-800/40 text-xs">
                {actionResult}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
