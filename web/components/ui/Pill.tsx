import type { ReactNode } from "react";

type Tone = "neutral" | "accent" | "info" | "warning" | "danger";

const tones: Record<Tone, string> = {
  neutral: "bg-white/5 text-zinc-300 border-white/10",
  accent: "bg-lime-400/10 text-lime-300 border-lime-400/30",
  info: "bg-cyan-400/10 text-cyan-300 border-cyan-400/30",
  warning: "bg-amber-400/10 text-amber-300 border-amber-400/30",
  danger: "bg-red-400/10 text-red-300 border-red-400/30",
};

export function Pill({
  children,
  tone = "neutral",
  dot,
  className = "",
}: {
  children: ReactNode;
  tone?: Tone;
  dot?: boolean;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium uppercase tracking-wider ${tones[tone]} ${className}`}
    >
      {dot && (
        <span
          className={`size-1.5 rounded-full ${
            tone === "accent"
              ? "bg-lime-400 shadow-[0_0_8px_var(--color-accent)]"
              : tone === "info"
                ? "bg-cyan-400 shadow-[0_0_6px_currentColor]"
                : tone === "warning"
                  ? "bg-amber-400 shadow-[0_0_6px_currentColor]"
                  : tone === "danger"
                    ? "bg-red-400 shadow-[0_0_6px_currentColor]"
                    : "bg-zinc-400"
          }`}
        />
      )}
      {children}
    </span>
  );
}
