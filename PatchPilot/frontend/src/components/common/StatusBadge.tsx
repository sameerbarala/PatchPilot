import React from 'react';
import { Badge } from '@/components/ui/badge';
import { AgentStatus, RunStatus } from '@/types';

interface StatusBadgeProps {
  status: AgentStatus | RunStatus | string;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const norm = status.toLowerCase();
  if (norm === 'no_change') {
    return <Badge variant="outline">No patch proposed</Badge>;
  }

  if (norm === 'completed' || norm === 'approved' || norm === 'passed') {
    return <Badge variant="success">Completed</Badge>;
  }
  if (norm === 'running' || norm === 'planning' || norm === 'coding' || norm === 'testing' || norm === 'reviewing' || norm === 'publishing') {
    return (
      <Badge variant="default" className="bg-blue-950/60 text-blue-400 border-blue-800/50 flex items-center gap-1.5">
        <span className="w-1.5 h-1.5 rounded-full bg-blue-400 animate-pulse" />
        {status.charAt(0).toUpperCase() + status.slice(1)}
      </Badge>
    );
  }
  if (norm === 'needs_revision' || norm === 'warning') {
    return <Badge variant="warning">Needs Revision</Badge>;
  }
  if (norm === 'failed' || norm === 'rejected' || norm === 'error') {
    return <Badge variant="error">Failed</Badge>;
  }
  return <Badge variant="outline">{status}</Badge>;
}
