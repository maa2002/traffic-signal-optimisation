"use client";

import { motion, useMotionValue, animate } from "framer-motion";
import { ArrowRight, Loader2, Zap } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Container } from "@/components/ui/Container";
import { Pill } from "@/components/ui/Pill";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { useMode } from "@/lib/mode";
import { DEFAULT_STATION, PEMS_STATIONS, findStation } from "@/lib/stations";

type PredictResponse = {
  station_id: number;
  predicted_flow: number;
  congestion_level: "low" | "medium" | "high";
  model_version: string;
  model_source: string;
  latency_ms: number;
  timestamp: string;
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";

const NUMERIC_FIELDS: {
  key: "speed" | "flow" | "occupancy";
  label: string;
  step: number;
}[] = [
  { key: "speed", label: "Speed (mph)", step: 1 },
  { key: "flow", label: "Flow (veh/5min)", step: 1 },
  { key: "occupancy", label: "Occupancy (0–1)", step: 0.01 },
];

type FormState = { station_id: number; speed: number; flow: number; occupancy: number };

export function LivePredictions() {
  const { mode } = useMode();
  const isTech = mode === "tech";

  const [form, setForm] = useState<FormState>({
    station_id: DEFAULT_STATION.id,
    speed: DEFAULT_STATION.freeflow_mph,
    flow: 120,
    occupancy: 0.1,
  });
  const [response, setResponse] = useState<PredictResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recent, setRecent] = useState<PredictResponse[]>([]);
  // Track the most recent in-flight fetch so a rapid resubmit aborts the
  // previous one; otherwise a slow request can win the state update over a
  // fresher one. Also aborts on unmount.
  const inflightRef = useRef<AbortController | null>(null);
  useEffect(() => {
    return () => {
      inflightRef.current?.abort();
    };
  }, []);

  const submit = async () => {
    setLoading(true);
    setError(null);
    inflightRef.current?.abort();
    const controller = new AbortController();
    inflightRef.current = controller;
    try {
      const r = await fetch(`${API_BASE}/predict`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
        signal: controller.signal,
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const body = (await r.json()) as PredictResponse;
      if (controller.signal.aborted) return;
      setResponse(body);
      setRecent((prev) => [...prev.slice(-19), body]);
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      setError(
        e instanceof Error ? e.message : "Failed to reach API. Is uvicorn running on :8000?",
      );
    } finally {
      if (inflightRef.current === controller) {
        inflightRef.current = null;
      }
      setLoading(false);
    }
  };

  return (
    <section id="live" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow={isTech ? "Service contract" : "Live prediction"}
          title={
            isTech ? (
              <>
                POST /predict. <span className="text-zinc-500">Schema, latency, fallbacks.</span>
              </>
            ) : (
              <>
                Hit the model. <span className="text-zinc-500">Right now.</span>
              </>
            )
          }
          subtitle={
            isTech
              ? "FastAPI 0.110, Pydantic v2 strict-validating request/response schemas. Single-row latency budget < 100 ms. Degraded mode returns HTTP 503 with structured error body when no model is loaded."
              : "The same FastAPI service that ships in production. Tweak the inputs and see XGBoost predict 15-minute-ahead flow. Latency budget: under 100 ms."
          }
        />

        <div className="mt-14 grid gap-6 lg:grid-cols-[1fr_1.2fr]">
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true, margin: "-10%" }}
            transition={{ duration: 0.7 }}
            className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.04] to-white/[0.01] p-7"
          >
            <div className="flex items-center justify-between">
              <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">POST /predict</div>
              <Pill tone="info" dot>{API_BASE}</Pill>
            </div>

            <div className="mt-6 grid gap-4">
              <StationSelect
                value={form.station_id}
                onChange={(id) =>
                  setForm((s) => {
                    const st = findStation(id);
                    return {
                      ...s,
                      station_id: id,
                      speed: st?.freeflow_mph ?? s.speed,
                    };
                  })
                }
              />
              {NUMERIC_FIELDS.map((f) => (
                <label key={f.key} className="block">
                  <div className="mb-1.5 text-[11px] uppercase tracking-[0.14em] text-zinc-500">
                    {f.label}
                  </div>
                  <input
                    type="number"
                    step={f.step}
                    value={form[f.key]}
                    onChange={(e) => setForm((s) => ({ ...s, [f.key]: Number(e.target.value) }))}
                    className="w-full rounded-xl border border-white/10 bg-zinc-950/60 px-4 py-2.5 font-mono text-base tabular text-zinc-100 outline-none transition-all focus:border-lime-400/40 focus:ring-2 focus:ring-lime-400/20"
                  />
                </label>
              ))}
            </div>

            <button
              onClick={submit}
              disabled={loading}
              className="group mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-lime-400 px-5 py-3 text-sm font-semibold text-zinc-950 shadow-[0_0_30px_rgba(163,230,53,0.25)] transition-all hover:bg-lime-300 hover:shadow-[0_0_40px_rgba(163,230,53,0.45)] disabled:opacity-60"
            >
              {loading ? <Loader2 className="size-4 animate-spin" /> : <Zap className="size-4" strokeWidth={2.5} />}
              <span>{loading ? "Predicting…" : "Predict"}</span>
              <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
            </button>

            {error && (
              <div className="mt-4 rounded-xl border border-red-400/30 bg-red-400/5 px-4 py-3 text-xs text-red-300">
                {error}
              </div>
            )}
          </motion.div>

          <motion.div
            initial={{ opacity: 0, x: 20 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true, margin: "-10%" }}
            transition={{ duration: 0.7, delay: 0.1 }}
            className="space-y-6"
          >
            <div className="grid grid-cols-2 gap-6 sm:grid-cols-4">
              <ResponseTile label="Predicted flow" value={response?.predicted_flow ?? 0} decimals={1} accent className="col-span-2" />
              <ResponseTile label="Latency" value={response?.latency_ms ?? 0} decimals={1} suffix=" ms" />
              <CongestionTile level={response?.congestion_level} />
            </div>

            {isTech ? <TechContractCard response={response} /> : <RecentCard response={response} recent={recent} />}
          </motion.div>
        </div>
      </Container>
    </section>
  );
}

