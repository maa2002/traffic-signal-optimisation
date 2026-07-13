"use client";

import { motion } from "framer-motion";
import { Github } from "lucide-react";
import { Container } from "@/components/ui/Container";
import { Pill } from "@/components/ui/Pill";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { useMode } from "@/lib/mode";

const MEMBERS = [
  {
    name: "Marinto Richee James",
    role: "ML & Data Lead",
    bullets: [
      "PeMS ingestion + feature engineering",
      "XGBoost / LSTM training + ClearML",
      "Adaptive signal policies (MaxPressure, SOTL)",
    ],
    initials: "MJ",
  },
  {
    name: "Muhammad Abdullah Aamir",
    role: "MLOps & Infrastructure Lead",
    bullets: [
      "CI, Docker + production Compose",
      "Locust load testing + monitoring operations",
      "SUMO integration + /ws/sim backend",
    ],
    initials: "MA",
  },
  {
    name: "Rithviknath Gali",
    role: "Integration & Monitoring Lead",
    bullets: [
      "FastAPI prediction service + Pydantic",
      "Evidently, E2E tests + API documentation",
      "Streamlit dashboard + Sprint 3 scrum master",
    ],
    initials: "RG",
  },
];

const STACK = [
  "Python 3.11", "FastAPI 0.110", "Pydantic v2", "XGBoost 2.0", "PyTorch 2.2", "ClearML",
  "Evidently", "SUMO 1.20", "TraCI", "Docker", "Next.js 16", "React 19", "Tailwind v4",
  "deck.gl 9", "framer-motion", "ruff", "pytest", "GitHub Actions",
];

export function Team() {
  const { mode } = useMode();
  if (mode === "tech") return <TeamTech />;
  return <TeamStory />;
}

function TeamStory() {
  return (
    <section id="team" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="The team"
          title="Three streams. One repo."
          subtitle="42174 AI Studio — UTS Autumn 2026. Tutor: Ziyi Zhao."
        />

        <div className="mt-14 grid gap-5 lg:grid-cols-3">
          {MEMBERS.map((m, i) => (
            <motion.div
              key={m.name}
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-10%" }}
              transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1], delay: i * 0.08 }}
              className="group relative overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-7 transition-all hover:border-lime-400/20"
            >
              <div className="flex items-center gap-4">
                <div className="flex size-14 items-center justify-center rounded-2xl bg-gradient-to-br from-lime-400 to-lime-600 font-mono text-lg font-semibold text-zinc-950">
                  {m.initials}
                </div>
                <div>
                  <div className="font-medium text-zinc-100">{m.name}</div>
                  <div className="mt-0.5 text-xs uppercase tracking-[0.14em] text-zinc-500">{m.role}</div>
                </div>
              </div>
              <ul className="mt-6 space-y-2">
                {m.bullets.map((b) => (
                  <li key={b} className="flex items-start gap-2 text-sm leading-relaxed text-zinc-400">
                    <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
                    <span>{b}</span>
                  </li>
                ))}
              </ul>
            </motion.div>
          ))}
        </div>

        <motion.div
          initial={{ opacity: 0 }}
          whileInView={{ opacity: 1 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8 }}
          className="mt-16 rounded-3xl border border-white/8 bg-white/[0.02] px-7 py-8 backdrop-blur-xl"
        >
          <div className="flex flex-wrap items-center justify-between gap-6">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Built with</div>
              <div className="mt-3 flex flex-wrap gap-2">
                {STACK.slice(0, 12).map((s) => (
                  <span key={s} className="rounded-full border border-white/8 bg-white/[0.03] px-3 py-1 font-mono text-xs text-zinc-300">
                    {s}
                  </span>
                ))}
              </div>
            </div>
            <a
              href="https://github.com/maa2002/traffic-signal-optimisation"
              target="_blank"
              rel="noopener noreferrer"
              className="group inline-flex items-center gap-3 rounded-full border border-white/10 bg-white/5 px-5 py-2.5 text-sm font-medium text-zinc-100 transition-all hover:border-lime-400/30 hover:bg-white/10"
            >
              <Github className="size-4" />
              <span>traffic-signal-optimisation on GitHub</span>
            </a>
          </div>
        </motion.div>

        <div className="mt-16 border-t border-white/5 pt-8 text-center text-xs text-zinc-600">
          © 2026 Tuple Trouble · UTS 42174 AI Studio · Built in Sprint 3
        </div>
      </Container>
    </section>
  );
}

