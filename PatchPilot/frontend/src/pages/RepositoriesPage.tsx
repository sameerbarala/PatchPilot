import React, { useEffect, useState } from 'react';
import { Header } from '@/components/layout/Header';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { GitBranch, FolderGit2, Link as LinkIcon, Plus, CheckCircle2, AlertCircle } from 'lucide-react';
import { api } from '@/services/api';
import { Repository } from '@/types';

export function RepositoriesPage() {
  const [repos, setRepos] = useState<Repository[]>([]);
  const [newUrl, setNewUrl] = useState<string>('');
  const [connecting, setConnecting] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [fileTree, setFileTree] = useState<{ repository: string; truncated: boolean; files: { path: string; type: string }[] } | null>(null);
  const [treeLoading, setTreeLoading] = useState<string | null>(null);

  useEffect(() => {
    loadRepos();
  }, []);

  async function loadRepos() {
    try {
      const data = await api.getRepositories();
      setRepos(data);
    } catch (err) {
      setStatusMsg({ type: 'error', text: err instanceof Error ? err.message : 'Could not load repositories.' });
    }
  }

  async function inspectRepository(repoId: string) {
    setTreeLoading(repoId);
    setFileTree(null);
    try {
      setFileTree(await api.getRepositoryTree(repoId));
    } catch (err) {
      setStatusMsg({ type: 'error', text: err instanceof Error ? err.message : 'Could not inspect repository.' });
    } finally {
      setTreeLoading(null);
    }
  }

  async function handleConnect(e: React.FormEvent) {
    e.preventDefault();
    if (!newUrl.trim()) return;

    setConnecting(true);
    setStatusMsg(null);
    try {
      await api.connectRepository(newUrl.trim());
      setStatusMsg({ type: 'success', text: 'Repository connected successfully!' });
      setNewUrl('');
      loadRepos();
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || 'Failed to connect repository.' });
    } finally {
      setConnecting(false);
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background">
      <Header
        title="Repository Management"
        subtitle="Connected Python repositories available for multi-agent bug localization and fixing"
      />

      <div className="p-8 space-y-8 overflow-y-auto">
        {/* Connect New Repository Card */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <FolderGit2 className="w-5 h-5 text-blue-400" />
              <span>Connect Python Repository</span>
            </CardTitle>
            <p className="text-xs text-zinc-400">Add a GitHub repository URL with pytest test suite.</p>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleConnect} className="flex gap-3">
              <div className="relative flex-1">
                <LinkIcon className="absolute left-3 top-3 w-4 h-4 text-zinc-500" />
                <Input
                  type="url"
                  placeholder="https://github.com/owner/repository"
                  value={newUrl}
                  onChange={(e) => setNewUrl(e.target.value)}
                  className="pl-9"
                  required
                />
              </div>
              <Button type="submit" disabled={connecting} className="gap-2 shrink-0">
                <Plus className="w-4 h-4" />
                <span>{connecting ? 'Connecting...' : 'Connect Repo'}</span>
              </Button>
            </form>

            {statusMsg && (
              <div className={`mt-4 p-3 rounded-lg text-xs flex items-center gap-2 ${statusMsg.type === 'success' ? 'bg-emerald-950/40 text-emerald-400 border border-emerald-800/40' : 'bg-rose-950/40 text-rose-400 border border-rose-800/40'}`}>
                {statusMsg.type === 'success' ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
                <span>{statusMsg.text}</span>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Repositories List */}
        <div>
          <h3 className="text-sm font-semibold text-zinc-300 uppercase tracking-wider mb-4">
            Connected Repositories ({repos.length})
          </h3>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {repos.map((repo) => (
              <Card key={repo.id} className="hover:border-zinc-700/80 transition-all flex flex-col justify-between">
                <CardContent className="p-6">
                  <div className="flex items-start justify-between">
                    <div className="p-2 rounded-lg bg-zinc-800/60 border border-zinc-700/50 text-blue-400 mb-3">
                      <GitBranch className="w-5 h-5" />
                    </div>
                    <Badge variant="success">Connected</Badge>
                  </div>
                  <h4 className="text-base font-semibold text-white tracking-tight">{repo.name}</h4>
                  <p className="text-xs font-mono text-zinc-400 mt-0.5">{repo.full_name}</p>
                  <p className="text-xs text-zinc-400 mt-3 line-clamp-2 leading-relaxed">
                    {repo.description || 'No description provided by GitHub.'}
                  </p>
                  <Button variant="ghost" size="sm" className="mt-4" disabled={treeLoading === repo.id} onClick={() => inspectRepository(repo.id)}>
                    {treeLoading === repo.id ? 'Loading file tree…' : 'Inspect file tree'}
                  </Button>
                </CardContent>

                <div className="px-6 py-3 border-t border-zinc-800/60 bg-zinc-900/40 flex items-center justify-between text-xs text-zinc-400 font-mono">
                  <span>Branch: <strong className="text-zinc-200">{repo.default_branch}</strong></span>
                  <span className="flex items-center gap-1.5 text-blue-400">
                    <span className="w-2 h-2 rounded-full bg-blue-500" />
                    {repo.language}
                  </span>
                </div>
              </Card>
            ))}
          </div>
          {fileTree && (
            <Card className="mt-5">
              <CardHeader>
                <CardTitle className="text-sm">{fileTree.repository} · {fileTree.files.length} entries</CardTitle>
                {fileTree.truncated && <p className="text-xs text-amber-400">Showing the first 500 entries.</p>}
              </CardHeader>
              <CardContent className="max-h-80 overflow-auto font-mono text-xs text-zinc-300 space-y-1">
                {fileTree.files.map((file) => <div key={file.path} className="py-0.5">{file.type === 'tree' ? '▸ ' : '· '}{file.path}</div>)}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
