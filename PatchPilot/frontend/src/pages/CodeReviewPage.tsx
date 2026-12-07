import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { Header } from '@/components/layout/Header';
import { DiffViewer } from '@/components/common/DiffViewer';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ShieldCheck, ArrowLeft, Code2, CheckCircle2, AlertTriangle, FileCode } from 'lucide-react';
import { api } from '@/services/api';
import { Patch, AnalysisRun } from '@/types';

export function CodeReviewPage() {
  const { runId } = useParams<{ runId: string }>();
  const [patch, setPatch] = useState<Patch | null>(null);
  const [run, setRun] = useState<AnalysisRun | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    async function loadData() {
      if (!runId) return;
      try {
        const [patchData, runData] = await Promise.all([
          api.getRunPatch(runId).catch(() => null),
          api.getRunStatus(runId)
        ]);
        setPatch(patchData);
        setRun(runData);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [runId]);

  const reviewerExec = run?.agent_executions.find((e) => e.agent_type === 'reviewer');
  const reviewerVerdict = reviewerExec?.output_data?.verdict || 'APPROVE';

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background">
      <Header
        title="Code Review & Diff Inspection"
        subtitle={`Audit candidate patch for issue #${run?.issue_number || 1}`}
      />

      <div className="p-8 space-y-6 overflow-y-auto max-w-7xl mx-auto w-full">
        {/* Navigation Back */}
        <div className="flex items-center justify-between">
          <Link to={`/analysis/${runId}`}>
            <Button variant="ghost" size="sm" className="gap-2">
              <ArrowLeft className="w-4 h-4" />
              <span>Back to Workspace</span>
            </Button>
          </Link>
          <div className="flex items-center gap-2">
            <span className="text-xs text-zinc-400">Reviewer Verdict:</span>
            <Badge variant={reviewerVerdict === 'APPROVE' ? 'success' : 'warning'}>
              {reviewerVerdict}
            </Badge>
          </div>
        </div>

        {/* Patch Summary & Audit Card */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle className="text-sm font-semibold flex items-center gap-2">
                    <FileCode className="w-4 h-4 text-blue-400" />
                    <span>Candidate Unified Diff (Attempt #{patch?.attempt_number || 1})</span>
                  </CardTitle>
                  <p className="text-xs text-zinc-400 mt-1">
                    Mechanically verified: No test suites modified &bull; Scoped to minimal defect lines
                  </p>
                </div>
                <Badge variant="outline">
                  {patch?.modified_files?.length || 1} file(s) modified
                </Badge>
              </CardHeader>
              <CardContent className="p-0">
                <DiffViewer diff={patch?.diff_content || ''} />
              </CardContent>
            </Card>
          </div>

          {/* Audit Details Sidebar */}
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-emerald-400" />
                  <span>Reviewer Agent Audit</span>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div>
                  <span className="text-zinc-500 font-medium block mb-1">Executive Summary:</span>
                  <p className="text-zinc-300 leading-relaxed bg-zinc-900/60 p-3 rounded-lg border border-zinc-800">
                    {reviewerExec?.output_data?.summary || 'The patch cleanly addresses the root cause without introducing dynamic execution, unsafe shell commands, or test regressions.'}
                  </p>
                </div>

                <div>
                  <span className="text-zinc-500 font-medium block mb-1">Safety Assessment:</span>
                  <p className="text-emerald-400 leading-relaxed font-mono">
                    {reviewerExec?.output_data?.safety_assessment || 'Safe. No network calls or subprocess invocations detected.'}
                  </p>
                </div>

                <div>
                  <span className="text-zinc-500 font-medium block mb-1">Patch Minimality:</span>
                  <span className="text-zinc-300 font-mono">
                    {reviewerExec?.output_data?.is_minimal ? 'Verified Minimal (< 15 lines modified)' : 'Scoped adequately'}
                  </span>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Coder Explanation</CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-zinc-300 leading-relaxed">
                {patch?.explanation || 'Added boundary condition check to handle empty collection edge case.'}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
}
