"use client";

export interface TemprTrace {
  query: string;
  latency_ms: number;
  channels: {
    semantic?: Array<{ id: string; score: number; snippet: string }>;
    bm25?: Array<{ id: string; score: number; snippet: string }>;
    graph?: Array<{ id: string; hops: number; path: string }>;
    temporal?: Array<{ id: string; window: string; mentioned_at: string }>;
  };
  fused_top_k: Array<{
    id: string;
    rrf_rank: number;
    cross_encoder_score: number;
    type: string;
    text: string;
  }>;
}

export function TemprTracePanel({ trace }: { trace: TemprTrace | null }) {
  if (!trace) {
    return (
      <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-4 text-xs text-slate-400">
        Trigger <span className="font-mono text-slate-200">INC-19</span> or{" "}
        <span className="font-mono text-slate-200">INC-20</span> in Hindsight mode to inspect live
        4-channel TEMPR scores (Semantic, BM25, Graph, Temporal).
      </div>
    );
  }

  return (
    <div className="space-y-3 text-xs">
      <div className="flex items-center justify-between rounded-md bg-slate-900 px-3 py-2">
        <span className="truncate font-mono text-slate-300">Query: {trace.query}</span>
        <span className="shrink-0 font-semibold text-emerald-400">{trace.latency_ms}ms</span>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="rounded-lg border border-blue-500/30 bg-blue-950/20 p-2.5">
          <div className="mb-1 font-semibold text-blue-300">Semantic (HNSW)</div>
          {(trace.channels.semantic || []).slice(0, 2).map((h) => (
            <div key={h.id} className="truncate text-[11px] text-slate-300">
              [{h.score}] {h.snippet}
            </div>
          ))}
        </div>
        <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-2.5">
          <div className="mb-1 font-semibold text-amber-300">BM25 (GIN)</div>
          {(trace.channels.bm25 || []).slice(0, 2).map((h) => (
            <div key={h.id} className="truncate text-[11px] text-slate-300">
              [{h.score}] {h.snippet}
            </div>
          ))}
        </div>
        <div className="rounded-lg border border-purple-500/30 bg-purple-950/20 p-2.5">
          <div className="mb-1 font-semibold text-purple-300">Graph Hops</div>
          {(trace.channels.graph || []).slice(0, 2).map((h) => (
            <div key={h.id} className="truncate text-[11px] text-slate-300">
              ({h.hops} hops) {h.path}
            </div>
          ))}
        </div>
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-2.5">
          <div className="mb-1 font-semibold text-emerald-300">Temporal Window</div>
          {(trace.channels.temporal || []).slice(0, 2).map((h) => (
            <div key={h.id} className="truncate text-[11px] text-slate-300">
              {h.window} · {h.id}
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5">
        <div className="mb-1.5 font-semibold text-slate-200">RRF + hs-rerank-1 Fused Top-K</div>
        {trace.fused_top_k.slice(0, 3).map((item) => (
          <div key={item.id} className="flex items-start justify-between gap-2 border-t border-slate-800 py-1.5">
            <span className="text-[11px] text-slate-300">
              <strong className="text-emerald-300">#{item.rrf_rank}</strong> [{item.type}] {item.text}
            </span>
            <span className="shrink-0 font-mono text-[11px] text-cyan-300">
              {item.cross_encoder_score}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
