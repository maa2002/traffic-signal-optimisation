"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

export type Mode = "story" | "tech";

type ModeContextValue = {
  mode: Mode;
  setMode: (m: Mode) => void;
  toggle: () => void;
};

const ModeContext = createContext<ModeContextValue | null>(null);

export function ModeProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<Mode>("story");
  // hydrated=true once we've loaded the saved mode from localStorage. Until
  // then we don't write back — otherwise the first persist effect would clobber
  // a saved "tech" with the initial "story" before the load effect ran.
  const hydrated = useRef(false);

  // Initialise from localStorage / the pre-hydration script on mount.
  useEffect(() => {
    const saved =
      document.documentElement.getAttribute("data-mode") ||
      window.localStorage.getItem("tt-mode");
    if (saved === "story" || saved === "tech") {
      setMode(saved);
    }
    hydrated.current = true;
  }, []);

  // Reflect on <html> + persist on every change after hydration.
  useEffect(() => {
    if (!hydrated.current) return;
    document.documentElement.setAttribute("data-mode", mode);
    window.localStorage.setItem("tt-mode", mode);
  }, [mode]);

  const toggle = useCallback(
    () => setMode((m) => (m === "story" ? "tech" : "story")),
    [],
  );

  const value = useMemo(() => ({ mode, setMode, toggle }), [mode, toggle]);
  return <ModeContext.Provider value={value}>{children}</ModeContext.Provider>;
}

export function useMode() {
  const ctx = useContext(ModeContext);
  if (!ctx) throw new Error("useMode must be used inside <ModeProvider>");
  return ctx;
}