function ResponseTile({
  label, value, decimals, prefix, suffix, accent, className = "",
}: {
  label: string; value: number; decimals: number; prefix?: string; suffix?: string; accent?: boolean; className?: string;
}) {
  const mv = useMotionValue(value);
  const [render, setRender] = useState(value);
  useEffect(() => {
    const controls = animate(mv, value, { duration: 0.9, ease: [0.16, 1, 0.3, 1] });
    const unsub = mv.on("change", (v) => setRender(v));
    return () => { controls.stop(); unsub(); };
  }, [value, mv]);
  return (
    <div className={`rounded-2xl border border-white/8 bg-gradient-to-b from-white/[0.04] to-white/[0.01] p-5 ${className}`}>
      <div className="text-[10px] uppercase tracking-[0.18em] text-zinc-500">{label}</div>
      <div className={`mt-1.5 font-mono text-3xl tabular ${accent ? "text-lime-300" : "text-zinc-100"}`}>
        {prefix}{render.toFixed(decimals)}{suffix}
      </div>
    </div>
  );
}

function CongestionTile({ level }: { level?: "low" | "medium" | "high" }) {
  const styles = {
    low: { bg: "from-lime-400/10 to-transparent", ring: "border-lime-400/30", text: "text-lime-300" },
    medium: { bg: "from-amber-400/10 to-transparent", ring: "border-amber-400/30", text: "text-amber-300" },
    high: { bg: "from-red-400/10 to-transparent", ring: "border-red-400/30", text: "text-red-300" },
  };
  const s = level ? styles[level] : null;
  return (
    <div className={`rounded-2xl border ${s ? s.ring : "border-white/8"} bg-gradient-to-b ${s ? s.bg : "from-white/[0.04] to-white/[0.01]"} p-5`}>
      <div className="text-[10px] uppercase tracking-[0.18em] text-zinc-500">Congestion</div>
      <div className={`mt-1.5 font-mono text-3xl tabular ${s?.text ?? "text-zinc-500"}`}>
        {level ? level.toUpperCase() : "—"}
      </div>
    </div>
  );
}

function RecentCard({ response, recent }: { response: PredictResponse | null; recent: PredictResponse[] }) {
  const station = response ? findStation(response.station_id) : undefined;
  return (
    <div className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-6">
      <div className="flex items-center justify-between">
        <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Recent predictions</div>
        <div className="font-mono text-xs text-zinc-500">{recent.length}/20</div>
      </div>
      {station && (
        <div className="mt-3 flex items-baseline gap-2 font-mono text-xs">
          <span className="text-zinc-500">Station:</span>
          <span className="text-zinc-200">{station.label}</span>
          <span className="text-zinc-600">#{station.id}</span>
        </div>
      )}
      <Sparkline values={recent.map((r) => r.predicted_flow)} />
      <div className="mt-3 flex items-center justify-between text-[11px] text-zinc-500">
        <span>Model: <span className="text-zinc-300">{response?.model_version ?? "—"}</span></span>
        <span>Source: <span className="text-zinc-300">{response?.model_source ?? "—"}</span></span>
      </div>
    </div>
  );
}

