import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Header } from '@/components/layout/Header';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Bug, CheckCircle2, ArrowRight, AlertCircle, FileSearch, Sparkles } from 'lucide-react';
import { api } from '@/services/api';
import { GitHubIssueOption, IssueValidationResponse } from '@/types';

export function NewAnalysisPage() {
  const navigate = useNavigate();
  const [issueUrl, setIssueUrl] = useState<string>('');
  const [validating, setValidating] = useState<boolean>(false);
  const [validationResult, setValidationResult] = useState<IssueValidationResponse | null>(null);
  const [repositoryIssues, setRepositoryIssues] = useState<GitHubIssueOption[]>([]);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleValidate(e: React.FormEvent) {
    e.preventDefault();
    if (!issueUrl.trim()) return;

    setValidating(true);
    setErrorMsg(null);
    setValidationResult(null);
    setRepositoryIssues([]);

    try {
      if (isGitHubRepositoryUrl(issueUrl.trim())) {
        const issues = await api.getRepositoryIssues(issueUrl.trim());
        setRepositoryIssues(issues);
        if (issues.length === 0) {
          setErrorMsg('No open issues were found in this repository. Paste a direct issue URL instead.');
        }
        return;
      }

      const res = await api.validateIssue(issueUrl.trim());
      setValidationResult(res);
      if (!res.valid) {
        setErrorMsg(res.error || 'Invalid GitHub issue URL');
      }
    } catch (err: any) {
      setErrorMsg(err.message || 'Error communicating with server.');
    } finally {
      setValidating(false);
    }
  }

  async function handleStartAnalysis() {
    if (!validationResult?.valid || !validationResult.issue_number || !validationResult.repo_full_name) return;
    setSubmitting(true);
    try {
      const selectedIssueUrl = validationResult.url
        || `https://github.com/${validationResult.repo_full_name}/issues/${validationResult.issue_number}`;
      const run = await api.startAnalysis(selectedIssueUrl);
      navigate(`/analysis/${run.id}`);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to start analysis run.');
      setSubmitting(false);
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background">
      <Header
        title="New Bug Analysis"
        subtitle="Submit a GitHub issue to trigger multi-agent investigation, patch generation, and Docker testing"
      />

      <div className="p-8 max-w-4xl mx-auto w-full space-y-6 overflow-y-auto">
        {/* Form Card */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <Bug className="w-5 h-5 text-blue-400" />
              <span>GitHub Issue Submission</span>
            </CardTitle>
            <p className="text-xs text-zinc-400">
              Provide the full URL of the bug issue. The system will inspect the repository, synthesize a reproduction test, write a minimal patch, and run Dockerized tests.
            </p>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleValidate} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  GitHub issue or repository URL
                </label>
                <div className="flex gap-3">
                  <Input
                    type="url"
                    placeholder="https://github.com/owner/repo/issues/123 or https://github.com/owner/repo.git"
                    value={issueUrl}
                    onChange={(e) => {
                      setIssueUrl(e.target.value);
                      setValidationResult(null);
                      setRepositoryIssues([]);
                      setErrorMsg(null);
                    }}
                    required
                  />
                  <Button type="submit" variant="secondary" disabled={validating} className="gap-2 shrink-0">
                    <FileSearch className="w-4 h-4" />
                    <span>{validating ? 'Checking GitHub...' : isGitHubRepositoryUrl(issueUrl.trim()) ? 'Find Open Issues' : 'Validate Issue'}</span>
                  </Button>
                </div>
              </div>
              <p className="mt-2 text-xs text-zinc-500">
                Paste a direct issue link, or paste a repository link to choose one of its open issues. A clone URL ending in <code className="text-zinc-300">.git</code> is supported.
              </p>
            </form>

            {repositoryIssues.length > 0 && (
              <div className="mt-5 space-y-2">
                <label htmlFor="issue-select" className="block text-xs font-medium text-zinc-300">
                  Choose an open issue from {repositoryIssues[0].repo_full_name}
                </label>
                <select
                  id="issue-select"
                  className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-3 py-2.5 text-sm text-zinc-100 focus:border-blue-500 focus:outline-none"
                  defaultValue=""
                  onChange={(event) => {
                    const selected = repositoryIssues.find((issue) => String(issue.issue_number) === event.target.value);
                    setValidationResult(selected ? { ...selected, valid: true } : null);
                    setErrorMsg(null);
                  }}
                >
                  <option value="" disabled>Select an issue…</option>
                  {repositoryIssues.map((issue) => (
                    <option key={issue.issue_number} value={issue.issue_number}>
                      #{issue.issue_number} · {issue.title}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {errorMsg && (
              <div className="mt-4 p-3 rounded-lg bg-rose-950/40 text-rose-400 border border-rose-800/40 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{errorMsg}</span>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Validation Preview Card */}
        {validationResult && validationResult.valid && (
          <Card className="border-blue-500/30 shadow-blue-500/5 animate-in fade-in duration-300">
            <CardHeader className="bg-blue-950/20 border-b border-blue-900/30">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-mono text-blue-400">
                  <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  <span>Validated: Issue #{validationResult.issue_number} on {validationResult.repo_full_name}</span>
                </div>
                <Badge variant="success">Ready for Analysis</Badge>
              </div>
              <CardTitle className="text-lg font-bold text-white mt-3">
                {validationResult.title}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              <div>
                <span className="text-xs font-semibold text-zinc-400 uppercase tracking-wider block mb-2">
                  Issue Description &amp; Stack Trace:
                </span>
                <div className="p-4 rounded-lg bg-zinc-950 border border-zinc-800/80 font-mono text-xs text-zinc-300 whitespace-pre-wrap leading-relaxed max-h-56 overflow-y-auto">
                  {validationResult.body}
                </div>
              </div>

              {/* Workflow Execution Guarantee Notice */}
              <div className="p-4 rounded-lg bg-zinc-900/60 border border-zinc-800 text-xs space-y-1 text-zinc-400">
                <div className="font-semibold text-zinc-200 flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-blue-400" />
                  Multi-Agent Execution Pipeline:
                </div>
                <p>1. <strong>Planner:</strong> Analyzes AST signatures and locates the defect.</p>
                <p>2. <strong>Coder:</strong> Produces a unified diff without touching existing tests.</p>
                <p>3. <strong>Tester:</strong> Executes reproduction &amp; pytest suite in Docker container.</p>
                <p>4. <strong>Reviewer:</strong> Audits patch quality and safety before creating Pull Request.</p>
              </div>

              <div className="flex justify-end pt-2">
                <Button
                  size="lg"
                  onClick={handleStartAnalysis}
                  disabled={submitting}
                  className="gap-2 shadow-xl shadow-blue-600/30"
                >
                  <Sparkles className="w-4 h-4" />
                  <span>{submitting ? 'Launching Multi-Agent Pipeline...' : 'Start Bug Analysis'}</span>
                  <ArrowRight className="w-4 h-4" />
                </Button>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}

function isGitHubRepositoryUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === 'https:'
      && url.hostname.toLowerCase() === 'github.com'
      && /^\/[^/]+\/[^/]+(?:\.git)?\/?$/.test(url.pathname);
  } catch {
    return false;
  }
}
