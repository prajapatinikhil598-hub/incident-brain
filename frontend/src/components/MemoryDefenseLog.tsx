"use client";

import { ShieldAlert } from "lucide-react";

export interface DefenseLogItem {
  incident_key: string;
  pattern_matched: string;
  redacted_placeholder: string;
  action_taken: string;
  timestamp: string;
}

export function MemoryDefenseLog({ logs }: { logs: DefenseLogItem[] }) {
  return (
    <div className="space-y-2">
      {logs.length === 0 ? (
        <p className="text-xs text-slate-400">No secret or injection triggers recorded yet.</p>
      ) : (
        logs.map((log, i) => (
          <div
            key={`${log.incident_key}-${log.pattern_matched}-${i}`}
            className="flex items-center justify-between rounded-lg border border-rose-500/30 bg-rose-950/20 px-3 py-2 text-xs"
          >
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-rose-400" />
              <div>
                <div className="font-medium text-rose-200">
                  {log.incident_key} · {log.pattern_matched}
                </div>
                <div className="font-mono text-[11px] text-slate-300">
                  Replaced with <span className="text-emerald-300">{log.redacted_placeholder}</span>
                </div>
              </div>
            </div>
            <span className="rounded bg-rose-500/20 px-2 py-0.5 uppercase tracking-wide text-[10px] text-rose-300">
              {log.action_taken}
            </span>
          </div>
        ))
      )}
    </div>
  );
}
