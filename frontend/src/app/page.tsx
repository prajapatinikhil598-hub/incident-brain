"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Play, RotateCcw } from "lucide-react";
import { DemoScorecard, type QuotaTelemetry } from "@/components/DemoScorecard";
import { IncidentConsole, type ActiveIncident } from "@/components/IncidentConsole";
import { MemoryInspector, type MemoryCardItem } from "@/components/MemoryInspector";
import type { DefenseLogItem } from "@/components/MemoryDefenseLog";
import type { TemprTrace } from "@/components/TemprTracePanel";
import { API_BASE, subscribeIncidentStream, type ContractCEvent } from "@/lib/sse-client";

const DEFAULT_BANK = "org:acme-fintech:platform:core";
const DEFAULT_ORG_HEADERS = { "X-Org-ID": "acme-fintech" };

export default function HomePage() {
  const [agentMode, setAgentMode] = useState<"stateless" | "hindsight">("hindsight");
  const [incident, setIncident] = useState<ActiveIncident | null>(null);
  const [events, setEvents] = useState<ContractCEvent[]>([]);
  const [memories, setMemories] = useState<MemoryCardItem[]>([]);
  const [observations, setObservations] = useState<MemoryCardItem[]>([]);
  const [mentalModels, setMentalModels] = useState<MemoryCardItem[]>([]);
  const [defenseLogs, setDefenseLogs] = useState<DefenseLogItem[]>([]);
  const [temprTrace, setTemprTrace] = useState<TemprTrace | null>(null);
  const [quota, setQuota] = useState<QuotaTelemetry | null>(null);
  const [inc19Consolidated, setInc19Consolidated] = useState(false);
  const [correctionsCount, setCorrectionsCount] = useState(0);
  const [mttrLabel, setMttrLabel] = useState("18m -> <2s");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const closeStreamRef = useRef<(() => void) | null>(null);

  const refreshInspector = useCallback(async () => {
    try {
      const [insResp, quotaResp] = await Promise.all([
        fetch(`${API_BASE}/api/v1/memory/${encodeURIComponent(DEFAULT_BANK)}/inspector`, {
          headers: DEFAULT_ORG_HEADERS,
        }),
        fetch(`${API_BASE}/api/v1/telemetry/quota`, { headers: DEFAULT_ORG_HEADERS }),
      ]);
      if (insResp.ok) {
        const data = await insResp.json();
        setMemories(data.memories || []);
        setObservations(data.observations || []);
        setMentalModels(data.mental_models || []);
        setDefenseLogs(data.defense_logs || []);
      }
      if (quotaResp.ok) {
        setQuota(await quotaResp.json());
      }
    } catch {
      // Backend may not be running yet during static preview
    }
  }, []);

  useEffect(() => {
    refreshInspector();
    return () => {
      closeStreamRef.current?.();
    };
  }, [refreshInspector]);

  const triggerIncident = async (externalKey: "INC-19" | "INC-20") => {
    closeStreamRef.current?.();
    setEvents([]);
    setErrorMsg(null);

    try {
      const createRes = await fetch(`${API_BASE}/api/v1/incidents`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...DEFAULT_ORG_HEADERS },
        body: JSON.stringify({ external_key: externalKey, agent_mode: agentMode }),
      });
      if (!createRes.ok) {
        throw new Error(`Failed to ingest ${externalKey} (${createRes.status})`);
      }
      const created = (await createRes.json()) as ActiveIncident;
      setIncident(created);

      closeStreamRef.current = subscribeIncidentStream(
        created.incident_id,
        (ev) => {
          setEvents((prev) => [...prev, ev]);
          if (ev.event_type === "hitl.requested" && ev.payload.tempr_trace) {
            setTemprTrace(ev.payload.tempr_trace as TemprTrace);
          }
          if (ev.event_type === "memory.consolidated") {
            if (ev.payload.external_key === "INC-19") {
              setInc19Consolidated(true);
            }
            refreshInspector();
          }
        },
        () => {
          // Swallow transient SSE disconnect events cleanly without triggering unhandled rejections
        }
      );

      await fetch(`${API_BASE}/api/v1/incidents/${created.incident_id}/triage`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...DEFAULT_ORG_HEADERS },
        body: JSON.stringify({ agent_mode: agentMode, bank_id: DEFAULT_BANK }),
      });
      refreshInspector();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to trigger incident");
    }
  };

  const handleFeedback = async (approved: boolean, correctionNote?: string) => {
    if (!incident) return;
    setErrorMsg(null);
    if (correctionNote) {
      setCorrectionsCount((c) => c + 1);
    }
    try {
      const res = await fetch(`${API_BASE}/api/v1/incidents/${incident.incident_id}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...DEFAULT_ORG_HEADERS },
        body: JSON.stringify({ approved, correction_note: correctionNote }),
      });
      if (!res.ok) {
        throw new Error(`Feedback request failed (${res.status})`);
      }
      if (incident.external_key === "INC-20") {
        setMttrLabel("<2s (0 corrections)");
      }
      refreshInspector();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to submit feedback");
    }
  };

  const handleReset = async () => {
    closeStreamRef.current?.();
    setErrorMsg(null);
    try {
      await fetch(`${API_BASE}/api/v1/demo/reset`, {
        method: "POST",
        headers: DEFAULT_ORG_HEADERS,
      });
      setIncident(null);
      setEvents([]);
      setTemprTrace(null);
      setInc19Consolidated(false);
      setCorrectionsCount(0);
      setMttrLabel("18m -> <2s");
      refreshInspector();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to reset demo");
    }
  };

  return (
    <main className="flex h-screen flex-col gap-3 p-4">
      <header className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/90 px-4 py-3">
        <div className="flex items-center gap-3">
          <h1 className="text-base font-bold tracking-tight text-white">IncidentBrain</h1>
          <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5 text-xs">
            <button
              onClick={() => setAgentMode("stateless")}
              className={`rounded-md px-2.5 py-1 ${
                agentMode === "stateless" ? "bg-rose-600 text-white" : "text-slate-400"
              }`}
            >
              Stateless Agent
            </button>
            <button
              onClick={() => setAgentMode("hindsight")}
              className={`rounded-md px-2.5 py-1 ${
                agentMode === "hindsight" ? "bg-emerald-600 text-white" : "text-slate-400"
              }`}
            >
              IncidentBrain (Hindsight)
            </button>
          </div>
        </div>

        <DemoScorecard
          mttrLabel={mttrLabel}
          correctionsCount={correctionsCount}
          secretsRedacted={defenseLogs.length}
          quota={quota}
        />

        <div className="flex items-center gap-2 text-xs">
          <button
            onClick={() => triggerIncident("INC-19")}
            className="flex items-center gap-1 rounded-md bg-cyan-600 px-3 py-1.5 font-medium text-white hover:bg-cyan-500"
          >
            <Play className="h-3.5 w-3.5" />
            Trigger INC-19
          </button>
          <button
            onClick={() => triggerIncident("INC-20")}
            disabled={!inc19Consolidated && agentMode === "hindsight"}
            title={
              !inc19Consolidated && agentMode === "hindsight"
                ? "Waiting for INC-19 memory.consolidated"
                : "Trigger INC-20"
            }
            className="flex items-center gap-1 rounded-md bg-purple-600 px-3 py-1.5 font-medium text-white hover:bg-purple-500 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Play className="h-3.5 w-3.5" />
            Trigger INC-20
          </button>
          <button
            onClick={handleReset}
            className="flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-300 hover:bg-slate-800"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Demo
          </button>
        </div>
      </header>

      {errorMsg && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      <section className="grid min-h-0 flex-1 grid-cols-12 gap-3">
        <div className="col-span-5 min-h-0">
          <IncidentConsole
            incident={incident}
            events={events}
            onApprove={() => handleFeedback(true)}
            onCorrect={(note) => handleFeedback(true, note)}
          />
        </div>
        <div className="col-span-7 min-h-0">
          <MemoryInspector
            memories={memories}
            observations={observations}
            mentalModels={mentalModels}
            defenseLogs={defenseLogs}
            temprTrace={temprTrace}
          />
        </div>
      </section>
    </main>
  );
}
