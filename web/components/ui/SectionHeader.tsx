"use client";

import { motion } from "framer-motion";
import type { ReactNode } from "react";

export function SectionHeader({
  eyebrow,
  title,
  subtitle,
  align = "left",
}: {
  eyebrow?: string;
  title: ReactNode;
  subtitle?: ReactNode;
  align?: "left" | "center";
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-20%" }}
      transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
      className={`max-w-3xl ${align === "center" ? "mx-auto text-center" : ""}`}
    >
      {eyebrow && (
        <div className="mb-4 inline-flex items-center gap-2">
          <span className="size-1.5 rounded-full bg-lime-400 shadow-[0_0_8px_var(--color-accent)]" />
          <span className="text-xs font-medium uppercase tracking-[0.18em] text-lime-300">
            {eyebrow}
          </span>
        </div>
      )}
      <h2 className="text-balance text-4xl font-medium tracking-tight text-zinc-100 sm:text-5xl">
        {title}
      </h2>
      {subtitle && (
        <p className="mt-5 text-balance text-lg leading-relaxed text-zinc-400 sm:text-xl">
          {subtitle}
        </p>
      )}
    </motion.div>
  );
}
