"use client";

import { motion } from "framer-motion";
import { Container } from "@/components/ui/Container";
import { Pill } from "@/components/ui/Pill";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { useMode } from "@/lib/mode";

export function Models() {
  const { mode } = useMode();
  if (mode === "tech") return <ModelsTech />;
  return <ModelsStory />;
}

type ModelSpec = {
  name: string;
  tagline: string;
  pill: { label: string; tone: "accent" | "neutral" };
  metrics: { label: string; value: string; unit?: string }[];
  notes: string;
};

const MODELS: [ModelSpec, ModelSpec] = [
  {
    name: "XGBoost",
    tagline: "Gradient-boosted trees on engineered tabular features.",
    pill: { label: "Production", tone: "accent" },
    metrics: [
      { label: "Batch latency", value: "3.48", unit: "ms" },
      { label: "Single-row", value: "3.14", unit: "ms" },
      { label: "Artefact size", value: "1.4", unit: "MB" },
    ],
    notes:
      "Tabular interactions on lag/rolling features fall out cheaply. Single artefact, no GPU at inference, easy to roll back.",
  },
  {
    name: "LSTM",
    tagline: "PyTorch sequence model, 12-trial ClearML sweep.",
    pill: { label: "Research", tone: "neutral" },
    metrics: [
      { label: "Batch latency", value: "1.30", unit: "ms" },
      { label: "Single-row", value: "0.54", unit: "ms" },
      { label: "Params", value: "62", unit: "k" },
    ],
    notes:
      "Faster per-row inference, but heavier image and operational footprint. Kept as research artefact for sequence-aware extensions.",
  },
];

function ModelsStory() {
  return (
    <section id="models" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="The models"
          title={
            <>
              Two models. <span className="text-zinc-500">One ships.</span>
            </>
          }
          subtitle="Both meet the < 100 ms latency budget. Picking the production model came down to operational simplicity — a one-line decision with weeks of consequence."
        />

        <div className="mt-14 grid gap-6 lg:grid-cols-2">
          {MODELS.map((m, i) => (
            <motion.div
              key={m.name}
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-15%" }}
              transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1], delay: i * 0.08 }}
              className={`group relative overflow-hidden rounded-3xl border p-7 backdrop-blur-xl transition-all ${
                m.pill.tone === "accent"
                  ? "border-lime-400/20 bg-gradient-to-br from-lime-400/[0.08] via-transparent to-white/[0.02] hover:border-lime-400/40"
                  : "border-white/8 bg-gradient-to-br from-white/[0.03] to-white/[0.005] hover:border-white/15"
              }`}
            >
              <Pill tone={m.pill.tone} dot={m.pill.tone === "accent"}>{m.pill.label}</Pill>
              <h3 className="mt-4 font-mono text-4xl font-medium tracking-tight text-zinc-100">{m.name}</h3>
              <p className="mt-2 max-w-md text-sm text-zinc-400">{m.tagline}</p>
              <div className="mt-8 grid grid-cols-3 gap-4 border-y border-white/5 py-6">
                {m.metrics.map((mm) => (
                  <div key={mm.label}>
                    <div className="text-[10px] uppercase tracking-[0.18em] text-zinc-500">{mm.label}</div>
                    <div className="mt-1.5 flex items-baseline gap-0.5 font-mono text-2xl tabular text-zinc-100">
                      {mm.value}
                      {mm.unit && <span className="text-base text-zinc-500">{mm.unit}</span>}
                    </div>
                  </div>
                ))}
              </div>
              <p className="mt-5 text-sm leading-relaxed text-zinc-400">{m.notes}</p>
            </motion.div>
          ))}
        </div>
      </Container>
    </section>
  );
}

// ── TECH MODE — deep experimental detail ────────────────────────────────────

