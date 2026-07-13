"use client";

import { motion } from "framer-motion";
import { Container } from "@/components/ui/Container";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { useMode } from "@/lib/mode";

export function Data() {
  const { mode } = useMode();
  if (mode === "tech") return <DataTech />;
  return <DataStory />;
}

const FEATURES = [
  { label: "Lag features", value: "5 / 10 / 15 / 30 / 60 min", tone: "lime" },
  { label: "Rolling stats", value: "mean & std at 30 / 60 / 120 min", tone: "lime" },
  { label: "Temporal features", value: "hour / day / month / weekend / rush", tone: "cyan" },
  { label: "Split discipline", value: "70 / 10 / 20, chronological", tone: "cyan" },
];

function DataStory() {
  return (
    <section id="data" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="The data"
          title={
            <>
              From records{" "}
              <span className="bg-gradient-to-r from-lime-200 to-cyan-300 bg-clip-text text-transparent">
                to features.
              </span>
            </>
          }
          subtitle="The loaders support Caltrans PeMS District 7 and PEMS04 inputs, with a generated sample for local fallback. Five-minute flow, occupancy, and speed records become temporal, lag, and rolling features."
        />

        <div className="mt-16 grid gap-8 lg:grid-cols-[1.6fr_1fr]">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-15%" }}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
            className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-7"
          >
            <div className="flex items-center justify-between">
              <div>
                <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">
                  Illustrative synthetic · 24h flow trace
                </div>
                <div className="mt-1 text-lg text-zinc-200">Generated rush-hour pattern</div>
              </div>
            </div>

            <svg viewBox="0 0 600 220" className="mt-8 w-full" preserveAspectRatio="none">
              <defs>
                <linearGradient id="area-flow" x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0" stopColor="#a3e635" stopOpacity="0.4" />
                  <stop offset="1" stopColor="#a3e635" stopOpacity="0" />
                </linearGradient>
              </defs>
              <rect x="175" y="0" width="50" height="220" fill="#a3e635" opacity="0.05" />
              <rect x="400" y="0" width="55" height="220" fill="#a3e635" opacity="0.05" />
              <path
                d="M0,180 C40,180 60,170 90,165 C120,160 140,140 160,110 C180,80 200,40 220,40 C240,40 250,60 280,90 C310,120 340,130 380,120 C420,110 440,80 460,55 C475,40 490,40 500,45 C520,55 540,90 570,140 C580,160 590,180 600,185 L600,220 L0,220 Z"
                fill="url(#area-flow)"
              />
              <path
                d="M0,180 C40,180 60,170 90,165 C120,160 140,140 160,110 C180,80 200,40 220,40 C240,40 250,60 280,90 C310,120 340,130 380,120 C420,110 440,80 460,55 C475,40 490,40 500,45 C520,55 540,90 570,140 C580,160 590,180 600,185"
                fill="none"
                stroke="#a3e635"
                strokeWidth="2"
              />
              {["00", "06", "12", "18", "24"].map((hour, index) => (
                <text
                  key={hour}
                  x={index * 150}
                  y="215"
                  fontSize="10"
                  fill="#71717a"
                  fontFamily="ui-monospace"
                  textAnchor={index === 0 ? "start" : index === 4 ? "end" : "middle"}
                >
                  {hour}:00
                </text>
              ))}
            </svg>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-15%" }}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1], delay: 0.1 }}
            className="grid gap-3"
          >
            {FEATURES.map((feature) => (
              <div
                key={feature.label}
                className="rounded-2xl border border-white/8 bg-white/[0.03] px-5 py-4"
              >
                <div className="text-[11px] uppercase tracking-[0.18em] text-zinc-500">
                  {feature.label}
                </div>
                <div
                  className={`mt-1 font-mono text-sm tabular ${
                    feature.tone === "lime" ? "text-lime-300" : "text-cyan-300"
                  }`}
                >
                  {feature.value}
                </div>
              </div>
            ))}
          </motion.div>
        </div>
      </Container>
    </section>
  );
}

const PIPELINE_TILES = [
  { label: "Input modes", value: "D7 / PEMS04 / synthetic", note: "runtime selection" },
  { label: "Committed data", value: "None", note: "datasets are ignored" },
  { label: "Sample rate", value: "5 min", note: "traffic aggregate" },
  { label: "Local sample", value: "5,000 rows", note: "generated from 2024-01-01" },
  { label: "Split", value: "70 / 10 / 20", note: "chronological" },
  { label: "Forecast", value: "+15 min", note: "3 time steps" },
  { label: "Lag steps", value: "1 / 2 / 3 / 6 / 12", note: "5-minute units" },
  { label: "Rolling windows", value: "6 / 12 / 24", note: "30 / 60 / 120 min" },
];

