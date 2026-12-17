export interface ContractCEvent {
  event_id: string;
  incident_id: string;
  step_index: number;
  actor: string;
  event_type:
    | "security.redacted"
    | "agent.handoff"
    | "hitl.requested"
    | "incident.verified"
    | "memory.consolidated";
  payload: Record<string, unknown>;
  latency_ms: number;
  timestamp: string;
}

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function subscribeIncidentStream(
  incidentId: string,
  onEvent: (ev: ContractCEvent) => void,
  onError?: (err: Event) => void
): () => void {
  const es = new EventSource(`${API_BASE}/api/v1/incidents/${incidentId}/stream`);
  const types: ContractCEvent["event_type"][] = [
    "security.redacted",
    "agent.handoff",
    "hitl.requested",
    "incident.verified",
    "memory.consolidated",
  ];

  for (const t of types) {
    es.addEventListener(t, (msg: MessageEvent) => {
      try {
        onEvent(JSON.parse(msg.data) as ContractCEvent);
      } catch {
        // Ignore malformed SSE chunk
      }
    });
  }

  es.onerror = (err: Event) => {
    if (onError) {
      onError(err);
    }
    if (es.readyState === EventSource.CLOSED) {
      es.close();
    }
  };

  return () => es.close();
}
