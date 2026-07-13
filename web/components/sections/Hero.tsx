"use client";

import { motion } from "framer-motion";
import { ChevronDown } from "lucide-react";
import { AccentButton } from "@/components/ui/AccentButton";
import { Container } from "@/components/ui/Container";
import { IntersectionPreview } from "@/components/ui/IntersectionPreview";
import { Pill } from "@/components/ui/Pill";
import { useMode } from "@/lib/mode";

export function Hero() {
  const { mode } = useMode();
  const isTech = mode === "tech";

  return (
    <section id="top" className="relative isolate overflow-hidden pt-32 pb-16">
      <div
        aria-hidden
        className="absolute inset-0 -z-10 opacity-[0.08]"
        style={{
          backgroundImage:
            "linear-gradient(to right, #fafafa 1px, transparent 1px), linear-gradient(to bottom, #fafafa 1px, transparent 1px)",
          backgroundSize: "56px 56px",
          maskImage:
            "radial-gradient(ellipse 60% 50% at 50% 40%, black 30%, transparent 80%)",
        }}
      />

      <Container className="relative">
        <div className="grid items-center gap-12 lg:grid-cols-2 lg:gap-8">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
            className="relative z-10"
          >
            <Pill tone="accent" dot className="mb-6">
              {isTech ? "Sprint 3 · build log" : "UTS AI Studio · Autumn 2026"}
            </Pill>
            {isTech ? (
              <h1 className="text-balance text-5xl font-medium leading-[1.05] tracking-tight text-zinc-100 sm:text-6xl lg:text-7xl">
                Notebook{" "}
                <span className="block bg-gradient-to-r from-lime-200 via-lime-300 to-cyan-300 bg-clip-text text-transparent">
                  to production.
                </span>
              </h1>
            ) : (
              <h1 className="text-balance text-5xl font-medium leading-[1.05] tracking-tight text-zinc-100 sm:text-6xl lg:text-7xl">
                Predicting traffic.{" "}
                <span className="block bg-gradient-to-r from-lime-200 via-lime-300 to-cyan-300 bg-clip-text text-transparent">
                  Controlling signals.
                </span>
              </h1>
            )}
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-zinc-400 sm:text-xl">
              {isTech
                ? "36 Jira tickets across 3 sprints, with 139 tests passing. PeMS ingestion → XGBoost + LSTM training → FastAPI service → SUMO TraCI control loop → custom Next.js front end. Ticket references preserve the sprint history."
                : "An end-to-end ML system that forecasts urban traffic congestion 15 minutes ahead, then evaluates queue- and prediction-aware signal-control policies in a SUMO microsimulation."}
            </p>

            <div className="mt-9 flex flex-wrap items-center gap-3">
              <AccentButton href="#demo">{isTech ? "Jump to policy library" : "See the live demo"}</AccentButton>
              <AccentButton
                href={isTech ? "https://tupletrouble.atlassian.net" : "https://github.com/maa2002/traffic-signal-optimisation"}
                variant="ghost"
              >
                {isTech ? "Jira board" : "View on GitHub"}
              </AccentButton>
            </div>

            <div className="mt-12 grid max-w-md grid-cols-3 gap-6 text-zinc-300">
              {isTech ? (
                <>
                  <Stat label="Tickets" value="36" />
                  <Stat label="Passing" value="139" />
                  <Stat label="PRs" value="13" />
                </>
              ) : (
                <>
                  <Stat label="Synthetic MAE" value="29.17" />
                  <Stat label="Passing" value="139" />
                  <Stat label="Latency" value="3.48" suffix="ms" />
                </>
              )}
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 1, ease: [0.16, 1, 0.3, 1], delay: 0.2 }}
            className="relative"
          >
            <IntersectionPreview />
          </motion.div>
        </div>

        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 1.4, duration: 1 }}
          className="mt-20 flex flex-col items-center gap-2 text-xs uppercase tracking-[0.18em] text-zinc-500"
        >
          <span>Scroll</span>
          <motion.span
            animate={{ y: [0, 6, 0] }}
            transition={{ duration: 1.6, repeat: Infinity, ease: "easeInOut" }}
          >
            <ChevronDown className="size-4 text-zinc-500" />
          </motion.span>
        </motion.div>
      </Container>
    </section>
  );
}

function Stat({ label, value, suffix = "" }: { label: string; value: string; suffix?: string }) {
  return (
    <div>
      <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">{label}</div>
      <div className="mt-1 font-mono text-2xl tabular text-zinc-100">
        {value}
        <span className="text-zinc-500">{suffix}</span>
      </div>
    </div>
  );
}
