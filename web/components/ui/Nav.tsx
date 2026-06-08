"use client";

import { motion } from "framer-motion";
import { ExternalLink, Github } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ModeToggle } from "./ModeToggle";
import { useMode } from "@/lib/mode";

type NavItem = { id: string; storyLabel: string; techLabel: string };

const SECTIONS: NavItem[] = [
  { id: "problem", storyLabel: "Problem", techLabel: "Frame" },
  { id: "data", storyLabel: "Data", techLabel: "Pipeline" },
  { id: "models", storyLabel: "Models", techLabel: "Experiments" },
  { id: "live", storyLabel: "Live", techLabel: "API" },
  { id: "demo", storyLabel: "Demo", techLabel: "Sim" },
  { id: "results", storyLabel: "Results", techLabel: "Findings" },
  { id: "team", storyLabel: "Team", techLabel: "Sprints" },
];

export function Nav() {
  const { mode } = useMode();
  const isTech = mode === "tech";
  const [scrolled, setScrolled] = useState(false);
  const [active, setActive] = useState<string>("");

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    const compute = () => {
      // Last-section catch: when the user has reached the bottom of the page,
      // pin the active pill to the final section. IntersectionObserver's ratio
      // approach used to lose this case because the bottom section is too tall
      // to ever fully sit inside the detection band.
      const scrollBottom = window.scrollY + window.innerHeight;
      const docHeight = document.documentElement.scrollHeight;
      if (scrollBottom >= docHeight - 48) {
        setActive(SECTIONS[SECTIONS.length - 1].id);
        return;
      }

      // Otherwise pick the section whose top has most recently crossed the
      // 32%-of-viewport reading line.
      const line = window.scrollY + window.innerHeight * 0.32;
      let bestId = "";
      for (const s of SECTIONS) {
        const el = document.getElementById(s.id);
        if (!el) continue;
        const top = el.getBoundingClientRect().top + window.scrollY;
        if (top <= line) bestId = s.id;
      }
      if (bestId) setActive(bestId);
    };
    compute();
    window.addEventListener("scroll", compute, { passive: true });
    window.addEventListener("resize", compute);
    return () => {
      window.removeEventListener("scroll", compute);
      window.removeEventListener("resize", compute);
    };
  }, []);

  const chromeClass = scrolled
    ? "bg-zinc-950/80 border-white/10 backdrop-blur-xl"
    : "bg-zinc-950/40 border-white/5 backdrop-blur-md";

  const items = useMemo(
    () => SECTIONS.map((s) => ({ id: s.id, label: isTech ? s.techLabel : s.storyLabel })),
    [isTech],
  );

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 transition-all duration-500 ${
        scrolled ? "py-3" : "py-5"
      }`}
    >
      <div className="mx-auto grid max-w-7xl grid-cols-[auto_1fr_auto] items-center gap-4 px-6">
        <Link
          href="#top"
          className={`group relative flex shrink-0 items-center gap-2.5 rounded-2xl border px-4 py-2 transition-all ${chromeClass}`}
        >
          <LogoMark className="size-7" />
          <span className="font-mono text-sm font-semibold tracking-tight text-zinc-100">
            tupletrouble
          </span>
        </Link>

        <nav
          className={`hidden items-center justify-self-center gap-1 rounded-full border px-2 py-1.5 backdrop-blur-xl transition-all md:flex ${chromeClass}`}
        >
          {items.map((s) => (
            <a
              key={s.id}
              href={`#${s.id}`}
              className={`relative rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
                active === s.id ? "text-zinc-950" : "text-zinc-400 hover:text-zinc-100"
              }`}
            >
              {active === s.id && (
                <motion.span
                  layoutId="nav-active-pill"
                  className="absolute inset-0 rounded-full bg-accent"
                  transition={{ type: "spring", stiffness: 380, damping: 32 }}
                />
              )}
              <span className="relative z-10">{s.label}</span>
            </a>
          ))}
        </nav>

        <div className="flex shrink-0 items-center justify-self-end gap-2">
          <ModeToggle />
          {isTech && (
            <motion.a
              key="jira"
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.9 }}
              transition={{ duration: 0.25 }}
              href="https://tupletrouble.atlassian.net"
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Jira board"
              className={`hidden h-10 items-center gap-2 rounded-full border px-4 text-xs font-medium text-zinc-300 transition-all hover:text-accent sm:inline-flex ${chromeClass}`}
            >
              <JiraGlyph />
              <span>Jira</span>
              <ExternalLink className="size-3" />
            </motion.a>
          )}
          <a
            href="https://github.com/Marinto-Richee/tupletrouble-traffic"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="GitHub"
            className={`flex size-10 items-center justify-center rounded-full border text-zinc-300 transition-all hover:text-accent ${chromeClass}`}
          >
            <Github className="size-4" />
          </a>
        </div>
      </div>
    </header>
  );
}

