import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { Header } from '@/components/layout/Header';
import { WorkflowVisualizer } from '@/components/agents/WorkflowVisualizer';
import { AgentCard } from '@/components/agents/AgentCard';
import { StatusBadge } from '@/components/common/StatusBadge';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import {
  Compass,
  Code2,
  FlaskConical,
  ShieldAlert,
  GitPullRequest,
  CheckCircle2,
  XCircle,
  ExternalLink,
  Code,
  Terminal,
  Cpu,
  RotateCcw
} from 'lucide-react';
import { api } from '@/services/api';
import { useSSE } from '@/hooks/useSSE';
import { AnalysisRun, AgentExecution, Settings, TokenUsageSummary } from '@/types';

export function WorkspacePage() {
  const { runId } = useParams<{ runId: string }>();
  const [run, setRun] = useState<AnalysisRun | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [tokenUsage, setTokenUsage] = useState<TokenUsageSummary | null>(null);
  const [modelName, setModelName] = useState<string>('');
  const [retrying, setRetrying] = useState<boolean>(false);
  const [retryError, setRetryError] = useState<string | null>(null);

  // Poll or SSE event stream
  const { latestEvent, isConnected } = useSSE(runId, () => {
    // Refresh run data when new SSE event arrives
    refreshRun();
  });

  async function refreshRun() {
    if (!runId) return;
    try {
      const [data, usage] = await Promise.all([api.getRunStatus(runId), api.getRunTokens(runId)]);
      setRun(data);
      setTokenUsage(usage);
    } catch (err) {
      console.error(err);
    }
  }

  useEffect(() => {
    refreshRun().finally(() => setLoading(false));
    api.getSettings().then((settings: Settings) => setModelName(settings.llm_model)).catch(() => undefined);
    const interval = setInterval(refreshRun, 3000);
    return () => clearInterval(interval);
  }, [runId]);

  async function retryAnalysis() {
    if (!run) return;
    setRetrying(true);
    setRetryError(null);
    try {
      if (canRetryPrCreation) {
        await api.retryPullRequestCreation(run.id);
        await refreshRun();
        setRetrying(false);
        return;
      }
      const retry = await api.startAnalysis(run.issue_url, run.repository_id);
      window.location.assign(`/analysis/${retry.id}`);
    } catch (error) {
      setRetryError(error instanceof Error ? error.message : 'Could not restart this analysis.');
      setRetrying(false);
    }
  }

  const plannerExec = run?.agent_executions.find((e) => e.agent_type === 'planner');
  const coderExec = run?.agent_executions.filter((e) => e.agent_type === 'coder').slice(-1)[0];
  const testerExec = run?.agent_executions.filter((e) => e.agent_type === 'tester').slice(-1)[0];
  const publishingError = run?.error_message?.includes('Failed to create GitHub pull request');
  const workflowPermissionError = Boolean(
    publishingError && /without\s+`?workflow`?\s+scope/i.test(run?.error_message || '')
  );
  const pushTarget = run?.error_message?.match(
    /Git rejected the push to ([\w-]+\/[\w.-]+):/i
  )?.[1];
  const reviewerExec = run?.agent_executions.filter((e) => e.agent_type === 'reviewer'
    // Older runs recorded publishing exceptions as reviewer executions.
    && !e.output_data?.error?.startsWith('Failed to create GitHub pull request')).slice(-1)[0];
  const canRetryPrCreation = Boolean(
    run?.status === 'failed'
      && run.error_message?.includes('Failed to create GitHub pull request')
      && reviewerExec?.output_data?.verdict === 'APPROVE'
      && testerExec?.output_data?.overall_verdict === 'passed'
  );

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background">
      <Header
        title={`Agent Workspace — ${run?.issue_title || 'Analysis'}`}
        subtitle={`Run ID: ${runId} • Target Issue: #${run?.issue_number || 1}`}
        modelName={modelName}
      />

      <div className="p-8 space-y-6 overflow-y-auto">
        {/* Top Status & Action Bar */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 p-5 rounded-xl border border-zinc-800 bg-[#12121a]">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="text-xs font-mono text-zinc-500">STATUS:</span>
              <StatusBadge status={run?.status || 'pending'} />
              {isConnected && (
                <span className="flex items-center gap-1.5 text-[11px] text-emerald-400 font-mono ml-3">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  Live SSE Connected
                </span>
              )}
            </div>
            <h2 className="text-base font-bold text-white mt-1.5">{run?.issue_title}</h2>
          </div>

          <div className="flex items-center gap-3">
            <Link to={`/analysis/${runId}/review`}>
              <Button variant="secondary" size="sm" className="gap-2">
                <Code className="w-4 h-4 text-emerald-400" />
                <span>Inspect Patch Diff</span>
              </Button>
            </Link>
            <Link to={`/analysis/${runId}/tests`}>
              <Button variant="secondary" size="sm" className="gap-2">
                <Terminal className="w-4 h-4 text-blue-400" />
                <span>Test Results</span>
              </Button>
            </Link>
            {run?.pr_url && (
              <Link to={`/analysis/${runId}/pr`}>
                <Button size="sm" className="gap-2 bg-purple-600 hover:bg-purple-500 shadow-purple-500/20">
                  <GitPullRequest className="w-4 h-4" />
                  <span>Review PR</span>
                </Button>
              </Link>
            )}
          </div>
        </div>

        {run?.status === 'publishing' && (
          <p role="status" className="text-sm text-zinc-300">
            Tests passed and the Reviewer approved the patch. PatchPilot is pushing the branch and verifying it on GitHub.
          </p>
        )}

        {run?.status === 'no_change' && (
          <Card>
            <CardContent className="space-y-2 p-5">
              <h3 className="text-sm font-semibold">No patch proposed</h3>
              <p className="text-xs text-zinc-300">
                PatchPilot stopped before testing or creating a pull request. The Coder’s assessment is shown below.
              </p>
              <pre className="whitespace-pre-wrap break-words text-xs text-zinc-300">{run.error_message}</pre>
              <Link to="/analysis/new" className="inline-block text-xs text-sky-300 underline">Analyze another issue</Link>
            </CardContent>
          </Card>
        )}

        {run?.status === 'failed' && (
          <Card className="border-rose-800/60 bg-rose-950/20">
            <CardContent className="p-5 space-y-3">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <h3 className="text-sm font-semibold text-rose-300">{canRetryPrCreation ? 'Pull request publishing failed' : 'Analysis stopped'}</h3>
                  <p className="mt-1 text-xs text-zinc-300">
                    {canRetryPrCreation ? 'Tests passed and the Reviewer approved this patch. Retry publishing to reuse those results.' : run.agent_executions.length === 0
                      ? 'The workflow failed before any agent started. No patch or test results were produced.'
                      : 'The workflow stopped before it could complete.'}
                  </p>
                  {run.error_message && (
                    <pre className="mt-3 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-md border border-rose-900/50 bg-black/30 p-3 font-mono text-xs text-rose-200">
                      {run.error_message}
                    </pre>
                  )}
                  {run.error_message?.includes('HTTP 503') && (
                    <p className="mt-3 text-xs text-zinc-300">
                      Gemini could not serve this request. Try again later or select a different Gemini model in{' '}
                      <Link to="/settings" className="text-sky-300 underline">Settings</Link>.
                    </p>
                  )}
                  {canRetryPrCreation && workflowPermissionError && (
                    <div className="mt-3 rounded-md border border-rose-900/40 bg-black/20 p-3 text-xs text-zinc-300">
                      <p className="font-medium text-zinc-100">Check workflow permissions before retrying</p>
                      <ol className="mt-2 list-decimal space-y-1 pl-4">
                        <li>
                          If this patch leaves CI unchanged, open {pushTarget
                            ? <a href={`https://github.com/${pushTarget}`} target="_blank" rel="noreferrer" className="text-sky-300 underline">{pushTarget}</a>
                            : 'your fork'} and select <strong>Sync fork</strong>, then <strong>Update branch</strong>.
                        </li>
                        <li>Return here and click <strong>Retry PR creation</strong> to reuse the approved patch.</li>
                      </ol>
                      <a className="mt-2 inline-flex items-center gap-1 text-sky-300 hover:text-sky-200" href="https://docs.github.com/en/pull-requests/how-tos/work-with-forks/syncing-a-fork" target="_blank" rel="noreferrer">
                        GitHub fork sync instructions <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  )}
                  {canRetryPrCreation && !workflowPermissionError && run.error_message?.toLowerCase().includes('fork') && (
                    <div className="mt-3 rounded-md border border-rose-900/40 bg-black/20 p-3 text-xs text-zinc-300">
                      <p className="font-medium text-zinc-100">Reconnect GitHub publishing</p>
                      <ol className="mt-2 list-decimal space-y-1 pl-4">
                        <li>
                          Create a <a className="text-sky-300 underline underline-offset-2" href="https://github.com/settings/tokens/new" target="_blank" rel="noreferrer">classic personal access token</a> with <code className="text-rose-200">public_repo</code> for this public repository. GitHub currently limits fine-grained tokens for contributions to public repositories where you are not a member.
                        </li>
                        <li>Replace <code className="text-rose-200">GITHUB_TOKEN</code> in <code className="text-rose-200">backend/.env</code> and restart the backend.</li>
                        <li>Click <strong>Retry PR creation</strong>. PatchPilot reuses the passing patch and tests; it does not rerun the agents.</li>
                      </ol>
                      <a className="mt-2 inline-flex items-center gap-1 text-sky-300 hover:text-sky-200" href="https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens" target="_blank" rel="noreferrer">
                        GitHub token documentation <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  )}
                </div>
                <Button onClick={retryAnalysis} disabled={retrying} variant="secondary" className="shrink-0 gap-2">
                  <RotateCcw className="h-4 w-4" />
                  {retrying
                    ? (canRetryPrCreation ? 'Creating pull request…' : 'Starting retry…')
                    : (canRetryPrCreation ? 'Retry PR creation' : `Retry with ${modelName || 'configured model'}`)}
                </Button>
              </div>
              {retryError && !run?.error_message?.includes(retryError) && (
                <p role="alert" className="text-xs text-rose-300">{retryError}</p>
              )}
            </CardContent>
          </Card>
        )}

        <Card>
          <CardContent className="p-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-xs uppercase tracking-wider text-zinc-500">Provider-reported token usage</p>
              <p className="mt-1 text-sm text-zinc-200">
                {tokenUsage?.usage_available
                  ? `${tokenUsage.total_tokens.toLocaleString()} tokens · ${tokenUsage.total_calls} LLM calls`
                  : 'Token measurements unavailable'}
              </p>
            </div>
            <div className="text-xs text-zinc-400">
              Budget: {tokenUsage?.token_budget.toLocaleString() ?? '—'}
              {tokenUsage?.usage_available && tokenUsage.by_agent && (
                <span className="ml-3">
                  {Object.entries(tokenUsage.by_agent).map(([agent, usage]) => `${agent} ${usage.total.toLocaleString()}`).join(' · ')}
                </span>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Workflow State Graph Visualizer */}
        <WorkflowVisualizer
          currentStage={run?.status || 'pending'}
          attempt={run?.current_attempt || 1}
          maxAttempts={run?.max_attempts || 3}
        />

        {/* The 4 Agent Execution Cards */}
        <div className="space-y-4">
          <AgentCard
            name="1. Planner Agent"
            roleDescription="Understand bug report & pinpoint probable root-cause"
            icon={Compass}
            execution={plannerExec}
            isActive={run?.status === 'planning'}
          />

          <AgentCard
            name="2. Coder Agent"
            roleDescription="Generate minimal unified diff patch (forbids modifying tests)"
            icon={Code2}
            execution={coderExec}
            isActive={run?.status === 'coding'}
          />

          <AgentCard
            name="3. Tester Agent"
            roleDescription="Run reproduction test and existing pytest suite in Docker container"
            icon={FlaskConical}
            execution={testerExec}
            isActive={run?.status === 'testing'}
          />

          <AgentCard
            name="4. Reviewer Agent"
            roleDescription="Independent code quality, style, scope, and security audit"
            icon={ShieldAlert}
            execution={reviewerExec}
            isActive={run?.status === 'reviewing'}
          />
        </div>

        {/* Outcome & PR Summary Card if completed */}
        {run?.status === 'completed' && run.pr_url && (
          <Card className="border-purple-500/40 bg-purple-950/10">
            <CardContent className="p-6 flex items-center justify-between">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 rounded-xl bg-purple-950/80 border border-purple-800/60 flex items-center justify-center text-purple-400">
                  <GitPullRequest className="w-6 h-6" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-white">Pull Request Ready for Human Developer Review</h3>
                  <p className="text-xs text-zinc-400 mt-0.5">
                    Branch created and PR opened on GitHub. PatchPilot requires human maintainer approval before merging.
                  </p>
                </div>
              </div>
              <Link to={`/analysis/${runId}/pr`}>
                <Button size="md" className="gap-2 bg-purple-600 hover:bg-purple-500">
                  <span>Open PR Decision Gate</span>
                  <ExternalLink className="w-4 h-4" />
                </Button>
              </Link>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
