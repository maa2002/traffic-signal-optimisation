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
  { label: "Lag features", value: "5 / 15 / 30 / 60 min", tone: "lime" },
  { label: "Rolling stats", value: "mean & std at 15 / 30 min", tone: "lime" },
  { label: "Cyclical time", value: "sin / cos hour & weekday", tone: "cyan" },
  { label: "Split discipline", value: "shuffle = False, strictly temporal", tone: "cyan" },
];

function DataStory() {
  return (
    <section id="data" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="The data"
          title={
            <>
              From sensors{" "}
              <span className="bg-gradient-to-r from-lime-200 to-cyan-300 bg-clip-text text-transparent">
                to features.
              </span>
            </>
          }
          subtitle="Caltrans PeMS, District 7 (Los Angeles). Five-minute aggregates from loop detectors. Flow, occupancy, speed. Then engineered into the lag, rolling, and cyclical signals every congestion forecaster needs."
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
                  Station 717045 · 24h flow trace
                </div>
                <div className="mt-1 text-lg text-zinc-200">Two clear rush-hour peaks</div>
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
              {["00", "06", "12", "18", "24"].map((h, i) => (
                <text
                  key={h}
                  x={i * 150}
                  y="215"
                  fontSize="10"
                  fill="#71717a"
                  fontFamily="ui-monospace"
                  textAnchor={i === 0 ? "start" : i === 4 ? "end" : "middle"}
                >
                  {h}:00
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
            {FEATURES.map((f) => (
              <div key={f.label} className="rounded-2xl border border-white/8 bg-white/[0.03] px-5 py-4">
                <div className="text-[11px] uppercase tracking-[0.18em] text-zinc-500">{f.label}</div>
                <div className={`mt-1 font-mono text-sm tabular ${f.tone === "lime" ? "text-lime-300" : "text-cyan-300"}`}>
                  {f.value}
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
  { label: "Source", value: "Caltrans PeMS Clearinghouse", note: "D7 · LA inland" },
  { label: "Stations", value: "≈ 50", note: "SR-110 corridor subset" },
  { label: "Sample rate", value: "5 min", note: "loop-detector aggregate" },
  { label: "Train window", value: "2022-01 → 06", note: "6 months" },
  { label: "Holdout", value: "2022-07 → 09", note: "3 months, untouched" },
  { label: "Raw size", value: "≈ 1.2 GB", note: "parquet, gzip" },
  { label: "Engineered cols", value: "40", note: "per /health" },
  { label: "Versioning", value: "DVC + GDrive", note: "data/.dvc tracked" },
];

const FEATURE_CODE = `# src/data/feature_engineering.py — sketch

def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_index()
    for k in (5, 15, 30, 60):                         # lag minutes
        df[f"lag_{k}"] = df["flow"].shift(k // 5)
    for w in (3, 6):                                  # rolling windows
        df[f"roll_mean_{w*5}"] = df["flow"].rolling(w).mean()
        df[f"roll_std_{w*5}"]  = df["flow"].rolling(w).std()
    h = df.index.hour + df.index.minute / 60
    df["hour_sin"], df["hour_cos"] = np.sin(2 * np.pi * h / 24), np.cos(2 * np.pi * h / 24)
    dow = df.index.dayofweek
    df["dow_sin"], df["dow_cos"] = np.sin(2 * np.pi * dow / 7), np.cos(2 * np.pi * dow / 7)
    return df.dropna()                                # drop bootstrap rows
`;

function DataTech() {
  return (
    <section id="data" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="PeMS D7 pipeline"
          title={
            <>
              Raw loop detectors{" "}
              <span className="bg-gradient-to-r from-lime-200 to-cyan-300 bg-clip-text text-transparent">
                to 40-feature vectors.
              </span>
            </>
          }
          subtitle="Chronological split, no leakage, version-controlled. Every transformation lives in src/data/feature_engineering.py and is exercised by tests/test_feature_engineering.py."
        />

        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-15%" }}
          transition={{ duration: 0.7 }}
          className="mt-12 grid grid-cols-2 gap-3 sm:grid-cols-4"
        >
          {PIPELINE_TILES.map((t) => (
            <div key={t.label} className="rounded-2xl border border-white/8 bg-white/[0.03] p-5">
              <div className="text-[11px] uppercase tracking-[0.16em] text-zinc-500">{t.label}</div>
              <div className="mt-2 font-mono text-lg tabular text-zinc-100">{t.value}</div>
              <div className="mt-1 text-xs text-zinc-500">{t.note}</div>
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
              <span className="font-mono text-xs text-zinc-500">src/data/feature_engineering.py</span>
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
              Ingestion CLI
            </div>
            <div className="mt-3 rounded-xl bg-zinc-950/80 px-4 py-3 font-mono text-xs text-zinc-300">
              <span className="text-zinc-500">$ </span>python scripts/download_pems_d7.py \
              <br />
              <span className="ml-4">--start 2022-01-01 --end 2022-09-30 \</span>
              <br />
              <span className="ml-4">--corridor sr-110 --out data/raw/</span>
            </div>
            <div className="mt-6 text-xs uppercase tracking-[0.18em] text-zinc-500">
              Split contract
            </div>
            <ul className="mt-3 space-y-2 text-sm text-zinc-300">
              <li className="flex items-start gap-2">
                <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
                <span>
                  <code className="font-mono text-zinc-100">shuffle=False</code> on every
                  loader (
                  <code className="font-mono text-zinc-400">src/utils/config.py</code>)
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
                <span>Train / val / holdout partitioned by date, never sample-level</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
                <span>
                  Missing-data fill: forward-fill ≤ 4 samples (= 20 min), else drop the
                  window
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
                <span>
                  DVC remote → Google Drive shared folder, hashed under{" "}
                  <code className="font-mono text-zinc-400">.dvc/cache</code>
                </span>
              </li>
            </ul>
          </motion.div>
        </div>
      </Container>
    </section>
  );
}
