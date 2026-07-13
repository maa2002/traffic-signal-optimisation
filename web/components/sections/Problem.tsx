"use client";

import { motion } from "framer-motion";
import { Container } from "@/components/ui/Container";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { useMode } from "@/lib/mode";

export function Problem() {
  const { mode } = useMode();
  if (mode === "tech") return <ProblemTech />;
  return <ProblemStory />;
}

function ProblemStory() {
  return (
    <section id="problem" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="The problem"
          title={
            <>
              Fixed timing plans <span className="text-zinc-500">can&apos;t</span> keep up.
            </>
          }
          subtitle="Most signals in Australian cities still follow long-run averages tuned years ago. Real demand shifts minute-to-minute — incidents, weather, events. The cost is concrete."
        />

        <div className="mt-16 grid gap-10 lg:grid-cols-[1.1fr_1fr] lg:gap-16">
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true, margin: "-20%" }}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
          >
            <div className="relative rounded-3xl border border-white/8 bg-gradient-to-br from-white/[0.04] via-transparent to-lime-400/[0.04] p-10 lg:p-14">
              <div className="text-xs font-medium uppercase tracking-[0.18em] text-lime-300">
                Annual cost to Australia
              </div>
              <div className="mt-4 flex items-baseline gap-2">
                <span className="font-mono text-7xl font-medium tabular leading-none text-zinc-100 sm:text-8xl">
                  $19
                </span>
                <span className="font-mono text-5xl tabular text-zinc-400 sm:text-6xl">B</span>
              </div>
              <div className="mt-6 text-sm text-zinc-500">
                Infrastructure Australia (2019) — urban transport crowding & congestion. Roughly
                $36,000 every minute, lost to fuel, time, and emissions.
              </div>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, x: 20 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true, margin: "-20%" }}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1], delay: 0.1 }}
            className="flex flex-col justify-center gap-8 text-zinc-300"
          >
            <div>
              <div className="text-xs font-medium uppercase tracking-[0.18em] text-zinc-500">
                What we have
              </div>
              <p className="mt-3 text-lg leading-relaxed text-zinc-300">
                Modern road networks generate dense, high-resolution sensor data. The supply
                of signal exists. The pipelines to use it don&apos;t.
              </p>
            </div>
            <div>
              <div className="text-xs font-medium uppercase tracking-[0.18em] text-zinc-500">
                What we built
              </div>
              <p className="mt-3 text-lg leading-relaxed text-zinc-300">
                A prototype ML pipeline that ingests sensor data, forecasts congestion 15
                minutes ahead with XGBoost, and can expose predictions to selected SUMO signal
                policies.
              </p>
            </div>
          </motion.div>
        </div>
      </Container>
    </section>
  );
}

const LITERATURE = [
  {
    cite: "Varaiya, 2013",
    paper: "Max pressure control of a network of signalized intersections",
    venue: "Transportation Research Part C",
    use: "Backbone of MaxPressurePolicy. Pressure = queue_in − queue_out per phase.",
  },
  {
    cite: "Gershenson, 2005",
    paper: "Self-organizing traffic lights",
    venue: "Complex Systems",
    use: "Counter-based switch trigger underlying SOTLPolicy.",
  },
  {
    cite: "Webster, 1958",
    paper: "Traffic signal settings",
    venue: "Road Research Tech Paper 39",
    use: "Cycle-length intuition behind ProportionalPolicy splits.",
  },
  {
    cite: "Chen & Guestrin, 2016",
    paper: "XGBoost: A scalable tree boosting system",
    venue: "KDD",
    use: "Production model — DMatrix + xgboost-cpu.",
  },
];

function ProblemTech() {
  return (
    <section id="problem" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow="Problem framing"
          title={
            <>
              Adaptive control <span className="text-zinc-500">meets</span> 15-minute forecasts.
            </>
          }
          subtitle="The thesis: per-approach predictions, fed into a classical signal-control policy at a sub-cycle decision tick, may improve on fixed timing under asymmetric demand. The current SUMO scenario uses configured synthetic flows."
        />

        <div className="mt-14 grid gap-6 lg:grid-cols-2">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-15%" }}
            transition={{ duration: 0.7 }}
            className="rounded-3xl border border-white/8 bg-gradient-to-br from-white/[0.04] via-transparent to-lime-400/[0.04] p-8"
          >
            <div className="text-xs uppercase tracking-[0.18em] text-lime-300">
              Hypothesis
            </div>
            <p className="mt-4 text-lg leading-relaxed text-zinc-200">
              <span className="text-zinc-500">H1.</span> A controller that allocates green
              time proportional to <em>predicted</em> per-approach flow (15-min horizon)
              reduces mean queue length vs fixed-time signal plans under asymmetric demand,
              measured on SUMO microsimulation with configured synthetic demand profiles.
            </p>
            <p className="mt-4 text-base leading-relaxed text-zinc-400">
              Falsifiable: a 1-hour rush-hour scenario with N–S dominant demand should show
              ≥ 10 % queue reduction at p &lt; 0.05 across 30 seeded runs.
            </p>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-15%" }}
            transition={{ duration: 0.7, delay: 0.1 }}
            className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-8"
          >
            <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">
              Honest finding
            </div>
            <p className="mt-4 text-lg leading-relaxed text-zinc-200">
              On the single synthetic symmetric rush-hour scenario we shipped, MaxPressure and
              Predictive-MaxPressure recorded mean queues close to fixed timing. The naive
              &ldquo;extend green when total predicted flow &gt; 100&rdquo; heuristic recorded an
              8.4 % lower mean queue for seed 42.
            </p>
            <p className="mt-4 text-base leading-relaxed text-zinc-400">
              Why: symmetric demand kills the pressure differential. Whether the smart policies
              improve asymmetric scenarios still requires multi-seed validation.
            </p>
          </motion.div>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-15%" }}
          transition={{ duration: 0.7 }}
          className="mt-10 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005]"
        >
          <div className="border-b border-white/5 px-7 py-4">
            <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">
              Background reading
            </div>
            <div className="mt-1 text-lg text-zinc-200">Literature anchoring each policy</div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-left text-sm">
              <thead>
                <tr className="border-b border-white/5 text-[11px] uppercase tracking-[0.14em] text-zinc-500">
                  <th className="px-7 py-3 font-medium">Citation</th>
                  <th className="px-4 py-3 font-medium">Paper</th>
                  <th className="px-4 py-3 font-medium">Venue</th>
                  <th className="px-7 py-3 font-medium">Used for</th>
                </tr>
              </thead>
              <tbody className="text-zinc-300">
                {LITERATURE.map((l) => (
                  <tr key={l.cite} className="border-b border-white/5 last:border-0">
                    <td className="px-7 py-4 font-mono text-zinc-200">{l.cite}</td>
                    <td className="px-4 py-4">{l.paper}</td>
                    <td className="px-4 py-4 text-zinc-500">{l.venue}</td>
                    <td className="px-7 py-4 text-zinc-400">{l.use}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </motion.div>
      </Container>
    </section>
  );
}
