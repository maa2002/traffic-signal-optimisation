"use client";

import { motion, useInView, useMotionValue, useTransform, animate } from "framer-motion";
import { useEffect, useRef, useState } from "react";

export function StatTile({
  value,
  label,
  prefix = "",
  suffix = "",
  decimals = 0,
  caption,
  tone = "neutral",
  className = "",
}: {
  value: number;
  label: string;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  caption?: string;
  tone?: "neutral" | "accent" | "info";
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-10%" });
  const mv = useMotionValue(0);
  const display = useTransform(mv, (latest) => latest.toFixed(decimals));
  const [rendered, setRendered] = useState("0");

  useEffect(() => {
    if (!inView) return;
    const controls = animate(mv, value, {
      duration: 1.6,
      ease: [0.16, 1, 0.3, 1],
    });
    const unsub = display.on("change", (v) => setRendered(v));
    return () => {
      controls.stop();
      unsub();
    };
  }, [inView, value, mv, display]);

  const accent =
    tone === "accent"
      ? "text-lime-300"
      : tone === "info"
        ? "text-cyan-300"
        : "text-zinc-100";

  return (
    <motion.div
      ref={ref}
      initial={{ opacity: 0, y: 24 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-10%" }}
      transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
      className={`relative overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.04] to-white/[0.01] p-7 ${className}`}
    >
      <div className="text-xs uppercase tracking-[0.18em] text-zinc-500">{label}</div>
      <div
        className={`mt-3 font-mono text-5xl font-medium tabular leading-none ${accent} sm:text-6xl`}
      >
        {prefix}
        {rendered}
        {suffix}
      </div>
      {caption && <div className="mt-3 text-sm text-zinc-400">{caption}</div>}
      <div
        aria-hidden
        className="absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-white/20 to-transparent"
      />
    </motion.div>
  );
}
