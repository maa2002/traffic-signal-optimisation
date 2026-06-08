"use client";

import { motion } from "framer-motion";
import { Container } from "@/components/ui/Container";
import { Pill } from "@/components/ui/Pill";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { useMode } from "@/lib/mode";
import PairedIntersections from "@/components/viz/PairedIntersections";

export function SmartLights() {
  const { mode } = useMode();
  const isTech = mode === "tech";

  return (
    <section id="demo" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow={isTech ? "Policy library" : "Closing the loop"}
          title={
            isTech ? (
              <>
                Six controllers. <span className="text-zinc-500">One scenario.</span>
              </>
            ) : (
              <>
                Smart traffic lights, <span className="text-zinc-500">live.</span>
              </>
            )
          }
          subtitle={
            isTech
              ? "All six adaptive-signal policies are pure-Python and share the SignalPolicy Protocol from simulation/control/policies/. The TraCI loop calls policy.decide(...) every DECISION_INTERVAL_S=60 seconds and translates the PolicyDecision into setPhase / setPhaseDuration."
              : "Two SUMO simulations run in lockstep against identical demand. Left: fixed-time signal plan. Right: the adaptive controller fed by the production XGBoost model. Real microsimulation, real signal-control loop, rendered live in WebGL via deck.gl."
          }
        />

        <motion.div
          initial={{ opacity: 0, y: 32 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.9, ease: [0.16, 1, 0.3, 1] }}
          className="mt-14 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-6 backdrop-blur-xl"
        >
          <PairedIntersections mode="live" />
        </motion.div>

        {isTech ? <PolicyLibrary /> : <StoryFooter />}
      </Container>
    </section>
  );
}

function StoryFooter() {
  return (
    <>
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, margin: "-10%" }}
        transition={{ duration: 0.7, delay: 0.2 }}
        className="mt-8 flex flex-wrap items-center justify-between gap-4 rounded-3xl border border-white/8 bg-white/[0.02] px-7 py-6 backdrop-blur-xl"
      >
        <div>
          <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Stack</div>
          <div className="mt-1 text-lg text-zinc-200">
            SUMO microsim → TraCI → FastAPI <code className="font-mono text-lime-300">/predict</code> → deck.gl
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Pill tone="info" dot>SUMO microsim</Pill>
          <Pill tone="accent" dot>TraCI control</Pill>
          <Pill tone="neutral">XGBoost @ 7b33898e</Pill>
        </div>
      </motion.div>
    </>
  );
}

const POLICIES = [
  {
    name: "FixedTimePolicy",
    tag: "baseline",
    one: "No control. SUMO's static program drives the lights.",
    rule: "decide() → keep, always.",
    args: "—",
  },
  {
    name: "NaivePredictPolicy",
    tag: "smart",
    one: "Extends green when summed prediction crosses a threshold.",
    rule: "if Σ predictions > 100 → extend by 10 s, else keep.",
    args: "threshold=100, extend_seconds=10",
  },
  {
    name: "MaxPressurePolicy",
    tag: "smart",
    one: "Varaiya 2013 — switch to phase with maximum (in − out) queue pressure.",
    rule: "argmax_p Σ (q_in[lane] − q_out[lane]) where lane ∈ phase_p",
    args: "alpha=0.5, min_green_s=6, switch_seconds=8",
  },
  {
    name: "ProportionalPolicy",
    tag: "smart",
    one: "Splits cycle proportional to predicted demand per phase.",
    rule: "green_p = clip(cycle * pred_p / Σ pred, min, max)",
    args: "cycle_length_s=60, min_green_s=8, max_green_s=40",
  },
  {
    name: "PredictiveMaxPressurePolicy",
    tag: "smart",
    one: "Blends current queue with prediction-horizon demand.",
    rule: "pressure = α · queue_now + (1 − α) · pred_demand",
    args: "alpha=0.4, min_green_s=6, prediction_floor=5.0",
  },
  {
    name: "SOTLPolicy",
    tag: "smart",
    one: "Gershenson 2005 — accumulator-based switch trigger.",
    rule: "counter_p += Σ halted_off; if counter > θ and t > min_green → switch",
    args: "theta=60, min_green_s=8, switch_seconds=10",
  },
];

function PolicyLibrary() {
  return (
    <>
      <motion.div
        initial={{ opacity: 0, y: 24 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, margin: "-10%" }}
        transition={{ duration: 0.7 }}
        className="mt-10 grid gap-4 lg:grid-cols-2"
      >
        {POLICIES.map((p) => (
          <div
            key={p.name}
            className={`relative overflow-hidden rounded-2xl border p-5 ${
              p.tag === "baseline"
                ? "border-white/8 bg-white/[0.02]"
                : "border-lime-400/15 bg-gradient-to-br from-lime-400/[0.04] via-transparent to-white/[0.02]"
            }`}
          >
            <div className="flex items-baseline justify-between gap-3">
              <h4 className="font-mono text-sm text-zinc-100">{p.name}</h4>
              <Pill tone={p.tag === "baseline" ? "neutral" : "accent"} dot={p.tag !== "baseline"}>
                {p.tag}
              </Pill>
            </div>
            <p className="mt-3 text-sm text-zinc-300">{p.one}</p>
            <div className="mt-4 rounded-xl bg-zinc-950/60 px-4 py-3 font-mono text-[11px] leading-relaxed text-zinc-300">
              {p.rule}
            </div>
            <div className="mt-3 text-[11px] text-zinc-500">
              <span className="text-zinc-400">defaults: </span>
              <code className="font-mono">{p.args}</code>
            </div>
          </div>
        ))}
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 16 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, margin: "-10%" }}
        transition={{ duration: 0.7, delay: 0.1 }}
        className="mt-8 rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-7"
      >
        <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Wire contract</div>
        <p className="mt-3 max-w-3xl text-sm leading-relaxed text-zinc-300">
          <code className="font-mono text-zinc-100">policy.decide(*, tls_id, current_phase, phase_elapsed_s, predictions, queues, flows)</code>
          {" "}returns a <code className="font-mono text-zinc-100">PolicyDecision(action ∈ {"{"}keep, switch, extend{"}"}, target_phase, extend_seconds)</code>. Pure logic — no SUMO / TraCI imports under policies/. 28 unit tests in tests/test_policies.py.
        </p>
      </motion.div>
    </>
  );
}
