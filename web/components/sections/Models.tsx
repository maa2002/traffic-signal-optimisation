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
      { label: "Batch mean", value: "3.48", unit: "ms" },
      { label: "Single mean", value: "3.14", unit: "ms" },
      { label: "Bundled artefact", value: "0.8", unit: "MB" },
    ],
    notes:
      "Shipped behind /predict. Latency was measured on CPU over the synthetic sample using 3 warm-ups and 20 timed iterations.",
  },
  {
    name: "LSTM",
    tagline: "PyTorch sequence model with a reproducible sweep runner.",
    pill: { label: "Research pipeline", tone: "neutral" },
    metrics: [
      { label: "Batch mean", value: "1.30", unit: "ms" },
      { label: "Single mean", value: "0.54", unit: "ms" },
      { label: "Full sweep", value: "TBD" },
    ],
    notes:
      "The training and 12-configuration sweep code is present, but full accuracy results and the trained checkpoint are not committed.",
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
              Two pipelines. <span className="text-zinc-500">One deployed.</span>
            </>
          }
          subtitle="Both met the documented CPU latency budget on the synthetic sample. XGBoost ships because it is already integrated and operationally simpler; a regenerated real-data accuracy comparison remains future work."
        />

        <div className="mt-14 grid gap-6 lg:grid-cols-2">
          {MODELS.map((model, index) => (
            <motion.div
              key={model.name}
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-15%" }}
              transition={{
                duration: 0.7,
                ease: [0.16, 1, 0.3, 1],
                delay: index * 0.08,
              }}
              className={`group relative overflow-hidden rounded-3xl border p-7 backdrop-blur-xl transition-all ${
                model.pill.tone === "accent"
                  ? "border-lime-400/20 bg-gradient-to-br from-lime-400/[0.08] via-transparent to-white/[0.02] hover:border-lime-400/40"
                  : "border-white/8 bg-gradient-to-br from-white/[0.03] to-white/[0.005] hover:border-white/15"
              }`}
            >
              <Pill tone={model.pill.tone} dot={model.pill.tone === "accent"}>
                {model.pill.label}
              </Pill>
              <h3 className="mt-4 font-mono text-4xl font-medium tracking-tight text-zinc-100">
                {model.name}
              </h3>
              <p className="mt-2 max-w-md text-sm text-zinc-400">{model.tagline}</p>
              <div className="mt-8 grid grid-cols-3 gap-4 border-y border-white/5 py-6">
                {model.metrics.map((metric) => (
                  <div key={metric.label}>
                    <div className="text-[10px] uppercase tracking-[0.18em] text-zinc-500">
                      {metric.label}
                    </div>
                    <div className="mt-1.5 flex items-baseline gap-0.5 font-mono text-2xl tabular text-zinc-100">
                      {metric.value}
                      {metric.unit && (
                        <span className="text-base text-zinc-500">{metric.unit}</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
              <p className="mt-5 text-sm leading-relaxed text-zinc-400">{model.notes}</p>
            </motion.div>
          ))}
        </div>
      </Container>
    </section>
  );
}

const XGB_PARAMS = [
  ["n_estimators", "200"],
  ["max_depth", "6"],
  ["learning_rate", "0.1"],
  ["subsample", "0.8"],
  ["colsample_bytree", "0.8"],
  ["random_state", "42"],
];

const LSTM_CONFIG = [
  ["default hidden_size", "64"],
  ["default num_layers", "2"],
  ["default dropout", "0.2"],
  ["default learning_rate", "1e-3"],
  ["default batch_size", "32"],
  ["default epochs", "50"],
  ["sweep hidden_size", "{32, 64, 128}"],
  ["sweep num_layers", "{1, 2}"],
  ["sweep dropout", "{0.1, 0.3}"],
  ["sweep learning_rate", "{1e-3, 5e-4}"],
];

const SYNTHETIC_HOLDOUT = [
  { label: "MAE", value: "29.17", unit: "veh/5min" },
  { label: "RMSE", value: "37.21", unit: "veh/5min" },
  { label: "MAPE", value: "30.52", unit: "%" },
  { label: "R²", value: "0.429", unit: "" },
];

const INFERENCE_BENCH = [
  {
    model: "XGBoost",
    batchMean: "3.48 ms",
    singleMean: "3.14 ms",
    throughput: "28,716 rows/s",
    artefact: "~1 MB",
  },
  {
    model: "LSTM default",
    batchMean: "1.30 ms",
    singleMean: "0.54 ms",
    throughput: "76,889 rows/s",
    artefact: "~0.4 MB",
  },
];

const EVIDENCE_LIMITS = [
  {
    title: "LSTM sweep results",
    status: "Not committed",
    detail:
      "The 12 configurations are encoded in scripts/sweep_lstm.py, but the full result export and winning checkpoint are absent. Only a two-trial smoke run is documented, and it is not suitable for ranking models.",
  },
  {
    title: "Forecast horizons",
    status: "+15 min only",
    detail:
      "The current model head emits one scalar at FORECAST_HORIZON=3. Multi-horizon +30/+60-minute evaluation was explicitly out of scope and is not reported here.",
  },
  {
    title: "Data and artefacts",
    status: "Regenerate locally",
    detail:
      "Raw data, processed splits, trained models, and generated reports are intentionally ignored. The scripts are committed; their outputs require the relevant inputs and must be regenerated.",
  },
];

const DECISIONS = [
  {
    when: "Sprint 1",
    decision: "XGBoost as the production backend",
    why: "It was already wired into /predict, uses a compact artefact, and avoids a PyTorch serving dependency.",
  },
  {
    when: "Sprint 2",
    decision: "Keep LSTM as a research pipeline",
    why: "Training and sweep code remain available, while full comparable accuracy results and a checkpoint still need regeneration.",
  },
  {
    when: "Sprint 2 wrap",
    decision: "/predict returns 503 in degraded mode",
    why: "The service stays healthy when no model is available, and clients receive an explicit recoverable state.",
  },
  {
    when: "Sprint 3",
    decision: "Expose per-approach observations to policies",
    why: "Prediction-aware policies can consume per-direction signals, while queue-only policies remain usable without the API.",
  },
];

function ConfigTable({ rows }: { rows: string[][] }) {
  return (
    <div className="mt-6 overflow-hidden rounded-2xl border border-white/10 bg-zinc-950/60">
      <table className="w-full text-left font-mono text-xs">
        <tbody>
          {rows.map(([key, value]) => (
            <tr key={key} className="border-b border-white/5 last:border-0">
              <td className="px-4 py-2 text-zinc-500">{key}</td>
              <td className="px-4 py-2 text-right text-zinc-200 tabular">{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ModelsTech() {
  return (
    <section id="models" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="Implemented pipelines and evidence"
          title={
            <>
              What is measured. <span className="text-zinc-500">What remains TBD.</span>
            </>
          }
          subtitle="Configuration and regeneration paths live in this repository. Numeric claims below are limited to the documented synthetic XGBoost evaluation and CPU latency run; missing artefacts are labelled rather than reconstructed."
        />

        <div className="mt-14 grid gap-6 lg:grid-cols-2">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-10%" }}
            transition={{ duration: 0.7 }}
            className="rounded-3xl border border-lime-400/20 bg-gradient-to-br from-lime-400/[0.08] via-transparent to-white/[0.02] p-7"
          >
            <Pill tone="accent" dot>
              Production
            </Pill>
            <h3 className="mt-4 font-mono text-3xl font-medium text-zinc-100">
              XGBoost configuration
            </h3>
            <p className="mt-2 text-sm text-zinc-400">
              Values mirror <code>src/utils/config.py</code>.
            </p>
            <ConfigTable rows={XGB_PARAMS} />
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-10%" }}
            transition={{ duration: 0.7, delay: 0.08 }}
            className="rounded-3xl border border-white/8 bg-gradient-to-br from-white/[0.03] to-white/[0.005] p-7"
          >
            <Pill tone="neutral">Research</Pill>
            <h3 className="mt-4 font-mono text-3xl font-medium text-zinc-100">
              LSTM defaults and sweep axes
            </h3>
            <p className="mt-2 text-sm text-zinc-400">
              The runner selects 12 configurations from the documented grid; full results are TBD.
            </p>
            <ConfigTable rows={LSTM_CONFIG} />
          </motion.div>
        </div>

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
                XGBoost synthetic holdout
              </div>
              <div className="mt-1 text-lg text-zinc-200">
                5,000-row generated series · chronological test n=998 · +15-minute target
              </div>
            </div>
            <Pill tone="warning">Not a real-D7 benchmark</Pill>
          </div>
          <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
            {SYNTHETIC_HOLDOUT.map((metric) => (
              <div
                key={metric.label}
                className="rounded-2xl border border-white/8 bg-white/[0.03] p-5"
              >
                <div className="text-[11px] uppercase tracking-[0.18em] text-zinc-500">
                  {metric.label}
                </div>
                <div className="mt-2 font-mono text-3xl tabular text-zinc-100">
                  {metric.value}
                  {metric.unit && (
                    <span className="ml-1 text-sm text-zinc-500">{metric.unit}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
          <p className="mt-5 text-xs leading-relaxed text-zinc-500">
            These Sprint 3 baseline values were produced from the generated sample with a
            chronological split. The source report is not committed and must be regenerated before
            reuse.
          </p>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.7 }}
          className="mt-10 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005]"
        >
          <div className="border-b border-white/5 px-7 py-5">
            <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">
              Documented CPU inference run
            </div>
            <div className="mt-1 text-lg text-zinc-200">
              Synthetic sample · 3 warm-ups + 20 timed iterations · 100-row batch
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead>
                <tr className="border-b border-white/5 text-[11px] uppercase tracking-[0.14em] text-zinc-500">
                  <th className="px-7 py-3 font-medium">Model</th>
                  <th className="px-4 py-3 text-right font-medium">Batch mean</th>
                  <th className="px-4 py-3 text-right font-medium">Single mean</th>
                  <th className="px-4 py-3 text-right font-medium">Throughput</th>
                  <th className="px-7 py-3 text-right font-medium">Artefact</th>
                </tr>
              </thead>
              <tbody className="font-mono tabular text-zinc-300">
                {INFERENCE_BENCH.map((row) => (
                  <tr key={row.model} className="border-b border-white/5 last:border-0">
                    <td className="px-7 py-3 text-zinc-200">{row.model}</td>
                    <td className="px-4 py-3 text-right">{row.batchMean}</td>
                    <td className="px-4 py-3 text-right">{row.singleMean}</td>
                    <td className="px-4 py-3 text-right">{row.throughput}</td>
                    <td className="px-7 py-3 text-right">{row.artefact}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-white/5 px-7 py-4 text-xs text-zinc-500">
            CPU timing is not an accuracy comparison and should be regenerated on the deployment
            hardware before capacity planning.
          </div>
        </motion.div>

        <div className="mt-10 grid gap-4 lg:grid-cols-3">
          {EVIDENCE_LIMITS.map((item) => (
            <div
              key={item.title}
              className="rounded-2xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-5"
            >
              <div className="flex items-start justify-between gap-3">
                <h3 className="font-mono text-sm text-zinc-100">{item.title}</h3>
                <Pill tone="warning">{item.status}</Pill>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-zinc-400">{item.detail}</p>
            </div>
          ))}
        </div>

        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.7 }}
          className="mt-14 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005]"
        >
          <div className="border-b border-white/5 px-7 py-5">
            <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">
              Decision log
            </div>
            <div className="mt-1 text-lg text-zinc-200">What the implemented evidence supports</div>
          </div>
          <div className="divide-y divide-white/5">
            {DECISIONS.map((item) => (
              <div
                key={item.when}
                className="flex flex-col gap-2 px-7 py-5 sm:flex-row sm:items-start sm:gap-6"
              >
                <div className="min-w-[140px] font-mono text-xs text-lime-300">
                  {item.when}
                </div>
                <div className="flex-1">
                  <div className="text-sm font-medium text-zinc-100">{item.decision}</div>
                  <div className="mt-1 text-xs leading-relaxed text-zinc-400">{item.why}</div>
                </div>
              </div>
            ))}
          </div>
        </motion.div>

        <p className="mt-10 max-w-3xl text-sm leading-relaxed text-zinc-500">
          Regeneration entry points are <code className="font-mono text-zinc-300">src/training</code>,{" "}
          <code className="font-mono text-zinc-300">scripts/sweep_lstm.py</code>, and{" "}
          <code className="font-mono text-zinc-300">scripts/benchmark_inference.py</code>. They
          require data and model artefacts that are deliberately not stored in Git.
        </p>
      </Container>
    </section>
  );
}
