"use client";

import type { CSSProperties } from "react";

export type LightColor = "red" | "amber" | "green" | "off";

export function classifySignalChar(c: string | undefined): LightColor {
  if (!c) return "off";
  if (c === "G" || c === "g") return "green";
  if (c === "y" || c === "Y") return "amber";
  if (c === "r") return "red";
  return "off";
}

export type SignalHeadProps = {
  state: LightColor;
  size?: number;
  vertical?: boolean;
  style?: CSSProperties;
};

const BULB_COLORS: Record<Exclude<LightColor, "off">, string> = {
  red: "#ef4444",
  amber: "#f59e0b",
  green: "#22c55e",
};

const DIM = "#1f1f1f";

export default function SignalHead({
  state,
  size = 10,
  vertical = true,
  style,
}: SignalHeadProps) {
  const bulbs: ("red" | "amber" | "green")[] = ["red", "amber", "green"];
  return (
    <div
      style={{
        display: "inline-flex",
        flexDirection: vertical ? "column" : "row",
        gap: 2,
        padding: 2,
        borderRadius: 3,
        background: "#0a0a0a",
        border: "1px solid #333",
        ...style,
      }}
    >
      {bulbs.map((b) => {
        const active = state === b;
        return (
          <span
            key={b}
            style={{
              width: size,
              height: size,
              borderRadius: "50%",
              background: active ? BULB_COLORS[b] : DIM,
              boxShadow: active ? `0 0 6px ${BULB_COLORS[b]}` : "none",
            }}
          />
        );
      })}
    </div>
  );
}
