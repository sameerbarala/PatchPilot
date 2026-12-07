export type AgentType = 'planner' | 'coder' | 'tester' | 'reviewer' | 'system';
export type AgentStatus = 'waiting' | 'running' | 'completed' | 'failed' | 'needs_revision';
export type RunStatus = 'pending' | 'running' | 'planning' | 'coding' | 'testing' | 'reviewing' | 'publishing' | 'completed' | 'failed' | 'no_change';

export interface Repository {
  id: string;
  github_url: string;
  full_name: string;
  name: string;
  description?: string;
  default_branch: string;
  language: string;
  is_connected: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentExecution {
  id: string;
  run_id: string;
  agent_type: AgentType;
  attempt_number: number;
  status: AgentStatus;
  input_summary?: string;
  output_summary?: string;
  output_data?: any;
  execution_time_ms: number;
  error_message?: string;
  started_at?: string;
  completed_at?: string;
  created_at: string;
}

export interface Patch {
  id: string;
  run_id?: string;
  attempt_number: number;
  diff_content: string;
  modified_files?: string[];
  explanation?: string;
  is_valid: boolean;
  validation_errors?: string;
  created_at: string;
}

export interface TestReport {
  id: string;
  run_id?: string;
  attempt_number: number;
  docker_status: string;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  skipped_tests: number;
  execution_time_ms: number;
  reproduction_test_status?: string;
  reproduction_test_code?: string;
  condensed_logs?: string;
  overall_verdict: string;
  created_at: string;
}

export interface PullRequest {
  id: string;
  run_id: string;
  github_pr_url?: string;
  github_pr_number?: number;
  branch_name: string;
  title: string;
  body?: string;
  status: 'open' | 'approved' | 'rejected' | 'closed';
  human_verdict?: 'approved' | 'rejected';
  human_comment?: string;
  created_at: string;
  updated_at: string;
}

export interface TokenUsageSummary {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  total_calls: number;
  token_budget: number;
  usage_available: boolean;
  by_agent: Record<string, { prompt: number; completion: number; total: number; calls: number }>;
}

export interface AnalysisRun {
  id: string;
  repository_id?: string;
  issue_url: string;
  issue_number?: number;
  issue_title?: string;
  issue_body?: string;
  status: RunStatus;
  current_attempt: number;
  max_attempts: number;
  final_verdict?: string;
  error_message?: string;
  pr_url?: string;
  pr_number?: number;
  created_at: string;
  updated_at: string;
  completed_at?: string;
  agent_executions: AgentExecution[];
  patches: Patch[];
  test_reports: TestReport[];
  pull_request?: PullRequest;
}

export interface AnalysisRunSummary {
  id: string;
  repository_name?: string;
  issue_url: string;
  issue_title?: string;
  status: RunStatus;
  current_attempt: number;
  final_verdict?: string;
  pr_url?: string;
  total_tokens: number;
  created_at: string;
  completed_at?: string;
}

export interface DashboardStats {
  total_repos: number;
  total_issues: number;
  successful_fixes: number;
  failed_attempts: number;
  prs_created: number;
  total_tokens: number;
  avg_attempts: number;
}

export interface IssueValidationResponse {
  valid: boolean;
  issue_number?: number;
  url?: string;
  title?: string;
  body?: string;
  repo_full_name?: string;
  error?: string;
}

export interface GitHubIssueOption {
  issue_number: number;
  title: string;
  body: string;
  url: string;
  repo_full_name: string;
}

export interface AgentEvent {
  run_id: string;
  agent_type: AgentType;
  status: AgentStatus;
  message: string;
  data?: any;
  timestamp: string;
}

export interface Settings {
  llm_provider: string;
  llm_model: string;
  token_budget: number;
  max_attempts: number;
  docker_timeout: number;
  github_connected: boolean;
  docker_configured: boolean;
  gemini_key_configured: boolean;
}