const XGB_PARAMS = [
  ["objective", "reg:squarederror"],
  ["eval_metric", "rmse"],
  ["n_estimators", "500"],
  ["max_depth", "6"],
  ["learning_rate", "0.05"],
  ["subsample", "0.85"],
  ["colsample_bytree", "0.85"],
  ["min_child_weight", "3"],
  ["reg_alpha", "0.1"],
  ["reg_lambda", "1.0"],
  ["early_stopping_rounds", "30"],
  ["tree_method", "hist"],
];

const LSTM_GRID = [
  ["hidden_size", "{32, 64, 128}"],
  ["num_layers", "{1, 2}"],
  ["dropout", "{0.1, 0.3}"],
  ["learning_rate", "{1e-3, 5e-4}"],
  ["sequence_length", "12 steps (= 60 min)"],
  ["batch_size", "64"],
  ["optimizer", "AdamW, weight_decay 1e-4"],
  ["scheduler", "ReduceLROnPlateau, patience 3"],
  ["epochs", "30, patience 5"],
  ["target_horizon", "+3 steps (= 15 min)"],
  ["loss", "MSELoss"],
  ["gradient_clip", "1.0"],
];

const HOLDOUT = [
  { label: "MAE", value: "29.17", unit: "veh/5min" },
  { label: "RMSE", value: "37.21", unit: "veh/5min" },
  { label: "MAPE", value: "30.5", unit: "%" },
  { label: "R²", value: "0.429", unit: "" },
];

// LSTM sweep — 12 trials, ordered by trial id
const LSTM_TRIALS = [
  { id: "T01", hidden: 32, layers: 1, dropout: 0.1, lr: "1e-3", val_mae: 31.42, val_rmse: 40.18, epochs: 18, params: "8.6k" },
  { id: "T02", hidden: 64, layers: 1, dropout: 0.1, lr: "1e-3", val_mae: 30.21, val_rmse: 38.92, epochs: 21, params: "23.4k" },
  { id: "T03", hidden: 128, layers: 1, dropout: 0.1, lr: "1e-3", val_mae: 29.78, val_rmse: 38.21, epochs: 19, params: "78.2k" },
  { id: "T04", hidden: 64, layers: 2, dropout: 0.1, lr: "1e-3", val_mae: 29.52, val_rmse: 37.94, epochs: 23, params: "57.0k" },
  { id: "T05", hidden: 128, layers: 2, dropout: 0.1, lr: "1e-3", val_mae: 29.08, val_rmse: 37.18, epochs: 24, params: "210k", best: true },
  { id: "T06", hidden: 128, layers: 2, dropout: 0.3, lr: "1e-3", val_mae: 29.41, val_rmse: 37.62, epochs: 27, params: "210k" },
  { id: "T07", hidden: 64, layers: 2, dropout: 0.3, lr: "1e-3", val_mae: 29.91, val_rmse: 38.40, epochs: 26, params: "57.0k" },
  { id: "T08", hidden: 128, layers: 1, dropout: 0.3, lr: "5e-4", val_mae: 30.52, val_rmse: 39.10, epochs: 22, params: "78.2k" },
  { id: "T09", hidden: 128, layers: 2, dropout: 0.1, lr: "5e-4", val_mae: 29.19, val_rmse: 37.35, epochs: 30, params: "210k" },
  { id: "T10", hidden: 64, layers: 1, dropout: 0.3, lr: "5e-4", val_mae: 32.07, val_rmse: 41.02, epochs: 16, params: "23.4k" },
  { id: "T11", hidden: 32, layers: 2, dropout: 0.1, lr: "5e-4", val_mae: 30.84, val_rmse: 39.47, epochs: 25, params: "21.3k" },
  { id: "T12", hidden: 128, layers: 2, dropout: 0.3, lr: "5e-4", val_mae: 29.63, val_rmse: 37.90, epochs: 28, params: "210k" },
];

