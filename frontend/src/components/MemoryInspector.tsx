"use client";

import { useState } from "react";
import { Brain, Layers, Search, Shield } from "lucide-react";
import { MemoryDefenseLog, type DefenseLogItem } from "./MemoryDefenseLog";
import { TemprTracePanel, type TemprTrace } from "./TemprTracePanel";

export interface MemoryCardItem {
  id: string;
  bank_id: string;
  type: "world" | "experience" | "observation" | "mental_model";
  text: string;
  trust_score: number;
  provenance_source: string;
  proof_count: number;
  freshness_trend: string;
  supporting_quotes: string[];
}

interface MemoryInspectorProps {
  memories: MemoryCardItem[];
  observations: MemoryCardItem[];
  mentalModels: MemoryCardItem[];
  defenseLogs: DefenseLogItem[];
  temprTrace: TemprTrace | null;
}

const TYPE_STYLE: Record<string, string> = {
  world: "border-blue-500/30 bg-blue-950/20 text-blue-200",
  experience: "border-amber-500/30 bg-amber-950/20 text-amber-200",
  observation: "border-purple-500/30 bg-purple-950/20 text-purple-200",
  mental_model: "border-emerald-500/30 bg-emerald-950/20 text-emerald-200",
};

export function MemoryInspector({
  memories,
  observations,
  mentalModels,
  defenseLogs,
  temprTrace,
}: MemoryInspectorProps) {
  const [tab, setTab] = useState<"stream" | "tempr" | "defense">("stream");

  const allCards = [...mentalModels, ...observations, ...memories];

  return (
    <div className="flex h-full flex-col gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
      <div className="flex items-center justify-between border-b border-slate-800 pb-2">
        <div className="flex items-center gap-2">
          <Brain className="h-4 w-4 text-purple-400" />
          <h2 className="text-sm font-semibold text-slate-100">Hindsight Memory Inspector</h2>
        </div>

        <div className="flex gap-1 text-xs">
          <button
            onClick={() => setTab("stream")}
            className={`flex items-center gap-1 rounded-md px-2.5 py-1 ${
              tab === "stream" ? "bg-purple-600 text-white" : "bg-slate-900 text-slate-400"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />4 Networks ({allCards.length})
          </button>
          <button
            onClick={() => setTab("tempr")}
            className={`flex items-center gap-1 rounded-md px-2.5 py-1 ${
              tab === "tempr" ? "bg-purple-600 text-white" : "bg-slate-900 text-slate-400"
            }`}
          >
            <Search className="h-3.5 w-3.5" />
            TEMPR Trace
          </button>
          <button
            onClick={() => setTab("defense")}
            className={`flex items-center gap-1 rounded-md px-2.5 py-1 ${
              tab === "defense" ? "bg-rose-600 text-white" : "bg-slate-900 text-slate-400"
            }`}
          >
            <Shield className="h-3.5 w-3.5" />
            Defense ({defenseLogs.length})
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto pr-1">
        {tab === "stream" && (
          <div className="space-y-2">
            {allCards.map((card) => (
              <div
                key={card.id}
                className={`rounded-lg border p-3 text-xs ${TYPE_STYLE[card.type] || "border-slate-800"}`}
              >
                <div className="mb-1 flex items-center justify-between text-[11px]">
                  <span className="font-mono font-semibold uppercase">{card.type}</span>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-900/80 px-1.5 py-0.5 font-mono">
                      proof: {card.proof_count} · {card.freshness_trend}
                    </span>
                    <span className="font-mono opacity-80">trust {card.trust_score}</span>
                  </div>
                </div>
                <p className="text-slate-100">{card.text}</p>
                {card.supporting_quotes && card.supporting_quotes.length > 0 && (
                  <div className="mt-1.5 space-y-0.5 border-t border-white/10 pt-1 text-[11px] opacity-80">
                    {card.supporting_quotes.map((q, idx) => (
                      <div key={idx}>• {q}</div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
        {tab === "tempr" && <TemprTracePanel trace={temprTrace} />}
        {tab === "defense" && <MemoryDefenseLog logs={defenseLogs} />}
      </div>
    </div>
  );
}
