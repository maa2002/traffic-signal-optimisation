"use client";

import { motion } from "framer-motion";
import { useMemo } from "react";

type Lane = "N" | "S" | "E" | "W";

type Vehicle = {
  id: string;
  lane: Lane;
  /** Coordinate fixed across the road's width (e.g. lane offset). */
  cross: number;
  /** Starting position along the road's length. */
  along: number;
  rotate: number;
  delay: number;
  duration: number;
};

function laneVehicles(lane: Lane, count: number): Vehicle[] {
  const out: Vehicle[] = [];
  // Lane offset within the road strip — N/S use small ±x, E/W use small ±y.
  // Lane keys are direction-of-travel: "N" means heading north (decreasing
  // SVG y), so its offset places it in the right-hand lane of the N-bound
  // carriageway (left of centreline in screen coords).
  const offsetByLane: Record<Lane, number> = {
    N: -10, // N-bound: right lane is left of centreline
    S: 10, // S-bound: right lane is right of centreline
    E: 10, // E-bound: right lane is below centreline (greater y)
    W: -10, // W-bound: right lane is above centreline
  };
  // Rotation so the car points the way it's travelling.
  const rotateByLane: Record<Lane, number> = { N: 180, S: 0, E: 90, W: 270 };
  for (let i = 0; i < count; i++) {
    const t = i / count;
    // Start positions spaced along the full length of the road, with jitter.
    // `| 0` truncates the whole expression to int32 (explicit parens make
    // the precedence obvious — `|` is looser than `+`).
    const along = (-180 + t * 360 + Math.sin(i * 1.7) * 8) | 0;
    out.push({
      id: `${lane}${i}`,
      lane,
      cross: offsetByLane[lane],
      along,
      rotate: rotateByLane[lane],
      delay: i * 0.4 + (lane === "S" || lane === "W" ? 0.2 : 0),
      duration: 7,
    });
  }
  return out;
}

