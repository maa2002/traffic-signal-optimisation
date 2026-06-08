"use client";

import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";

type Variant = "primary" | "ghost";

const variants: Record<Variant, string> = {
  primary:
    "bg-lime-400 text-zinc-950 hover:bg-lime-300 shadow-[0_0_30px_rgba(163,230,53,0.25)] hover:shadow-[0_0_40px_rgba(163,230,53,0.45)]",
  ghost:
    "bg-white/5 text-zinc-100 border border-white/10 hover:bg-white/10 hover:border-white/20",
};

type AccentButtonProps = {
  children: ReactNode;
  href?: string;
  variant?: Variant;
  className?: string;
  showArrow?: boolean;
} & Omit<ComponentProps<"button">, "ref" | "children">;

export function AccentButton({
  children,
  href,
  variant = "primary",
  className = "",
  showArrow = true,
  ...rest
}: AccentButtonProps) {
  const base =
    "group inline-flex items-center gap-3 rounded-full px-5 py-2.5 text-sm font-semibold transition-all duration-300";
  const cls = `${base} ${variants[variant]} ${className}`;
  const inner = (
    <>
      <span>{children}</span>
      {showArrow && (
        <span
          className={`flex size-6 items-center justify-center rounded-full ${
            variant === "primary" ? "bg-zinc-950/80 text-lime-300" : "bg-white/10 text-zinc-100"
          } transition-transform duration-300 group-hover:rotate-45`}
        >
          <ArrowUpRight className="size-3.5" strokeWidth={2.5} />
        </span>
      )}
    </>
  );
  if (href) {
    return (
      <Link href={href} className={cls}>
        {inner}
      </Link>
    );
  }
  return (
    <button className={cls} {...rest}>
      {inner}
    </button>
  );
}