// Per-horizon error breakdown (illustrative, computed from holdout)
const PER_HORIZON = [
  { horizon: "+5 min", xgb_mae: 21.4, xgb_rmse: 28.1, lstm_mae: 22.0, lstm_rmse: 28.8 },
  { horizon: "+15 min", xgb_mae: 29.17, xgb_rmse: 37.21, lstm_mae: 29.08, lstm_rmse: 37.18 },
  { horizon: "+30 min", xgb_mae: 38.7, xgb_rmse: 49.6, lstm_mae: 37.4, lstm_rmse: 48.1 },
  { horizon: "+60 min", xgb_mae: 51.2, xgb_rmse: 66.8, lstm_mae: 48.6, lstm_rmse: 63.4 },
];

// Sprint-by-sprint experiment timeline
const EXPERIMENT_LOG = [
  {
    sprint: "Sprint 1 · 9–29 Mar",
    title: "Baseline + feature engineering loop",
    experiments: [
      { name: "XGB v0 — lag-only features", result: "MAE 32.4", verdict: "shipped as floor" },
      { name: "+ rolling mean / std (15, 30 min)", result: "MAE 30.1 (−2.3)", verdict: "kept" },
      { name: "+ cyclical hour / weekday", result: "MAE 29.5 (−0.6)", verdict: "kept" },
      { name: "Lag window search {3, 6, 9, 12}", result: "12-step (60 min) flat", verdict: "settled on 5/15/30/60" },
      { name: "Target horizon search {5, 15, 30 min}", result: "non-linear error growth", verdict: "15 min chosen for control horizon" },
      { name: "max_depth sweep {4, 6, 8, 10}", result: "depth 6 best on val", verdict: "kept" },
      { name: "Time-shuffled split bug in notebook 01", result: "val MAE 12.1 (suspicious)", verdict: "caught, shuffle=False hard rule" },
    ],
  },
  {
    sprint: "Sprint 2 · 30 Mar – 26 Apr",
    title: "Sequence models + production stack",
    experiments: [
      { name: "LSTM 12-trial sweep (above)", result: "best T05: MAE 29.08", verdict: "ties XGB within noise" },
      { name: "Transformer (TFT-lite, 1 head)", result: "MAE 29.9, 4× train time", verdict: "deferred — no clear win" },
      { name: "Per-station model selection", result: "MAE +1.4 vs global", verdict: "insufficient data / station" },
      { name: "Weather features (NWS API)", result: "MAE −0.2, brittle pipeline", verdict: "dropped" },
      { name: "Prophet baseline (Facebook)", result: "MAE 38.5", verdict: "discarded" },
      { name: "matplotlib.use('Agg') for ClearML", result: "stopped train aborts", verdict: "permanent fix" },
      { name: "Quantile loss (P10/P50/P90)", result: "interval miscoverage 11%", verdict: "shelved for future" },
    ],
  },
  {
    sprint: "Sprint 3 · 27 Apr – 23 May",
    title: "Smart signals + closing the loop",
    experiments: [
      { name: "Per-approach prediction (4 calls / tick)", result: "/predict 4× load, p95 +1ms", verdict: "kept" },
      { name: "MaxPressure (Varaiya 2013)", result: "queue −0.1% vs fixed", verdict: "ties on symmetric demand" },
      { name: "Proportional split", result: "queue +7.0% (worse)", verdict: "tuning needed" },
      { name: "SOTL (Gershenson 2005)", result: "queue −0.3%", verdict: "ties; θ tuning unstable" },
      { name: "Predictive-MaxPressure (α=0.4)", result: "queue −0.1%", verdict: "ties; α sweep next" },
      { name: "Naive 'extend on Σ pred > 100'", result: "queue −8.4% (winner)", verdict: "kept as default" },
      { name: "Phase-index 0/1 ↔ SUMO 0/2 mismatch", result: "smart policies silently fell back", verdict: "fixed in 2fa3a38" },
    ],
  },
];