const SPRINTS = [
  {
    n: 1,
    range: "9 – 29 Mar 2026",
    goal: "Foundations",
    tickets: 9,
    shipped: [
      "PeMS D7 ingestion + feature pipeline",
      "Feature-engineering pipeline",
      "XGBoost baseline training pipeline",
      "ClearML experiment hooks",
      "GitHub Actions CI scaffold",
      "EDA notebook + .ruff config",
    ],
    lesson: "shuffle=False as a hard rule — caught a leak in notebook 01_eda.ipynb mid-sprint.",
  },
  {
    n: 2,
    range: "30 Mar – 26 Apr 2026",
    goal: "Production stack",
    tickets: 6,
    shipped: [
      "LSTM model + sweep runner",
      "FastAPI service + Pydantic v2 schemas",
      "Multi-stage Docker image",
      "Evidently AI drift detection",
      "/predict graceful degradation (HTTP 503)",
      "Smoke test in CI: build → /health → /predict",
    ],
    lesson: "matplotlib.use('Agg') at training cleanup fixed ClearML aborts; degraded-mode 503 was the smallest change with the largest payoff.",
  },
  {
    n: 3,
    range: "27 Apr – 23 May 2026",
    goal: "Hardening + SUMO + smart lights + UI",
    tickets: 21,
    shipped: [
      "docker-compose.prod.yml + healthchecks",
      "Locust load harness",
      "End-to-end pytest in CI (118 tests at sprint close)",
      "SUMO scenario + TraCI control loop",
      "6 signal-control modes (TT-70, TT-74)",
      "/ws/sim WebSocket streaming",
      "Custom Next.js narrative site (replaced Streamlit)",
    ],
    lesson: "Two test failures caught real bugs late; one parameter-name mismatch (time_in_phase vs phase_elapsed_s) caused the smart policies to silently fall back to fixed-time for two days.",
  },
];

function TeamTech() {
  return (
    <section id="team" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="Sprint cadence"
          title="Three sprints. 36 tickets. One repo."
          subtitle="Ticket references and the retrospective preserve the sprint history; all original team members remain credited."
        />

        <div className="mt-14 grid gap-6 lg:grid-cols-3">
          {SPRINTS.map((s, i) => (
            <motion.div
              key={s.n}
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-10%" }}
              transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1], delay: i * 0.08 }}
              className="relative overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-7"
            >
              <div className="flex items-center justify-between">
                <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Sprint {s.n}</div>
                <Pill tone="accent" dot>{s.tickets} tickets</Pill>
              </div>
              <div className="mt-3 font-mono text-xs text-zinc-500">{s.range}</div>
              <h4 className="mt-2 text-2xl font-medium tracking-tight text-zinc-100">{s.goal}</h4>
              <ul className="mt-5 space-y-1.5">
                {s.shipped.map((it) => (
                  <li key={it} className="flex items-start gap-2 text-xs leading-relaxed text-zinc-400">
                    <span className="mt-1 size-1 rounded-full bg-lime-400" />
                    <span>{it}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-5 rounded-xl border border-white/5 bg-white/[0.02] p-3">
                <div className="text-[10px] uppercase tracking-[0.18em] text-zinc-500">Lesson</div>
                <p className="mt-1 text-xs leading-relaxed text-zinc-300">{s.lesson}</p>
              </div>
            </motion.div>
          ))}
        </div>

        <motion.div
          initial={{ opacity: 0 }}
          whileInView={{ opacity: 1 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8 }}
          className="mt-12 rounded-3xl border border-white/8 bg-white/[0.02] p-7 backdrop-blur-xl"
        >
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Full stack</div>
              <div className="mt-3 flex flex-wrap gap-2">
                {STACK.map((s) => (
                  <span key={s} className="rounded-full border border-white/8 bg-white/[0.03] px-3 py-1 font-mono text-xs text-zinc-300">
                    {s}
                  </span>
                ))}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <a
                href="https://github.com/maa2002/traffic-signal-optimisation"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-4 py-2 text-sm text-zinc-100 transition-all hover:border-lime-400/30"
              >
                <Github className="size-4" />
                <span>GitHub</span>
              </a>
              <a
                href="https://tupletrouble.atlassian.net"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-4 py-2 text-sm text-zinc-100 transition-all hover:border-lime-400/30"
              >
                <span>Jira</span>
              </a>
            </div>
          </div>
        </motion.div>

        <div className="mt-12 grid gap-3 sm:grid-cols-3">
          <KV label="Repo" value="traffic-signal-optimisation" />
          <KV label="Default branch" value="main" />
          <KV label="License" value="MIT" />
          <KV label="Subject" value="UTS 42174 AI Studio" />
          <KV label="Session" value="Autumn 2026" />
          <KV label="Tutor" value="Ziyi Zhao" />
        </div>

        <div className="mt-16 border-t border-white/5 pt-8 text-center text-xs text-zinc-600">
          © 2026 Tuple Trouble · portfolio copy · CI configured for main
        </div>
      </Container>
    </section>
  );
}

function KV({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-white/8 bg-white/[0.03] px-5 py-4">
      <div className="text-[11px] uppercase tracking-[0.18em] text-zinc-500">{label}</div>
      <div className="mt-1 font-mono text-sm text-zinc-200">{value}</div>
    </div>
  );
}
