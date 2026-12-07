import React, { useEffect, useState } from 'react';
import { Header } from '@/components/layout/Header';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Settings as SettingsIcon, Cpu, ShieldCheck, Github, Box, Save, CheckCircle2 } from 'lucide-react';
import { api } from '@/services/api';
import { Settings } from '@/types';

export function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [savedNotice, setSavedNotice] = useState<boolean>(false);

  useEffect(() => {
    async function loadSettings() {
      try {
        const data = await api.getSettings();
        setSettings(data);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadSettings();
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!settings) return;

    setSaving(true);
    try {
      const updated = await api.updateSettings(settings);
      setSettings(updated);
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 3000);
    } catch (err: any) {
      alert('Error updating settings: ' + err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background">
      <Header
        title="Application Settings"
        subtitle="Manage LLM provider configuration, token budgets, and security sandbox limits"
      />

      <div className="p-8 max-w-4xl mx-auto w-full space-y-6 overflow-y-auto">
        <form onSubmit={handleSave} className="space-y-6">
          {/* LLM Configuration */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <Cpu className="w-5 h-5 text-blue-400" />
                <span>Language Model &amp; Token Budget</span>
              </CardTitle>
              <p className="text-xs text-zinc-400">
                Configure LLM inference model and per-issue token budget manager.
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    LLM Provider
                  </label>
                  <select
                    value={settings?.llm_provider || 'gemini'}
                    onChange={(e) => setSettings({ ...settings!, llm_provider: e.target.value })}
                    className="w-full h-10 rounded-lg border border-zinc-700 bg-zinc-900 px-3 text-xs text-zinc-200"
                  >
                    <option value="gemini">Google Gemini API</option>
                    <option value="openai">OpenAI (Modular Extension)</option>
                    <option value="anthropic">Anthropic Claude (Modular Extension)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Model Selection
                  </label>
                  <select
                    value={settings?.llm_model || 'gemini-3.5-flash-lite'}
                    onChange={(e) => setSettings({ ...settings!, llm_model: e.target.value })}
                    className="w-full h-10 rounded-lg border border-zinc-700 bg-zinc-900 px-3 text-xs text-zinc-200"
                  >
                    <option value="gemini-3.5-flash-lite">gemini-3.5-flash-lite (Flash-Lite)</option>
                    <option value="gemini-3.8-flash">gemini-3.8-flash (Flash)</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Token Budget (per Bug Run)
                  </label>
                  <Input
                    type="number"
                    value={settings?.token_budget || 100000}
                    onChange={(e) => setSettings({ ...settings!, token_budget: parseInt(e.target.value) || 100000 })}
                  />
                  <p className="text-[11px] text-zinc-500 mt-1">Stops execution if LLM calls exceed budget.</p>
                </div>
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Maximum Attempts (Retry Budget)
                  </label>
                  <Input
                    type="number"
                    min={1}
                    max={5}
                    value={settings?.max_attempts || 3}
                    onChange={(e) => setSettings({ ...settings!, max_attempts: parseInt(e.target.value) || 3 })}
                  />
                  <p className="text-[11px] text-zinc-500 mt-1">Fixed bound of 3 attempts as formulated in report.</p>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* System Environment Status */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-emerald-400" />
                <span>Integration Diagnostics</span>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center justify-between p-3 rounded-lg bg-zinc-900/60 border border-zinc-800 text-xs">
                <div className="flex items-center gap-3">
                  <Github className="w-5 h-5 text-zinc-400" />
                  <div>
                    <span className="font-semibold text-zinc-200 block">GitHub API Status</span>
                    <span className="text-zinc-500">Restricted token for branch and PR creation</span>
                  </div>
                </div>
                <Badge variant={settings?.github_connected ? 'success' : 'outline'}>
                  {settings?.github_connected ? 'Connected' : 'Demo / Mock Mode'}
                </Badge>
              </div>

              <div className="flex items-center justify-between p-3 rounded-lg bg-zinc-900/60 border border-zinc-800 text-xs">
                <div className="flex items-center gap-3">
                  <Box className="w-5 h-5 text-zinc-400" />
                  <div>
                    <span className="font-semibold text-zinc-200 block">Docker Sandbox Daemon</span>
                    <span className="text-zinc-500">Isolated container runtime (network=none, cpus=1.0)</span>
                  </div>
                </div>
                <Badge variant={settings?.docker_configured ? 'success' : 'outline'}>
                  {settings?.docker_configured ? 'Docker Active' : 'Unavailable · execution disabled'}
                </Badge>
              </div>
            </CardContent>
          </Card>

          <div className="flex items-center justify-between">
            {savedNotice ? (
              <span className="text-xs text-emerald-400 flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4" />
                Settings saved successfully!
              </span>
            ) : <span />}

            <Button type="submit" disabled={saving} className="gap-2">
              <Save className="w-4 h-4" />
              <span>{saving ? 'Saving...' : 'Save Settings'}</span>
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