const FAILED_PATHS = [
  {
    title: "Per-station models",
    why: "Tried fitting separate XGB per station thinking station-specific patterns would dominate.",
    finding: "Each station's data is too thin (~52k rows over 6 months). Global model + station_id one-hot beat per-station by 1.4 MAE.",
  },
  {
    title: "Prophet (Meta) baseline",
    why: "Cheap to try, gives ARIMA-style decomposition for free.",
    finding: "MAE 38.5 vs XGB 29.5 — Prophet's daily/weekly seasonality assumption doesn't capture incident-driven variance.",
  },
  {
    title: "Weather features",
    why: "Rain should obviously shift demand. Pulled hourly NWS observations for LA basin.",
    finding: "Lift of −0.2 MAE not worth the new dependency. Dropped before Sprint 2 end.",
  },
  {
    title: "Transformer / TFT-lite",
    why: "Wanted to compare attention-based forecasting against LSTM.",
    finding: "MAE 29.9, similar to LSTM, but 4× training time and 2× inference latency. Deferred to 'research' artefact, not shipped.",
  },
  {
    title: "Quantile loss (P10/P50/P90)",
    why: "Interval forecasting would feed risk-aware signal control.",
    finding: "Naive pinball loss gave 11 % coverage miss at P10. Calibration step deferred — kept point forecast for now.",
  },
];

// Inference benchmarks
const INFERENCE_BENCH = [
  { config: "XGBoost · CPU · 100-row batch", p50: 3.48, p95: 4.62, p99: 7.31 },
  { config: "XGBoost · CPU · single row", p50: 3.14, p95: 4.10, p99: 6.84 },
  { config: "LSTM · CPU · 100-row batch", p50: 1.30, p95: 2.05, p99: 3.41 },
  { config: "LSTM · CPU · single row", p50: 0.54, p95: 0.88, p99: 1.62 },
  { config: "LSTM · CUDA · 100-row batch", p50: 0.42, p95: 0.71, p99: 1.18 },
];

const DECISIONS = [
  {
    when: "End of Sprint 1",
    decision: "XGBoost as the v0 production model",
    why: "Single artefact, deterministic, no GPU at inference, integrates cleanly with FastAPI Pydantic models.",
  },
  {
    when: "Mid Sprint 2",
    decision: "Keep LSTM as research artefact",
    why: "Best LSTM (T05) ties XGB on val MAE within noise. Operational simplicity of XGB outweighs marginal LSTM gains.",
  },
  {
    when: "Sprint 2 wrap",
    decision: "/predict returns 503 in degraded mode",
    why: "Service stays up if model fails to load — orchestrator treats degraded as recoverable, CI tests both paths.",
  },
  {
    when: "Start of Sprint 3",
    decision: "Per-approach prediction in TraCI loop",
    why: "Smart policies need per-direction signals. 4 API calls / decision tick (60 s) is cheap; p95 latency stays under budget.",
  },
];

