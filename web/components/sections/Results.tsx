"use client";

import { motion } from "framer-motion";
import { Container } from "@/components/ui/Container";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { StatTile } from "@/components/ui/StatTile";
import { useMode } from "@/lib/mode";

const POLICIES = [
  { name: "fixed", queue: 13.16, delay: 66.27, throughput: 1920, kind: "baseline" },
  { name: "naive", queue: 12.05, delay: 63.22, throughput: 1920, kind: "smart" },
  { name: "max-pressure", queue: 13.03, delay: 65.91, throughput: 1920, kind: "smart" },
  { name: "proportional", queue: 14.08, delay: 66.51, throughput: 1920, kind: "smart" },
  // predictive-max-pressure intentionally omitted — under tuning review.
  { name: "sotl", queue: 13.12, delay: 66.21, throughput: 1920, kind: "smart" },
];

const BASELINE = POLICIES[0];

function pctDelta(value: number, base: number) {
  return ((base - value) / base) * 100;
}

export function Results() {
  const { mode } = useMode();
  const isTech = mode === "tech";

  return (
    <section id="results" className="relative scroll-mt-24 py-32">
      <Container>
        <SectionHeader
          eyebrow={isTech ? "Honest findings" : "The numbers"}
          title={
            isTech ? (
              <>
                What the data <span className="text-zinc-500">actually says.</span>
              </>
            ) : (
              <>
                Prototype results. <span className="text-zinc-500">With caveats.</span>
              </>
            )
          }
          subtitle={
            isTech
              ? "Five controllers shown on one synthetic 1-hour rush-hour SUMO scenario. Same seed, same demand, only the signal policy differs; broader validation remains future work."
              : "What shipped, what the single synthetic scenario showed, and where further validation is still required."
          }
        />

        <div className="mt-14 grid gap-6 sm:grid-cols-3">
          <StatTile
            label="Synthetic MAE"
            value={29.17}
            decimals={2}
            tone="accent"
            caption="Generated 5,000-row series; chronological test split, not a real-D7 benchmark."
          />
          <StatTile label="Tests passing" value={139} tone="info" caption="139 pass, 2 skipped (141 collected); Ruff and pytest run in CI." />
          <StatTile label="Queue reduction" value={8.4} decimals={1} suffix=" %" tone="accent" caption="Single synthetic one-hour run, seed 42; not a field-impact estimate." />
        </div>

        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-10%" }}
          transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
          className="mt-14 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] backdrop-blur-xl"
        >
          <div className="flex items-center justify-between border-b border-white/5 px-7 py-5">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">
                1-hour rush-hour scenario · seed 42
              </div>
              <div className="mt-1 text-lg text-zinc-200">
                Five policies shown, identical demand and seed
              </div>
            </div>
            <div className="hidden text-xs text-zinc-500 md:block">
              Illustrative synthetic seed-42 snapshot
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-left text-sm">
              <thead>
                <tr className="border-b border-white/5 text-[11px] uppercase tracking-[0.14em] text-zinc-500">
                  <th className="px-7 py-4 font-medium">Policy</th>
                  <th className="px-4 py-4 text-right font-medium">Mean queue</th>
                  <th className="px-4 py-4 text-right font-medium">Mean delay</th>
                  <th className="px-4 py-4 text-right font-medium">Throughput</th>
                  <th className="px-7 py-4 text-right font-medium">vs fixed</th>
                </tr>
              </thead>
              <tbody className="font-mono tabular text-zinc-300">
                {POLICIES.map((p) => {
                  const delta = pctDelta(p.queue, BASELINE.queue);
                  return (
                    <tr key={p.name} className={`border-b border-white/5 last:border-0 transition-colors hover:bg-white/[0.02] ${p.kind === "baseline" ? "bg-white/[0.01]" : ""}`}>
                      <td className="px-7 py-4">
                        <span className="text-zinc-200">{p.name}</span>
                        {p.kind === "baseline" && (
                          <span className="ml-2 rounded-full bg-white/5 px-2 py-0.5 text-[10px] uppercase tracking-wider text-zinc-500">
                            baseline
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-4 text-right">{p.queue.toFixed(2)}</td>
                      <td className="px-4 py-4 text-right">{p.delay.toFixed(2)}s</td>
                      <td className="px-4 py-4 text-right">{p.throughput}</td>
                      <td className="px-7 py-4 text-right">
                        {p.kind === "baseline" ? (
                          <span className="text-zinc-600">—</span>
                        ) : (
                          <span className={delta > 1 ? "text-lime-300" : delta < -1 ? "text-red-300" : "text-zinc-500"}>
                            {delta > 0 ? "−" : "+"}{Math.abs(delta).toFixed(2)}%
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="border-t border-white/5 px-7 py-4 text-xs text-zinc-500">
            One synthetic SUMO scenario (seed 42), not validated across seeds and not a field
            measurement. Here the principled controllers tie with fixed-time and the naive
            &ldquo;extend green when total predicted flow is high&rdquo; heuristic records the lowest queue.
            Whether adaptive policies generalise to asymmetric demand requires multi-seed validation.
          </div>
        </motion.div>

        {isTech && <ResultsTechDeepDive />}
      </Container>
    </section>
  );
}

function ResultsTechDeepDive() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-10%" }}
      transition={{ duration: 0.7 }}
      className="mt-10 grid gap-6 lg:grid-cols-2"
    >
      <div className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-7">
        <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Scenario config</div>
        <ul className="mt-3 space-y-2 font-mono text-xs text-zinc-300">
          <li><span className="text-zinc-500">duration_s</span>: 3600</li>
          <li><span className="text-zinc-500">seed</span>: 42</li>
          <li><span className="text-zinc-500">rush_hour</span>: True (peak 1200-2400s)</li>
          <li><span className="text-zinc-500">net</span>: 4-way 1-lane signalised intersection (netgenerate)</li>
          <li><span className="text-zinc-500">flows</span>: N↔S 360 veh/h, E↔W 360 veh/h baseline, +600 peak</li>
          <li><span className="text-zinc-500">decision_interval_s</span>: 60</li>
        </ul>
      </div>
      <div className="rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-white/[0.005] p-7">
        <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">Why the smart policies tie</div>
        <ul className="mt-3 space-y-2 text-sm text-zinc-300">
          <li className="flex items-start gap-2">
            <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
            <span>Symmetric demand → equal pressure on both phases → MaxPressure has no signal to act on</span>
          </li>
          <li className="flex items-start gap-2">
            <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
            <span>Decision interval 60s ≈ cycle length → switches happen near phase transitions anyway</span>
          </li>
          <li className="flex items-start gap-2">
            <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
            <span>Single-lane approach saturates fast — green extension can&apos;t add capacity beyond saturation flow</span>
          </li>
          <li className="flex items-start gap-2">
            <span className="mt-1.5 size-1 rounded-full bg-lime-400" />
            <span>Phase-index mismatch (logical 0/1 vs SUMO 0/2 greens) noted in commit history — fixed in TT-71 follow-up</span>
          </li>
        </ul>
      </div>
    </motion.div>
  );
}
