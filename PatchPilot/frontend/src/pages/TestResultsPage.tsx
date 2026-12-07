import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { Header } from '@/components/layout/Header';
import { TerminalOutput } from '@/components/common/TerminalOutput';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, Box } from 'lucide-react';
import { api } from '@/services/api';
import { TestReport, AnalysisRun } from '@/types';

export function TestResultsPage() {
  const { runId } = useParams<{ runId: string }>();
  const [testReport, setTestReport] = useState<TestReport | null>(null);
  const [run, setRun] = useState<AnalysisRun | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    async function loadData() {
      if (!runId) return;
      try {
        const [tests, runData] = await Promise.all([
          api.getRunTests(runId).catch(() => null),
          api.getRunStatus(runId)
        ]);
        setTestReport(tests);
        setRun(runData);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [runId]);

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background">
      <Header
        title="Pytest Sandbox Test Results"
        subtitle="Verification against project test suite and newly generated reproduction test inside Docker"
      />

      <div className="p-8 space-y-6 overflow-y-auto max-w-6xl mx-auto w-full">
        {/* Navigation */}
        <div className="flex items-center justify-between">
          <Link to={`/analysis/${runId}`}>
            <Button variant="ghost" size="sm" className="gap-2">
              <ArrowLeft className="w-4 h-4" />
              <span>Back to Workspace</span>
            </Button>
          </Link>
          <div className="flex items-center gap-2">
            <span className="text-xs text-zinc-400">Docker Sandbox:</span>
            <Badge variant={testReport?.docker_status === 'completed' ? 'success' : 'default'}>
              {testReport?.docker_status === 'completed' ? 'Executed (network=none)' : testReport?.docker_status || 'Not executed'}
            </Badge>
          </div>
        </div>

        {!loading && !testReport && (
          <Card>
            <CardContent className="py-6 text-sm text-muted-foreground">
              No test report is available for this run. Tests may not have started, or the report could not be loaded.
              {run?.error_message && <p className="mt-2 text-rose-300">{run.error_message}</p>}
            </CardContent>
          </Card>
        )}

        {/* Test Summary Stats */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="p-4 rounded-xl border border-zinc-800 bg-[#12121a]">
            <p className="text-xs text-zinc-400">Total Tests</p>
            <p className="text-2xl font-bold text-white mt-1">{testReport ? testReport.total_tests : '—'}</p>
          </div>
          <div className="p-4 rounded-xl border border-emerald-800/40 bg-emerald-950/20">
            <p className="text-xs text-emerald-400">Passed Tests</p>
            <p className="text-2xl font-bold text-emerald-400 mt-1">{testReport ? testReport.passed_tests : '—'}</p>
          </div>
          <div className="p-4 rounded-xl border border-rose-800/40 bg-rose-950/20">
            <p className="text-xs text-rose-400">Failed Tests</p>
            <p className="text-2xl font-bold text-rose-400 mt-1">{testReport ? testReport.failed_tests : '—'}</p>
          </div>
          <div className="p-4 rounded-xl border border-zinc-800 bg-[#12121a]">
            <p className="text-xs text-zinc-400">Execution Time</p>
            <p className="text-2xl font-bold text-blue-400 mt-1">{testReport ? `${testReport.execution_time_ms}ms` : '—'}</p>
          </div>
        </div>

        {/* Reproduction Test Section */}
        {testReport?.reproduction_test_code && (
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-semibold flex items-center gap-2">
                <Box className="w-4 h-4 text-purple-400" />
                <span>Tester Agent Reproduction Test (tests/test_patchpilot_reproduce.py)</span>
              </CardTitle>
              <p className="text-xs text-zinc-400">
                Synthesized once per issue; verified to fail on unpatched repository and pass on patched repository.
              </p>
            </CardHeader>
            <CardContent className="p-0">
              <pre className="p-4 bg-[#09090e] border-t border-zinc-800 font-mono text-xs text-purple-300 overflow-x-auto leading-relaxed">
                {testReport.reproduction_test_code}
              </pre>
            </CardContent>
          </Card>
        )}

        {/* Terminal Pytest Output */}
        <TerminalOutput
          logs={testReport?.condensed_logs || (loading ? 'Loading test execution details…' : 'No test output is available for this run.')}
          title="Docker Sandbox Execution Log"
        />
      </div>
    </div>
  );
}