function StationSelect({
  value,
  onChange,
}: {
  value: number;
  onChange: (id: number) => void;
}) {
  return (
    <label className="block">
      <div className="mb-1.5 flex items-center justify-between text-[11px] uppercase tracking-[0.14em] text-zinc-500">
        <span>Station</span>
        <span className="font-mono text-zinc-600 normal-case tracking-normal">#{value}</span>
      </div>
      <div className="relative">
        <select
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          className="w-full appearance-none rounded-xl border border-white/10 bg-zinc-950/60 px-4 py-2.5 pr-10 font-mono text-base text-zinc-100 outline-none transition-all focus:border-lime-400/40 focus:ring-2 focus:ring-lime-400/20"
        >
          {PEMS_STATIONS.map((s) => (
            <option key={s.id} value={s.id} className="bg-zinc-950 text-zinc-100">
              {s.label}
            </option>
          ))}
        </select>
        <svg
          className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-zinc-500"
          viewBox="0 0 16 16"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          aria-hidden
        >
          <path d="M4 6l4 4 4-4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
    </label>
  );
}

function TechContractCard({ response }: { response: PredictResponse | null }) {
  const exampleReq = JSON.stringify(
    { station_id: 717045, speed: 55.0, flow: 120.0, occupancy: 0.1 },
    null,
    2,
  );
  const exampleRes = response
    ? JSON.stringify(response, null, 2)
    : JSON.stringify(
        {
          station_id: 717045,
          predicted_flow: 129.005,
          congestion_level: "medium",
          model_version: "7b33898e",
          model_source: "clearml",
          latency_ms: 3.48,
          timestamp: "2026-05-16T00:00:00Z",
        },
        null,
        2,
      );

  return (
    <div className="space-y-4">
      <div className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-6">
        <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Request schema (Pydantic)</div>
        <ul className="mt-3 grid gap-1.5 font-mono text-[12px] text-zinc-300">
          <li><span className="text-zinc-500">station_id</span>: int ≥ 0</li>
          <li><span className="text-zinc-500">speed</span>: float ∈ [0.0, 150.0]</li>
          <li><span className="text-zinc-500">flow</span>: float ≥ 0.0</li>
          <li><span className="text-zinc-500">occupancy</span>: float ∈ [0.0, 1.0]</li>
        </ul>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="overflow-hidden rounded-2xl border border-white/8 bg-zinc-950/60">
          <div className="border-b border-white/5 px-4 py-2 font-mono text-[11px] text-zinc-500">request</div>
          <pre className="overflow-x-auto px-4 py-3 font-mono text-[11px] leading-relaxed text-zinc-300">{exampleReq}</pre>
        </div>
        <div className="overflow-hidden rounded-2xl border border-white/8 bg-zinc-950/60">
          <div className="border-b border-white/5 px-4 py-2 font-mono text-[11px] text-zinc-500">response · 200</div>
          <pre className="overflow-x-auto px-4 py-3 font-mono text-[11px] leading-relaxed text-zinc-300">{exampleRes}</pre>
        </div>
      </div>
      <div className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-6">
        <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Failure modes</div>
        <ul className="mt-3 space-y-2 text-sm text-zinc-300">
          <li className="flex items-start gap-2">
            <Pill tone="warning">503</Pill>
            <span>Model unavailable. Service stays up; returns <code className="font-mono text-zinc-400">{`{ "detail": "model not loaded" }`}</code></span>
          </li>
          <li className="flex items-start gap-2">
            <Pill tone="danger">422</Pill>
            <span>Validation error (out-of-range speed / occupancy / negative flow)</span>
          </li>
          <li className="flex items-start gap-2">
            <Pill tone="info">CORS</Pill>
            <span>localhost:3000, 127.0.0.1:3000 (Next.js dev)</span>
          </li>
        </ul>
      </div>
    </div>
  );
}

function Sparkline({ values }: { values: number[] }) {
  const path = useMemo(() => {
    if (values.length < 2) return "";
    const min = Math.min(...values);
    const max = Math.max(...values);
    const range = max - min || 1;
    return values
      .map((v, i) => {
        const x = (i / (values.length - 1)) * 600;
        const y = 80 - ((v - min) / range) * 80;
        return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
  }, [values]);
  return (
    <svg viewBox="0 0 600 80" className="mt-4 h-24 w-full" preserveAspectRatio="none">
      <defs>
        <linearGradient id="spark-grad" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#a3e635" stopOpacity="0.3" />
          <stop offset="1" stopColor="#a3e635" stopOpacity="0" />
        </linearGradient>
      </defs>
      {path && (
        <>
          <path d={`${path} L600,80 L0,80 Z`} fill="url(#spark-grad)" />
          <path d={path} fill="none" stroke="#a3e635" strokeWidth="1.5" />
        </>
      )}
      {values.length < 2 && (
        <text x="300" y="44" textAnchor="middle" fontSize="11" fill="#71717a" fontFamily="ui-monospace">
          Submit a prediction to start the buffer
        </text>
      )}
    </svg>
  );
}