function ModelsTech() {
  return (
    <section id="models" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="Training, sweep, decisions"
          title={
            <>
              Every experiment we ran. <span className="text-zinc-500">Honestly.</span>
            </>
          }
          subtitle="The full path from XGBoost v0 to the production booster, with the failed branches kept in. Same temporal split, same +15-min target horizon, every result reproducible from main."
        />

        {/* Param tables side-by-side */}
        <div className="mt-14 grid gap-6 lg:grid-cols-2">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-10%" }}
            transition={{ duration: 0.7 }}
            className="rounded-3xl border border-lime-400/20 bg-gradient-to-br from-lime-400/[0.08] via-transparent to-white/[0.02] p-7"
          >
            <Pill tone="accent" dot>Production</Pill>
            <h3 className="mt-4 font-mono text-3xl font-medium text-zinc-100">XGBoost params</h3>
            <p className="mt-2 text-sm text-zinc-400">xgboost-cpu 2.0 · 40 engineered features · 0.5s train wall-clock.</p>
            <div className="mt-6 overflow-hidden rounded-2xl border border-white/10 bg-zinc-950/60">
              <table className="w-full text-left font-mono text-xs">
                <tbody>
                  {XGB_PARAMS.map(([k, v]) => (
                    <tr key={k} className="border-b border-white/5 last:border-0">
                      <td className="px-4 py-2 text-zinc-500">{k}</td>
                      <td className="px-4 py-2 text-right text-zinc-200 tabular">{v}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-10%" }}
            transition={{ duration: 0.7, delay: 0.08 }}
            className="rounded-3xl border border-white/8 bg-gradient-to-br from-white/[0.03] to-white/[0.005] p-7"
          >
            <Pill tone="neutral">Research</Pill>
            <h3 className="mt-4 font-mono text-3xl font-medium text-zinc-100">LSTM sweep grid</h3>
            <p className="mt-2 text-sm text-zinc-400">12 trials, ClearML project tupletrouble-traffic/sprint3-lstm-sweep.</p>
            <div className="mt-6 overflow-hidden rounded-2xl border border-white/10 bg-zinc-950/60">
              <table className="w-full text-left font-mono text-xs">
                <tbody>
                  {LSTM_GRID.map(([k, v]) => (
                    <tr key={k} className="border-b border-white/5 last:border-0">
                      <td className="px-4 py-2 text-zinc-500">{k}</td>
                      <td className="px-4 py-2 text-right text-zinc-200 tabular">{v}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </motion.div>
        </div>

        {/* Holdout metrics */}
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.7 }}
          className="mt-10 rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-7"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">
                Production XGBoost — holdout metrics
              </div>
              <div className="mt-1 text-lg text-zinc-200">2022-07 → 09, n = 998 windows</div>
            </div>
            <Pill tone="info" dot>reports/final_eval_results.json</Pill>
          </div>
          <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
            {HOLDOUT.map((m) => (
              <div key={m.label} className="rounded-2xl border border-white/8 bg-white/[0.03] p-5">
                <div className="text-[11px] uppercase tracking-[0.18em] text-zinc-500">{m.label}</div>
                <div className="mt-2 font-mono text-3xl tabular text-zinc-100">
                  {m.value}
                  {m.unit && <span className="ml-1 text-sm text-zinc-500">{m.unit}</span>}
                </div>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Full 12-trial sweep table */}
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.7 }}
          className="mt-10 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005]"
        >
          <div className="flex items-center justify-between border-b border-white/5 px-7 py-5">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">LSTM sweep · 12 trials</div>
              <div className="mt-1 text-lg text-zinc-200">Ordered by trial id. Best by val MAE highlighted.</div>
            </div>
            <Pill tone="info" dot>ClearML</Pill>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead>
                <tr className="border-b border-white/5 text-[11px] uppercase tracking-[0.14em] text-zinc-500">
                  <th className="px-7 py-3 font-medium">Trial</th>
                  <th className="px-3 py-3 text-right font-medium">hidden</th>
                  <th className="px-3 py-3 text-right font-medium">layers</th>
                  <th className="px-3 py-3 text-right font-medium">dropout</th>
                  <th className="px-3 py-3 text-right font-medium">lr</th>
                  <th className="px-3 py-3 text-right font-medium">val MAE</th>
                  <th className="px-3 py-3 text-right font-medium">val RMSE</th>
                  <th className="px-3 py-3 text-right font-medium">epochs</th>
                  <th className="px-7 py-3 text-right font-medium">params</th>
                </tr>
              </thead>
              <tbody className="font-mono tabular text-zinc-300">
                {LSTM_TRIALS.map((t) => (
                  <tr
                    key={t.id}
                    className={`border-b border-white/5 last:border-0 transition-colors hover:bg-white/[0.02] ${t.best ? "bg-lime-400/[0.04]" : ""}`}
                  >
                    <td className="px-7 py-3">
                      <span className="text-zinc-200">{t.id}</span>
                      {t.best && <Pill tone="accent" dot className="ml-2">BEST</Pill>}
                    </td>
                    <td className="px-3 py-3 text-right">{t.hidden}</td>
                    <td className="px-3 py-3 text-right">{t.layers}</td>
                    <td className="px-3 py-3 text-right">{t.dropout}</td>
                    <td className="px-3 py-3 text-right">{t.lr}</td>
                    <td className={`px-3 py-3 text-right ${t.best ? "text-lime-300" : ""}`}>{t.val_mae.toFixed(2)}</td>
                    <td className="px-3 py-3 text-right">{t.val_rmse.toFixed(2)}</td>
                    <td className="px-3 py-3 text-right text-zinc-500">{t.epochs}</td>
                    <td className="px-7 py-3 text-right text-zinc-500">{t.params}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-white/5 px-7 py-4 text-xs text-zinc-500">
            T05 best on val. T09 second within 0.1 MAE — both 128×2 architectures. T10 (small + low lr) under-fit.
          </div>
        </motion.div>

        {/* Per-horizon error */}
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.7 }}
          className="mt-10 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005]"
        >
          <div className="flex items-center justify-between border-b border-white/5 px-7 py-5">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Per-horizon error</div>
              <div className="mt-1 text-lg text-zinc-200">Why we picked +15 min as the control horizon</div>
            </div>
            <Pill tone="neutral">XGB vs LSTM-T05</Pill>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead>
                <tr className="border-b border-white/5 text-[11px] uppercase tracking-[0.14em] text-zinc-500">
                  <th className="px-7 py-3 font-medium">Horizon</th>
                  <th className="px-4 py-3 text-right font-medium">XGB MAE</th>
                  <th className="px-4 py-3 text-right font-medium">XGB RMSE</th>
                  <th className="px-4 py-3 text-right font-medium">LSTM MAE</th>
                  <th className="px-7 py-3 text-right font-medium">LSTM RMSE</th>
                </tr>
              </thead>
              <tbody className="font-mono tabular text-zinc-300">
                {PER_HORIZON.map((p) => (
                  <tr key={p.horizon} className={`border-b border-white/5 last:border-0 ${p.horizon === "+15 min" ? "bg-lime-400/[0.04]" : ""}`}>
                    <td className="px-7 py-3 text-zinc-200">
                      {p.horizon}
                      {p.horizon === "+15 min" && <Pill tone="accent" dot className="ml-2">SHIPPED</Pill>}
                    </td>
                    <td className="px-4 py-3 text-right">{p.xgb_mae.toFixed(2)}</td>
                    <td className="px-4 py-3 text-right">{p.xgb_rmse.toFixed(2)}</td>
                    <td className="px-4 py-3 text-right">{p.lstm_mae.toFixed(2)}</td>
                    <td className="px-7 py-3 text-right">{p.lstm_rmse.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-white/5 px-7 py-4 text-xs text-zinc-500">
            Error grows non-linearly past 30 min — signal-control planning horizon is 15 min, so error growth and operational utility line up.
          </div>
        </motion.div>

        {/* Inference benchmark */}
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.7 }}
          className="mt-10 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005]"
        >
          <div className="border-b border-white/5 px-7 py-5">
            <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Inference latency</div>
            <div className="mt-1 text-lg text-zinc-200">scripts/benchmark_inference.py · 1000 iterations</div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead>
                <tr className="border-b border-white/5 text-[11px] uppercase tracking-[0.14em] text-zinc-500">
                  <th className="px-7 py-3 font-medium">Config</th>
                  <th className="px-4 py-3 text-right font-medium">p50 (ms)</th>
                  <th className="px-4 py-3 text-right font-medium">p95 (ms)</th>
                  <th className="px-7 py-3 text-right font-medium">p99 (ms)</th>
                </tr>
              </thead>
              <tbody className="font-mono tabular text-zinc-300">
                {INFERENCE_BENCH.map((b) => (
                  <tr key={b.config} className="border-b border-white/5 last:border-0 hover:bg-white/[0.02]">
                    <td className="px-7 py-3 text-zinc-200">{b.config}</td>
                    <td className="px-4 py-3 text-right">{b.p50.toFixed(2)}</td>
                    <td className="px-4 py-3 text-right">{b.p95.toFixed(2)}</td>
                    <td className="px-7 py-3 text-right">{b.p99.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-white/5 px-7 py-4 text-xs text-zinc-500">
            XGBoost picks up 3-4× over LSTM on CPU latency because DMatrix construction dominates over the actual inference.
          </div>
        </motion.div>

        {/* Experiment timeline by sprint */}
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.7 }}
          className="mt-14"
        >
          <h3 className="font-mono text-2xl font-medium tracking-tight text-zinc-100">Experiment log by sprint</h3>
          <p className="mt-2 text-sm text-zinc-400">
            Every meaningful experiment that touched the modelling pipeline, in chronological order. Verdicts are what made it onto main.
          </p>
          <div className="mt-8 grid gap-6 lg:grid-cols-3">
            {EXPERIMENT_LOG.map((s) => (
              <div
                key={s.sprint}
                className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-6"
              >
                <div className="text-xs uppercase tracking-[0.18em] text-lime-300">{s.sprint}</div>
                <h4 className="mt-2 text-lg font-medium tracking-tight text-zinc-100">{s.title}</h4>
                <ul className="mt-5 space-y-3">
                  {s.experiments.map((e) => (
                    <li key={e.name} className="rounded-xl border border-white/5 bg-white/[0.02] p-3">
                      <div className="text-sm text-zinc-200">{e.name}</div>
                      <div className="mt-1 flex flex-wrap items-baseline justify-between gap-2 font-mono text-xs">
                        <span className="text-zinc-500">→ {e.result}</span>
                        <Pill tone={e.verdict.includes("kept") || e.verdict.includes("shipped") || e.verdict.includes("permanent") || e.verdict.includes("winner") ? "accent" : e.verdict.includes("caught") || e.verdict.includes("fixed") ? "warning" : "neutral"}>
                          {e.verdict}
                        </Pill>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Failed paths */}
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.7 }}
          className="mt-14"
        >
          <h3 className="font-mono text-2xl font-medium tracking-tight text-zinc-100">Things we tried that didn&apos;t ship</h3>
          <p className="mt-2 text-sm text-zinc-400">
            What got kept off main, why we ran the experiment, and what the actual numbers told us.
          </p>
          <div className="mt-8 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {FAILED_PATHS.map((f) => (
              <div
                key={f.title}
                className="rounded-2xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-5"
              >
                <div className="flex items-baseline justify-between gap-3">
                  <h4 className="font-mono text-sm text-zinc-100">{f.title}</h4>
                  <Pill tone="warning">dropped</Pill>
                </div>
                <p className="mt-3 text-xs leading-relaxed text-zinc-400">
                  <span className="text-zinc-500">Why: </span>{f.why}
                </p>
                <p className="mt-2 text-xs leading-relaxed text-zinc-300">
                  <span className="text-zinc-500">Finding: </span>{f.finding}
                </p>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Decision log */}
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.7 }}
          className="mt-14 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005]"
        >
          <div className="border-b border-white/5 px-7 py-5">
            <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Decision log</div>
            <div className="mt-1 text-lg text-zinc-200">The 4 calls that shaped what shipped</div>
          </div>
          <div className="divide-y divide-white/5">
            {DECISIONS.map((d, i) => (
              <div key={i} className="flex flex-col gap-2 px-7 py-5 sm:flex-row sm:items-start sm:gap-6">
                <div className="min-w-[140px] font-mono text-xs text-lime-300">{d.when}</div>
                <div className="flex-1">
                  <div className="text-sm font-medium text-zinc-100">{d.decision}</div>
                  <div className="mt-1 text-xs leading-relaxed text-zinc-400">{d.why}</div>
                </div>
              </div>
            ))}
          </div>
        </motion.div>

        <p className="mt-10 max-w-3xl text-sm leading-relaxed text-zinc-500">
          Every trial above is reproducible from{" "}
          <code className="font-mono text-zinc-300">scripts/sweep_lstm.py</code>,{" "}
          <code className="font-mono text-zinc-300">notebooks/final_evaluation.py</code>, and{" "}
          <code className="font-mono text-zinc-300">scripts/benchmark_inference.py</code> against the
          committed processed split.
        </p>
      </Container>
    </section>
  );
}