function LogoMark({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden focusable="false">
      <defs>
        <radialGradient id="lm-glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="var(--color-accent)" stopOpacity="0.55" />
          <stop offset="60%" stopColor="var(--color-accent)" stopOpacity="0.12" />
          <stop offset="100%" stopColor="var(--color-accent)" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="lm-road-h" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="var(--color-accent)" stopOpacity="0" />
          <stop offset="50%" stopColor="var(--color-accent)" stopOpacity="0.9" />
          <stop offset="100%" stopColor="var(--color-accent)" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="lm-road-v" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="var(--color-accent)" stopOpacity="0" />
          <stop offset="50%" stopColor="var(--color-accent)" stopOpacity="0.9" />
          <stop offset="100%" stopColor="var(--color-accent)" stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect x="0" y="0" width="64" height="64" rx="14" fill="#0a0a0a" />
      <rect x="0.5" y="0.5" width="63" height="63" rx="13.5" fill="none" stroke="#ffffff" strokeOpacity="0.06" />
      <circle cx="32" cy="32" r="22" fill="url(#lm-glow)" />
      <line x1="6" y1="32" x2="58" y2="32" stroke="url(#lm-road-h)" strokeWidth="2.25" strokeLinecap="round" />
      <line x1="10" y1="32" x2="24" y2="32" stroke="#fafafa" strokeOpacity="0.55" strokeWidth="0.8" strokeDasharray="2 3" />
      <line x1="40" y1="32" x2="54" y2="32" stroke="#fafafa" strokeOpacity="0.55" strokeWidth="0.8" strokeDasharray="2 3" />
      <line x1="32" y1="6" x2="32" y2="58" stroke="url(#lm-road-v)" strokeWidth="2.25" strokeLinecap="round" />
      <line x1="32" y1="10" x2="32" y2="24" stroke="#fafafa" strokeOpacity="0.55" strokeWidth="0.8" strokeDasharray="2 3" />
      <line x1="32" y1="40" x2="32" y2="54" stroke="#fafafa" strokeOpacity="0.55" strokeWidth="0.8" strokeDasharray="2 3" />
      <circle cx="32" cy="32" r="5.5" fill="var(--color-accent)" />
      <circle cx="32" cy="32" r="2.5" fill="#0a0a0a" fillOpacity="0.35" />
    </svg>
  );
}

function JiraGlyph() {
  return (
    <svg className="size-3.5" viewBox="0 0 24 24" fill="none" aria-hidden>
      <path
        d="M11.53 2L2 11.53a1.66 1.66 0 0 0 0 2.35l9.53 9.53a1.66 1.66 0 0 0 2.35 0L23.41 13.88a1.66 1.66 0 0 0 0-2.35L13.88 2a1.66 1.66 0 0 0-2.35 0Z"
        fill="currentColor"
        opacity="0.85"
      />
    </svg>
  );
}
