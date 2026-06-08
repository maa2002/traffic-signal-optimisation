"use client";

import { useEffect, useState } from "react";
import { animate, useMotionValue } from "framer-motion";

import { useSimWebSocket, type WsStatus } from "@/lib/ws-sim";
import IntersectionDeckGL from "./IntersectionDeckGL";

// Full policy set kept in the type so backend wiring stays unchanged.
// `predictive-max-pressure` is intentionally omitted from VISIBLE_POLICIES —
// it underperforms fixed-time on the rush-hour profile; hidden from the
// UI until the tuning is re-validated.
const POLICIES = [
  "fixed",
  "naive",
  "max-pressure",
  "proportional",
  "predictive-max-pressure",
  "sotl",
] as const;

const VISIBLE_POLICIES = [
  "fixed",
  "naive",
  "max-pressure",
  "proportional",
  "sotl",
] as const;

type Policy = (typeof POLICIES)[number];

export type PairedIntersectionsProps = {
  mode?: "live" | "mock";
};

function StatusPill({ status }: { status: WsStatus }) {
  const colors: Record<WsStatus, string> = {
    idle: "bg-neutral-700 text-neutral-300",
    connecting: "bg-amber-900/50 text-amber-300",
    ready: "bg-sky-900/50 text-sky-300",
    running: "bg-emerald-900/50 text-emerald-300",
    done: "bg-neutral-700 text-neutral-300",
    error: "bg-red-900/50 text-red-300",
  };
  return (
    <span className={`px-2 py-0.5 rounded text-[10px] uppercase tracking-wider ${colors[status]}`}>
      {status}
    </span>
  );
}

function AnimatedPct({ value }: { value: number }) {
  const mv = useMotionValue(value);
  const [display, setDisplay] = useState(value);

  useEffect(() => {
    const controls = animate(mv, value, {
      duration: 0.6,
      ease: "easeOut",
      onUpdate: (v) => setDisplay(v),
    });
    return () => controls.stop();
  }, [value, mv]);

  const positive = display >= 0;
  const color = positive ? "text-emerald-400" : "text-red-400";
  const sign = positive ? "+" : "";
  return (
    <span className={`font-mono font-semibold tabular-nums ${color}`}>
      {sign}
      {display.toFixed(1)}%
    </span>
  );
}

export default function PairedIntersections({ mode = "live" }: PairedIntersectionsProps) {
  const { status, frame, error, controls } = useSimWebSocket(undefined, { mode });

  const [duration, setDuration] = useState(180);
  const [policy, setPolicy] = useState<Policy>("max-pressure");
  const [rushHour, setRushHour] = useState(true);

  const running = status === "running";

  const onPrimary = () => {
    if (running) controls.stop();
    else controls.start({ duration_s: duration, policy, rush_hour: rushHour });
  };

  return (
    <div className="w-full max-w-6xl mx-auto px-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <IntersectionDeckGL
          snapshot={frame?.baseline ?? null}
          title="Fixed-time baseline"
          subtitle={frame ? `t = ${frame.sim_time_s.toFixed(1)}s · step ${frame.step}` : undefined}
        />
        <IntersectionDeckGL
          snapshot={frame?.smart ?? null}
          title={`Smart: ${frame?.policy ?? policy}`}
          subtitle={
            frame
              ? `decisions ${frame.decisions} · extensions ${frame.extensions}`
              : undefined
          }
        />
      </div>

      <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-lg border border-neutral-800 bg-neutral-900/60 px-3 py-2">
          <div className="text-[10px] uppercase tracking-wider text-neutral-500">
            Queue reduction
          </div>
          <div className="text-lg">
            <AnimatedPct value={frame?.improvements.queue_reduction_pct ?? 0} />
          </div>
        </div>
        <div className="rounded-lg border border-neutral-800 bg-neutral-900/60 px-3 py-2">
          <div className="text-[10px] uppercase tracking-wider text-neutral-500">
            Delay reduction
          </div>
          <div className="text-lg">
            <AnimatedPct value={frame?.improvements.delay_reduction_pct ?? 0} />
          </div>
        </div>
        <div className="rounded-lg border border-neutral-800 bg-neutral-900/60 px-3 py-2">
          <div className="text-[10px] uppercase tracking-wider text-neutral-500">Decisions</div>
          <div className="text-lg font-mono tabular-nums text-neutral-100">
            {frame?.decisions ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-neutral-800 bg-neutral-900/60 px-3 py-2">
          <div className="text-[10px] uppercase tracking-wider text-neutral-500">API</div>
          <div className="text-lg font-mono text-neutral-100">
            {frame?.api_available === false ? "offline" : "online"}
          </div>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-end gap-3 rounded-lg border border-neutral-800 bg-neutral-900/60 px-4 py-3">
        <div>
          <label className="block text-[10px] uppercase tracking-wider text-neutral-500 mb-1">
            Duration (s)
          </label>
          <input
            type="number"
            min={10}
            max={3600}
            value={duration}
            onChange={(e) => setDuration(Number(e.target.value))}
            disabled={running}
            className="w-24 rounded bg-neutral-950 border border-neutral-700 px-2 py-1 text-sm text-neutral-100 disabled:opacity-50"
          />
        </div>
        <div>
          <label className="block text-[10px] uppercase tracking-wider text-neutral-500 mb-1">
            Policy
          </label>
          <select
            value={policy}
            onChange={(e) => setPolicy(e.target.value as Policy)}
            disabled={running}
            className="rounded bg-neutral-950 border border-neutral-700 px-2 py-1 text-sm text-neutral-100 disabled:opacity-50"
          >
            {VISIBLE_POLICIES.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
        <label className="flex items-center gap-2 text-sm text-neutral-300 mb-1">
          <input
            type="checkbox"
            checked={rushHour}
            onChange={(e) => setRushHour(e.target.checked)}
            disabled={running}
            className="accent-emerald-500"
          />
          Rush hour
        </label>
        <div className="flex-1" />
        <div className="flex items-center gap-2">
          <StatusPill status={status} />
          <button
            type="button"
            onClick={onPrimary}
            className={`px-4 py-1.5 rounded text-sm font-medium ${
              running
                ? "bg-red-600 hover:bg-red-500 text-white"
                : "bg-emerald-600 hover:bg-emerald-500 text-white"
            }`}
          >
            {running ? "Stop" : "Start"}
          </button>
          <button
            type="button"
            onClick={() => controls.reset()}
            disabled={running}
            className="px-3 py-1.5 rounded text-sm font-medium bg-neutral-800 hover:bg-neutral-700 text-neutral-100 disabled:opacity-40"
          >
            Reset
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-3 rounded border border-red-900/60 bg-red-950/40 px-3 py-2 text-sm text-red-300">
          {error}
        </div>
      )}
    </div>
  );
}