const FEATURE_CODE = `# src/data/feature_engineering.py — sketch

def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    df["hour"] = df.index.hour
    df["day_of_week"] = df.index.dayofweek
    df["month"] = df.index.month
    df["is_weekend"] = (df.index.dayofweek >= 5).astype(int)
    for col in ("speed", "flow", "occupancy"):
        for lag in (1, 2, 3, 6, 12):
            df[f"{col}_lag_{lag}"] = df[col].shift(lag)
        for window in (6, 12, 24):
            roll = df[col].rolling(window, min_periods=1)
            df[f"{col}_roll_mean_{window}"] = roll.mean()
            df[f"{col}_roll_std_{window}"] = roll.std(ddof=0).fillna(0)
    return df.dropna()
`;

function DataTech() {
  return (
    <section id="data" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="Supported data pipeline"
          title={
            <>
              Traffic records{" "}
              <span className="bg-gradient-to-r from-lime-200 to-cyan-300 bg-clip-text text-transparent">
                to engineered features.
              </span>
            </>
          }
          subtitle="Chronological splitting and feature transformations live in source and are covered by tests. Raw datasets, processed splits, and generated artefacts are intentionally not committed."
        />

        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-15%" }}
          transition={{ duration: 0.7 }}
          className="mt-12 grid grid-cols-2 gap-3 sm:grid-cols-4"
        >
          {PIPELINE_TILES.map((tile) => (
            <div
              key={tile.label}
              className="rounded-2xl border border-white/8 bg-white/[0.03] p-5"
            >
              <div className="text-[11px] uppercase tracking-[0.16em] text-zinc-500">
                {tile.label}
              </div>
              <div className="mt-2 font-mono text-lg tabular text-zinc-100">{tile.value}</div>
              <div className="mt-1 text-xs text-zinc-500">{tile.note}</div>
            </div>
          ))}
        </motion.div>

        <div className="mt-10 grid gap-6 lg:grid-cols-2">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-15%" }}
            transition={{ duration: 0.7, delay: 0.05 }}
            className="overflow-hidden rounded-3xl border border-white/8 bg-zinc-950/60"
          >
            <div className="flex items-center justify-between border-b border-white/5 px-5 py-3">
              <span className="font-mono text-xs text-zinc-500">
                src/data/feature_engineering.py
              </span>
              <span className="rounded-full bg-lime-400/10 px-2 py-0.5 font-mono text-[10px] tracking-wider text-lime-300">
                COMMITTED · main
              </span>
            </div>
            <pre className="overflow-x-auto px-5 py-4 font-mono text-[12px] leading-relaxed text-zinc-300">
              <code>{FEATURE_CODE}</code>
            </pre>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-15%" }}
            transition={{ duration: 0.7, delay: 0.1 }}
            className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-7"
          >
            <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">
              D7 ingestion CLI
            </div>
            <div className="mt-3 rounded-xl bg-zinc-950/80 px-4 py-3 font-mono text-xs text-zinc-300">
              <span className="text-zinc-500">$ </span>python scripts/download_pems_d7.py \
              <br />
              <span className="ml-4">--station 717045 \</span>
              <br />
              <span className="ml-4">--months 2024-01,2024-02,2024-03 \</span>
              <br />
              <span className="ml-4">
                --out data/raw/pems_d7_202401_202403.parquet
              </span>
            </div>
            <div className="mt-6 text-xs uppercase tracking-[0.18em] text-zinc-500">
              Data contract
            </div>
            <ul className="mt-3 space-y-2 text-sm text-zinc-300">
              <li className="flex items-start gap-2">
                <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
                <span>Chronological 70 / 10 / 20 slices; no sample shuffling</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
                <span>
                  D7 sparse cells are time-interpolated, then flow, speed, and occupancy are
                  clamped to valid lower bounds
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
                <span>
                  Data, model, and report outputs are ignored; committed scripts provide their
                  regeneration paths
                </span>
              </li>
            </ul>
          </motion.div>
        </div>
      </Container>
    </section>
  );
}