export function IntersectionPreview() {
  const vehicles = useMemo(
    () => [
      ...laneVehicles("N", 4),
      ...laneVehicles("S", 4),
      ...laneVehicles("E", 4),
      ...laneVehicles("W", 4),
    ],
    [],
  );

  return (
    <div className="relative aspect-square w-full max-w-[520px] mx-auto">
      <div className="absolute inset-0 -z-10">
        <div className="absolute inset-0 rounded-full bg-lime-400/10 blur-3xl opacity-40" />
        <div className="absolute inset-8 rounded-full bg-cyan-400/10 blur-3xl opacity-30" />
      </div>

      <svg viewBox="-220 -220 440 440" className="size-full">
        {/* Background */}
        <rect x="-220" y="-220" width="440" height="440" fill="#0a0a0a" />

        {/* Asphalt cross — narrower so cars look on-road */}
        <rect x="-220" y="-22" width="440" height="44" fill="#1a1a1a" />
        <rect x="-22" y="-220" width="44" height="440" fill="#1a1a1a" />

        {/* Intersection box */}
        <rect x="-22" y="-22" width="44" height="44" fill="#222222" />

        {/* Lane dividers — dashed centreline */}
        <line x1="-220" y1="0" x2="-26" y2="0" stroke="#fafafa" strokeWidth="1" strokeDasharray="6 8" opacity="0.5" />
        <line x1="26" y1="0" x2="220" y2="0" stroke="#fafafa" strokeWidth="1" strokeDasharray="6 8" opacity="0.5" />
        <line x1="0" y1="-220" x2="0" y2="-26" stroke="#fafafa" strokeWidth="1" strokeDasharray="6 8" opacity="0.5" />
        <line x1="0" y1="26" x2="0" y2="220" stroke="#fafafa" strokeWidth="1" strokeDasharray="6 8" opacity="0.5" />

        {/* Stop lines */}
        <rect x="-22" y="-25" width="22" height="2.5" fill="#fafafa" opacity="0.85" />
        <rect x="0" y="22.5" width="22" height="2.5" fill="#fafafa" opacity="0.85" />
        <rect x="22.5" y="0" width="2.5" height="22" fill="#fafafa" opacity="0.85" />
        <rect x="-25" y="-22" width="2.5" height="22" fill="#fafafa" opacity="0.85" />

        {/* Crosswalks */}
        {Array.from({ length: 5 }).map((_, i) => (
          <rect key={`cw-n-${i}`} x={-20 + i * 8.5} y="-34" width="5" height="9" fill="#fafafa" opacity="0.45" />
        ))}
        {Array.from({ length: 5 }).map((_, i) => (
          <rect key={`cw-s-${i}`} x={-20 + i * 8.5} y="25" width="5" height="9" fill="#fafafa" opacity="0.45" />
        ))}
        {Array.from({ length: 5 }).map((_, i) => (
          <rect key={`cw-e-${i}`} x="25" y={-20 + i * 8.5} width="9" height="5" fill="#fafafa" opacity="0.45" />
        ))}
        {Array.from({ length: 5 }).map((_, i) => (
          <rect key={`cw-w-${i}`} x="-34" y={-20 + i * 8.5} width="9" height="5" fill="#fafafa" opacity="0.45" />
        ))}

        {/* Signal heads */}
        <SignalHead x={-34} y={-34} active="NS" />
        <SignalHead x={34} y={34} active="NS" />
        <SignalHead x={34} y={-34} active="EW" />
        <SignalHead x={-34} y={34} active="EW" />

        {/* Pulsing accent ring at the junction */}
        <motion.circle
          cx="0"
          cy="0"
          r="22"
          fill="none"
          stroke="#a3e635"
          strokeWidth="1"
          initial={{ scale: 1, opacity: 0.6 }}
          animate={{ scale: [1, 2.2, 1], opacity: [0.5, 0, 0.5] }}
          transition={{ duration: 3, repeat: Infinity, ease: "easeOut" }}
          style={{ transformOrigin: "0 0" }}
        />

        {/* Vehicles — animate the correct axis per lane */}
        {vehicles.map((v) => {
          // Travel direction along the lane
          const isVertical = v.lane === "N" || v.lane === "S";
          const dir = v.lane === "S" || v.lane === "E" ? 1 : -1;
          const startAlong = v.along;
          const endAlong = startAlong + dir * 440; // travel a full road length
          const animateProps = isVertical
            ? { y: [startAlong, endAlong], x: v.cross }
            : { x: [startAlong, endAlong], y: v.cross };

          return (
            <motion.g
              key={v.id}
              initial={{
                x: isVertical ? v.cross : startAlong,
                y: isVertical ? startAlong : v.cross,
                opacity: 0,
              }}
              animate={{
                ...animateProps,
                opacity: [0, 1, 1, 0],
              }}
              transition={{
                duration: v.duration,
                repeat: Infinity,
                delay: v.delay,
                ease: "linear",
                opacity: {
                  times: [0, 0.08, 0.9, 1],
                  duration: v.duration,
                  repeat: Infinity,
                  delay: v.delay,
                },
              }}
            >
              <g transform={`rotate(${v.rotate})`}>
                <rect x="-2.5" y="-4.5" width="5" height="9" rx="1.2" fill="#a3e635" />
                <rect x="-2" y="-3.5" width="4" height="1.5" fill="#84cc16" opacity="0.7" />
              </g>
            </motion.g>
          );
        })}
      </svg>
    </div>
  );
}

function SignalHead({ x, y, active }: { x: number; y: number; active: "NS" | "EW" }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <rect x="-3.5" y="-7" width="7" height="14" rx="1.5" fill="#0a0a0a" stroke="#333" strokeWidth="0.4" />
      <circle cx="0" cy="-4" r="1.6" fill="#2a0a0a" />
      <circle cx="0" cy="0" r="1.6" fill="#2a1f06" />
      <circle cx="0" cy="4" r="1.6" fill="#a3e635">
        <animate attributeName="opacity" values="1;0.55;1" dur={active === "NS" ? "2s" : "2.4s"} repeatCount="indefinite" />
      </circle>
    </g>
  );
}
