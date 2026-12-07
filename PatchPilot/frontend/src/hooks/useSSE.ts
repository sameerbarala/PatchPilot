import { useEffect, useState } from 'react';
import { AgentEvent } from '../types';

export function useSSE(runId: string | undefined, onEvent?: (event: AgentEvent) => void) {
  const [latestEvent, setLatestEvent] = useState<AgentEvent | null>(null);
  const [isConnected, setIsConnected] = useState<boolean>(false);

  useEffect(() => {
    if (!runId) return;

    const eventSource = new EventSource(`/api/analysis/${runId}/events`);

    eventSource.onopen = () => {
      setIsConnected(true);
    };

    eventSource.onmessage = (e) => {
      try {
        const parsed: AgentEvent = JSON.parse(e.data);
        setLatestEvent(parsed);
        if (onEvent) {
          onEvent(parsed);
        }
      } catch (err) {
        console.error('Failed to parse SSE event:', err);
      }
    };

    eventSource.onerror = () => {
      setIsConnected(false);
      eventSource.close();
    };

    return () => {
      eventSource.close();
      setIsConnected(false);
    };
  }, [runId]);

  return { latestEvent, isConnected };
}
