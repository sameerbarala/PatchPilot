import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { AppLayout } from '@/layouts/AppLayout';
import { LandingPage } from '@/pages/LandingPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { RepositoriesPage } from '@/pages/RepositoriesPage';
import { NewAnalysisPage } from '@/pages/NewAnalysisPage';
import { WorkspacePage } from '@/pages/WorkspacePage';
import { CodeReviewPage } from '@/pages/CodeReviewPage';
import { TestResultsPage } from '@/pages/TestResultsPage';
import { PullRequestPage } from '@/pages/PullRequestPage';
import { RunHistoryPage } from '@/pages/RunHistoryPage';
import { SettingsPage } from '@/pages/SettingsPage';

export default function App() {
  return (
    <Routes>
      {/* Public Landing Page without layout */}
      <Route path="/" element={<LandingPage />} />

      {/* Authenticated / App Pages with AppLayout (Sidebar + Content) */}
      <Route element={<AppLayout />}>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/repositories" element={<RepositoriesPage />} />
        <Route path="/analysis/new" element={<NewAnalysisPage />} />
        <Route path="/analysis/:runId" element={<WorkspacePage />} />
        <Route path="/analysis/:runId/review" element={<CodeReviewPage />} />
        <Route path="/analysis/:runId/tests" element={<TestResultsPage />} />
        <Route path="/analysis/:runId/pr" element={<PullRequestPage />} />
        <Route path="/history" element={<RunHistoryPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>

      {/* Fallback */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
