import {
  AnalysisRun,
  AnalysisRunSummary,
  DashboardStats,
  Repository,
  IssueValidationResponse,
  GitHubIssueOption,
  Patch,
  TestReport,
  TokenUsageSummary,
  PullRequest,
  Settings,
} from '../types';

const API_BASE = '/api';

async function parseResponse<T>(response: Response): Promise<T> {
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail || data.error || `Request failed (${response.status})`);
  }
  return data as T;
}

export const api = {
  // Health
  getHealth: async () => {
    const res = await fetch(`${API_BASE}/health`);
    return parseResponse(res);
  },

  // GitHub
  getGitHubStatus: async () => {
    const res = await fetch(`${API_BASE}/github/status`);
    return parseResponse(res);
  },

  getRepositories: async (): Promise<Repository[]> => {
    const res = await fetch(`${API_BASE}/github/repos`);
    return parseResponse(res);
  },

  connectRepository: async (github_url: string, description?: string): Promise<Repository> => {
    const res = await fetch(`${API_BASE}/github/repos/connect`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ github_url, description }),
    });
    return parseResponse(res);
  },

  getRepositoryTree: async (repoId: string): Promise<{ repository: string; default_branch: string; truncated: boolean; files: { path: string; type: string }[] }> => {
    const res = await fetch(`${API_BASE}/github/repos/${repoId}/tree`);
    return parseResponse(res);
  },

  validateIssue: async (url: string): Promise<IssueValidationResponse> => {
    const res = await fetch(`${API_BASE}/github/validate-issue`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    });
    return parseResponse(res);
  },

  getRepositoryIssues: async (repositoryUrl: string): Promise<GitHubIssueOption[]> => {
    const params = new URLSearchParams({ repository_url: repositoryUrl });
    const res = await fetch(`${API_BASE}/github/repos/issues?${params.toString()}`);
    return parseResponse(res);
  },

  // Analysis Runs
  startAnalysis: async (issue_url: string, repository_id?: string): Promise<AnalysisRun> => {
    const res = await fetch(`${API_BASE}/analysis/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ issue_url, repository_id }),
    });
    return parseResponse(res);
  },

  getRunStatus: async (runId: string): Promise<AnalysisRun> => {
    const res = await fetch(`${API_BASE}/analysis/${runId}/status`);
    if (!res.ok) throw new Error('Failed to fetch run status');
    return parseResponse(res);
  },

  getRunPatch: async (runId: string): Promise<Patch> => {
    const res = await fetch(`${API_BASE}/analysis/${runId}/patch`);
    if (!res.ok) throw new Error('No patch found');
    return parseResponse(res);
  },

  getRunTests: async (runId: string): Promise<TestReport> => {
    const res = await fetch(`${API_BASE}/analysis/${runId}/tests`);
    if (!res.ok) throw new Error('No test report found');
    return parseResponse(res);
  },

  getRunTokens: async (runId: string): Promise<TokenUsageSummary> => {
    const res = await fetch(`${API_BASE}/analysis/${runId}/tokens`);
    return parseResponse(res);
  },

  getRunDiff: async (runId: string): Promise<{ diff: string }> => {
    const res = await fetch(`${API_BASE}/analysis/${runId}/diff`);
    return parseResponse(res);
  },

  // Runs & Dashboard
  listRuns: async (status?: string): Promise<AnalysisRunSummary[]> => {
    const url = status ? `${API_BASE}/runs/?status=${status}` : `${API_BASE}/runs/`;
    const res = await fetch(url);
    return parseResponse(res);
  },

  getDashboardStats: async (): Promise<DashboardStats> => {
    const res = await fetch(`${API_BASE}/runs/stats`);
    return parseResponse(res);
  },

  // Pull Request
  getPullRequest: async (runId: string): Promise<PullRequest> => {
    const res = await fetch(`${API_BASE}/pr/${runId}`);
    if (!res.ok) throw new Error('No pull request found');
    return parseResponse(res);
  },

  retryPullRequestCreation: async (runId: string): Promise<{ status: string; pr_url?: string; pr_number?: number }> => {
    const res = await fetch(`${API_BASE}/pr/${runId}/retry-create`, { method: 'POST' });
    return parseResponse(res);
  },

  approvePullRequest: async (runId: string, comment?: string): Promise<PullRequest> => {
    const res = await fetch(`${API_BASE}/pr/${runId}/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ verdict: 'approve', comment }),
    });
    return parseResponse(res);
  },

  rejectPullRequest: async (runId: string, comment?: string): Promise<PullRequest> => {
    const res = await fetch(`${API_BASE}/pr/${runId}/reject`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ verdict: 'reject', comment }),
    });
    return parseResponse(res);
  },

  // Settings
  getSettings: async (): Promise<Settings> => {
    const res = await fetch(`${API_BASE}/settings/`);
    return parseResponse(res);
  },

  updateSettings: async (settingsData: Partial<Settings>): Promise<Settings> => {
    const res = await fetch(`${API_BASE}/settings/`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(settingsData),
    });
    return parseResponse(res);
  },

  getDockerStatus: async () => {
    const res = await fetch(`${API_BASE}/settings/docker-status`);
    return parseResponse(res);
  },
};
