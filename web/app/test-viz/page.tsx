"use client";

import { useState } from "react";

import PairedIntersections from "@/components/viz/PairedIntersections";

export default function TestVizPage() {
  const [mode, setMode] = useState<"live" | "mock">("mock");

  return (
    <main className="min-h-screen bg-neutral-950 text-neutral-100 py-10">
      <div className="max-w-6xl mx-auto px-4 mb-6 flex items-center gap-3">
        <h1 className="text-xl font-semibold">test-viz</h1>
        <div className="flex items-center gap-2 text-sm">
          <label className="flex items-center gap-1">
            <input
              type="radio"
              name="mode"
              checked={mode === "mock"}
              onChange={() => setMode("mock")}
            />
            mock
          </label>
          <label className="flex items-center gap-1">
            <input
              type="radio"
              name="mode"
              checked={mode === "live"}
              onChange={() => setMode("live")}
            />
            live (ws://{typeof window !== "undefined" ? window.location.hostname : "localhost"}:8000/ws/sim)
          </label>
        </div>
      </div>
      <PairedIntersections key={mode} mode={mode} />
    </main>
  );
}
