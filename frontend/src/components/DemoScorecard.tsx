"use client";

import { Activity, Cpu, ShieldCheck, Zap } from "lucide-react";

export interface QuotaTelemetry {
  active_model: string;
  total_requests: number;
  total_tokens: number;
  fallback_count: number;
  rate_limit_hits: number;
  remaining_requests: number | null;
  remaining_tokens: number | null;
}

interface DemoScorecardProps {
  mttrLabel: string;
  correctionsCount: number;
  secretsRedacted: number;
  quota: QuotaTelemetry | null;
}

export function DemoScorecard({
  mttrLabel,
  correctionsCount,
  secretsRedacted,
  quota,
}: DemoScorecardProps) {
  return (
    <div className="flex flex-wrap items-center gap-3 text-xs">
      <div className="flex items-center gap-1.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-emerald-300">
        <Zap className="h-3.5 w-3.5" />
        <span>MTTR: {mttrLabel}</span>
      </div>
      <div className="flex items-center gap-1.5 rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-amber-300">
        <Activity className="h-3.5 w-3.5" />
        <span>Corrections: {correctionsCount}</span>
      </div>
      <div className="flex items-center gap-1.5 rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-cyan-300">
        <ShieldCheck className="h-3.5 w-3.5" />
        <span>Secrets Redacted: {secretsRedacted}</span>
      </div>
      <div className="flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-slate-300">
        <Cpu className="h-3.5 w-3.5 text-purple-400" />
        <span>
          {quota ? `${quota.active_model} · ${quota.total_tokens} tok` : "Free-Tier Monitor"}
          {quota?.remaining_requests !== null && quota?.remaining_requests !== undefined
            ? ` · ${quota.remaining_requests} req left`
            : ""}
          {quota && quota.fallback_count > 0 ? ` · ${quota.fallback_count} fallbacks` : ""}
        </span>
      </div>
    </div>
  );
}
