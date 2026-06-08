"use client";

import { motion } from "framer-motion";
import { BookOpen, Cpu } from "lucide-react";
import { useMode } from "@/lib/mode";

export function ModeToggle() {
  const { mode, setMode } = useMode();
  const isTech = mode === "tech";
  return (
    <div className="relative inline-flex items-center rounded-full border border-white/10 bg-zinc-950/70 p-1 backdrop-blur-xl">
      {/* Sliding pill — animate `left` directly, not via layout/style mix */}
      <motion.span
        aria-hidden
        initial={false}
        animate={{ x: isTech ? "100%" : "0%" }}
        transition={{ type: "spring", stiffness: 360, damping: 32, mass: 0.6 }}
        className="absolute left-1 top-1 bottom-1 rounded-full bg-accent shadow-[0_0_18px_var(--color-accent)]"
        style={{ width: "calc(50% - 4px)" }}
      />
      <button
        type="button"
        onClick={() => setMode("story")}
        aria-pressed={!isTech}
        className={`relative z-10 flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors ${
          !isTech ? "text-zinc-950" : "text-zinc-400 hover:text-zinc-200"
        }`}
      >
        <BookOpen className="size-3.5" strokeWidth={2.5} />
        <span>Story</span>
      </button>
      <button
        type="button"
        onClick={() => setMode("tech")}
        aria-pressed={isTech}
        className={`relative z-10 flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors ${
          isTech ? "text-zinc-950" : "text-zinc-400 hover:text-zinc-200"
        }`}
      >
        <Cpu className="size-3.5" strokeWidth={2.5} />
        <span>Tech</span>
      </button>
    </div>
  );
}
