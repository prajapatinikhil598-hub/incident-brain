"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, Terminal, Wrench } from "lucide-react";
import type { ContractCEvent } from "@/lib/sse-client";

export interface ActiveIncident {
  incident_id: string;
  external_key: string;
  service_name: string;
  title: string;
  status: string;
  sanitized_logs: string;
  recent_pr_diff: string | null;
}

interface IncidentConsoleProps {
  incident: ActiveIncident | null;
  events: ContractCEvent[];
  onApprove: () => void;
  onCorrect: (note: string) => void;
}

export function IncidentConsole({
  incident,
  events,
  onApprove,
  onCorrect,
}: IncidentConsoleProps) {
  const [correctionText, setCorrectionText] = useState(
    "PR #412 lowered Redis max_clients to 50. Roll back max_clients to 500 and flush stale keys."
  );

  const hitlEvent = [...events].reverse().find((e) => e.event_type === "hitl.requested");
  const isVerified = events.some((e) => e.event_type === "incident.verified");

  return (
    <div className="flex h-full flex-col gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
      <div className="flex items-center justify-between border-b border-slate-800 pb-2">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-cyan-400" />
          <h2 className="text-sm font-semibold text-slate-100">Incident Console</h2>
        </div>
        {incident && (
          <span className="rounded-full bg-slate-800 px-2.5 py-0.5 font-mono text-[11px] text-cyan-300">
            {incident.external_key} · {incident.service_name}
          </span>
        )}
      </div>

      {!incident ? (
        <div className="flex flex-1 items-center justify-center text-center text-xs text-slate-400">
          Click <strong className="mx-1 text-slate-200">Trigger INC-19</strong> in the top bar to start
          the live triage demo.
        </div>
      ) : (
        <>
          <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
            <div className="text-xs font-semibold text-rose-300">{incident.title}</div>
            <pre className="mt-2 whitespace-pre-wrap font-mono text-[11px] text-slate-300">
              {incident.sanitized_logs}
            </pre>
            {incident.recent_pr_diff && (
              <div className="mt-2 rounded bg-amber-950/40 px-2 py-1 font-mono text-[11px] text-amber-300">
                {incident.recent_pr_diff}
              </div>
            )}
          </div>

          <div className="flex-1 space-y-2 overflow-y-auto pr-1">
            {events.map((ev) => (
              <div
                key={ev.event_id}
                className="rounded-lg border border-slate-800 bg-slate-900/50 px-3 py-2 text-xs"
              >
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span className="font-mono font-semibold text-cyan-300">
                    {ev.actor} · {ev.event_type}
                  </span>
                  <span>{ev.latency_ms}ms</span>
                </div>
                <pre className="mt-1 whitespace-pre-wrap font-mono text-[11px] text-slate-300">
                  {JSON.stringify(ev.payload, null, 2)}
                </pre>
              </div>
            ))}
          </div>

          {hitlEvent && !isVerified && (
            <div className="rounded-lg border border-amber-500/40 bg-amber-950/20 p-3 text-xs">
              <div className="flex items-center gap-1.5 font-semibold text-amber-300">
                <AlertTriangle className="h-4 w-4" />
                <span>
                  HITL Gate ({String(hitlEvent.payload.blast_radius || "TIER-1")})
                </span>
              </div>
              <div className="mt-1 font-mono text-[11px] text-slate-200">
                Proposed: {String(hitlEvent.payload.proposed_command || "")}
              </div>
              <div className="mt-2 flex flex-col gap-2">
                <button
                  onClick={onApprove}
                  className="flex items-center justify-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 font-medium text-white hover:bg-emerald-500"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Approve & Execute
                </button>
                <div className="flex gap-2">
                  <input
                    value={correctionText}
                    onChange={(e) => setCorrectionText(e.target.value)}
                    className="flex-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
                  />
                  <button
                    onClick={() => onCorrect(correctionText)}
                    className="flex items-center gap-1 rounded-md bg-amber-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-amber-500"
                  >
                    <Wrench className="h-3 w-3" />
                    Correct
                  </button>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
