"use client";

import { useMemo } from "react";
import DeckGL from "@deck.gl/react";
import {
  OrthographicView,
  OrthographicController,
  type Color,
  type PickingInfo,
} from "@deck.gl/core";
import { PolygonLayer, PathLayer, ScatterplotLayer } from "@deck.gl/layers";

import type { SignalSnapshot, Vehicle } from "@/lib/ws-sim";
import { classifySignalChar, type LightColor } from "./SignalLight";

const BOUND = 220;
const ROAD_HALF_WIDTH = 8;
const JUNCTION_HALF = 12;
const APPROACH_END = 200;

// Hoisted out of the render function. A new OrthographicView() per render
// caused deck.gl to treat each frame as a fresh viewport, snapping pan/zoom.
const INITIAL_VIEW_STATE = {
  target: [0, 0, 0] as [number, number, number],
  zoom: 0,
  minZoom: -2,
  maxZoom: 4,
};
const ORTHO_VIEW = new OrthographicView({
  id: "ortho",
  controller: OrthographicController,
});

const COLORS = {
  asphalt: [26, 26, 26] as Color,
  road: [42, 42, 42] as Color,
  crosswalk: [220, 220, 220] as Color,
  divider: [170, 170, 170] as Color,
  signalHousing: [10, 10, 10] as Color,
  red: [239, 68, 68] as Color,
  amber: [245, 158, 11] as Color,
  green: [34, 197, 94] as Color,
  dim: [22, 22, 22] as Color,
};

type Approach = "N" | "S" | "E" | "W";

// For a 1x1 grid with 1 lane per approach, netgenerate emits 12 controlled
// links (left/straight/right per inbound lane, ordered N,E,S,W in SUMO's
// junction logic). Index per approach picks the through-movement char.
const STRAIGHT_INDEX: Record<Approach, number> = {
  N: 1,
  E: 4,
  S: 7,
  W: 10,
};

function speedToColor(speed: number): Color {
  // Viridis-like: low speed red -> mid amber -> high green.
  const t = Math.max(0, Math.min(1, speed / 20));
  if (t < 0.5) {
    const k = t * 2;
    return [
      Math.round(239 - (239 - 245) * k),
      Math.round(68 + (158 - 68) * k),
      Math.round(11 + (11 - 11) * k),
    ];
  }
  const k = (t - 0.5) * 2;
  return [
    Math.round(245 - (245 - 34) * k),
    Math.round(158 + (197 - 158) * k),
    Math.round(11 + (94 - 11) * k),
  ];
}

function rect(x0: number, y0: number, x1: number, y1: number): number[][] {
  return [
    [x0, y0],
    [x1, y0],
    [x1, y1],
    [x0, y1],
  ];
}

type PolyDatum = { polygon: number[][]; color: Color };
type PathDatum = { path: number[][]; color: Color; width: number; dashed?: boolean };

const ROADS: PolyDatum[] = [
  // N approach (top stub down to junction)
  { polygon: rect(-ROAD_HALF_WIDTH, JUNCTION_HALF, ROAD_HALF_WIDTH, APPROACH_END), color: COLORS.road },
  // S approach
  { polygon: rect(-ROAD_HALF_WIDTH, -APPROACH_END, ROAD_HALF_WIDTH, -JUNCTION_HALF), color: COLORS.road },
  // E approach
  { polygon: rect(JUNCTION_HALF, -ROAD_HALF_WIDTH, APPROACH_END, ROAD_HALF_WIDTH), color: COLORS.road },
  // W approach
  { polygon: rect(-APPROACH_END, -ROAD_HALF_WIDTH, -JUNCTION_HALF, ROAD_HALF_WIDTH), color: COLORS.road },
  // Junction box
  {
    polygon: rect(-JUNCTION_HALF, -JUNCTION_HALF, JUNCTION_HALF, JUNCTION_HALF),
    color: COLORS.road,
  },
];

const CROSSWALK_STRIPE_W = 1.5;
const CROSSWALK_STRIPE_GAP = 1.5;
const CROSSWALK_LEN = 4;

function crosswalks(): PolyDatum[] {
  const stripes: PolyDatum[] = [];
  // For each approach, draw white stripes across the road just outside the junction.
  // N (y ~ +JUNCTION_HALF): stripes run along x, spaced along y.
  const config: { axis: "x" | "y"; sign: 1 | -1 }[] = [
    { axis: "y", sign: 1 }, // N
    { axis: "y", sign: -1 }, // S
    { axis: "x", sign: 1 }, // E
    { axis: "x", sign: -1 }, // W
  ];
  for (const c of config) {
    const stripeCount = 5;
    for (let i = 0; i < stripeCount; i++) {
      const off = -ROAD_HALF_WIDTH + 0.5 + i * (CROSSWALK_STRIPE_W + CROSSWALK_STRIPE_GAP);
      if (c.axis === "y") {
        const yStart = c.sign * JUNCTION_HALF;
        const yEnd = c.sign * (JUNCTION_HALF + CROSSWALK_LEN);
        const y0 = Math.min(yStart, yEnd);
        const y1 = Math.max(yStart, yEnd);
        stripes.push({
          polygon: rect(off, y0, off + CROSSWALK_STRIPE_W, y1),
          color: COLORS.crosswalk,
        });
      } else {
        const xStart = c.sign * JUNCTION_HALF;
        const xEnd = c.sign * (JUNCTION_HALF + CROSSWALK_LEN);
        const x0 = Math.min(xStart, xEnd);
        const x1 = Math.max(xStart, xEnd);
        stripes.push({
          polygon: rect(x0, off, x1, off + CROSSWALK_STRIPE_W),
          color: COLORS.crosswalk,
        });
      }
    }
  }
  return stripes;
}

function dashedDividers(): PathDatum[] {
  // Centre-line dashes down each approach, segmented manually since deck.gl
  // PathLayer dash patterns require an extension we are not loading.
  const segs: PathDatum[] = [];
  const DASH_LEN = 6;
  const GAP_LEN = 4;
  const STEP = DASH_LEN + GAP_LEN;
  const start = JUNCTION_HALF + 2;
  const end = APPROACH_END - 2;

  for (let d = start; d < end; d += STEP) {
    const d2 = Math.min(d + DASH_LEN, end);
    // N approach (x=0, y positive)
    segs.push({ path: [[0, d], [0, d2]], color: COLORS.divider, width: 0.4 });
    // S approach (x=0, y negative)
    segs.push({ path: [[0, -d], [0, -d2]], color: COLORS.divider, width: 0.4 });
    // E approach (y=0, x positive)
    segs.push({ path: [[d, 0], [d2, 0]], color: COLORS.divider, width: 0.4 });
    // W approach (y=0, x negative)
    segs.push({ path: [[-d, 0], [-d2, 0]], color: COLORS.divider, width: 0.4 });
  }
  return segs;
}

function lightColorFor(state: LightColor, bulb: "red" | "amber" | "green"): Color {
  if (state === bulb) {
    if (bulb === "red") return COLORS.red;
    if (bulb === "amber") return COLORS.amber;
    return COLORS.green;
  }
  return COLORS.dim;
}

type SignalDot = { position: [number, number]; color: Color; radius: number };

// ── Vehicle car-rectangle geometry ────────────────────────────────────────────
//
// Vehicles drawn as oriented rectangles (length × width). Heading is in SUMO
// degrees: 0 = north, increasing clockwise. We convert to standard math
// radians (CCW from +x) once and use it to rotate the four corners.

const CAR_LENGTH = 8.0;
const CAR_WIDTH = 4.2;
const TRUCK_LENGTH = 14.0;
const TRUCK_WIDTH = 4.8;
const WINDSHIELD_FRACTION = 0.35;
const HALT_SPEED_MPS = 0.5;

function vehicleSize(v: Vehicle): { length: number; width: number } {
  if (v.kind === "truck") return { length: TRUCK_LENGTH, width: TRUCK_WIDTH };
  return { length: CAR_LENGTH, width: CAR_WIDTH };
}

function carCorners(
  v: Vehicle,
  halfLen: number,
  halfWid: number,
  lenOffset = 0,
): number[][] {
  const rad = ((90 - v.heading) * Math.PI) / 180;
  const cosR = Math.cos(rad);
  const sinR = Math.sin(rad);
  const local: [number, number][] = [
    [lenOffset - halfLen, -halfWid],
    [lenOffset + halfLen, -halfWid],
    [lenOffset + halfLen, halfWid],
    [lenOffset - halfLen, halfWid],
  ];
  return local.map(([dx, dy]) => [
    v.x + dx * cosR - dy * sinR,
    v.y + dx * sinR + dy * cosR,
  ]);
}

// SUMO's traci.vehicle.getPosition() returns the position of the front
// bumper. We shift the rendered rectangle backward by half its length so the
// front edge sits at that position — otherwise stopped cars draw half-past
// the stop line and end up overlapping the crosswalk.
function frontBumperOffset(v: Vehicle): number {
  return -vehicleSize(v).length / 2;
}

function carBodyPolygon(v: Vehicle): number[][] {
  const { length, width } = vehicleSize(v);
  return carCorners(v, length / 2, width / 2, frontBumperOffset(v));
}

function carWindshieldPolygon(v: Vehicle): number[][] {
  // A small strip at the front of the vehicle so direction reads.
  const { length, width } = vehicleSize(v);
  const halfLen = (length * WINDSHIELD_FRACTION) / 2;
  const offset = -halfLen - 0.2;
  return carCorners(v, halfLen, width / 2 - 0.25, offset);
}

// ── Signal housing rectangles ────────────────────────────────────────────────
//
// A small black box behind each 3-bulb stack so the cluster reads as a
// traffic light, not three loose dots.

function PhaseBadge({ signalState }: { signalState: string }) {
  // Pick the through-movement bulb on each approach to derive the phase label.
  const cls = (ch: string) => classifySignalChar(ch);
  const nsActive = cls(signalState[1] ?? "");
  const ewActive = cls(signalState[4] ?? "");
  const label = (c: LightColor) =>
    c === "green" ? "GREEN" : c === "amber" ? "AMBER" : c === "red" ? "RED" : "—";
  const color = (c: LightColor) =>
    c === "green"
      ? "text-lime-300"
      : c === "amber"
        ? "text-amber-300"
        : c === "red"
          ? "text-red-300"
          : "text-neutral-500";
  return (
    <div className="flex items-center gap-3 rounded-lg border border-white/10 bg-black/60 px-3 py-1.5 backdrop-blur-md">
      <span className="text-[10px] uppercase tracking-wider text-neutral-500">phase</span>
      <span className={`font-mono text-xs ${color(nsActive)}`}>
        N–S <span className="font-semibold">{label(nsActive)}</span>
      </span>
      <span className="text-neutral-700">·</span>
      <span className={`font-mono text-xs ${color(ewActive)}`}>
        E–W <span className="font-semibold">{label(ewActive)}</span>
      </span>
    </div>
  );
}

function buildSignalHousings(_signalState: string): { polygon: number[][] }[] {
  const out: { polygon: number[][] }[] = [];
  const approaches: { dir: Approach; anchor: [number, number]; stack: "v" | "h" }[] = [
    { dir: "N", anchor: [ROAD_HALF_WIDTH + 4, JUNCTION_HALF + 2], stack: "v" },
    { dir: "S", anchor: [-(ROAD_HALF_WIDTH + 4), -(JUNCTION_HALF + 2)], stack: "v" },
    { dir: "E", anchor: [JUNCTION_HALF + 2, -(ROAD_HALF_WIDTH + 4)], stack: "h" },
    { dir: "W", anchor: [-(JUNCTION_HALF + 2), ROAD_HALF_WIDTH + 4], stack: "h" },
  ];
  for (const a of approaches) {
    const [ax, ay] = a.anchor;
    // Stack spans ±3 across 3 bulbs; pad to fit the enlarged active bulb.
    const long = 5.6;
    const short = 2.6;
    const halfLong = long / 2;
    const halfShort = short / 2;
    const corners: [number, number][] =
      a.stack === "v"
        ? [
            [ax - halfShort, ay - halfLong],
            [ax + halfShort, ay - halfLong],
            [ax + halfShort, ay + halfLong],
            [ax - halfShort, ay + halfLong],
          ]
        : [
            [ax - halfLong, ay - halfShort],
            [ax + halfLong, ay - halfShort],
            [ax + halfLong, ay + halfShort],
            [ax - halfLong, ay + halfShort],
          ];
    out.push({ polygon: corners.map(([x, y]) => [x, y]) });
  }
  return out;
}


function buildSignals(signalState: string): SignalDot[] {
  const out: SignalDot[] = [];
  // Signals sit on each approach *over the stop line*, on the right-hand
  // shoulder relative to the direction of travel — like a real traffic light
  // facing oncoming vehicles. Each stack uses 3 bulbs; the inactive bulbs are
  // almost-black so the active state reads at a glance.
  const off = JUNCTION_HALF + 1.5;
  const side = ROAD_HALF_WIDTH + 1.6;
  const approaches: { dir: Approach; anchor: [number, number]; stack: "v" | "h" }[] = [
    { dir: "N", anchor: [side, off], stack: "v" },     // top, right shoulder of N approach
    { dir: "S", anchor: [-side, -off], stack: "v" },   // bottom, right shoulder of S approach
    { dir: "E", anchor: [off, -side], stack: "h" },    // right, right shoulder of E approach
    { dir: "W", anchor: [-off, side], stack: "h" },    // left, right shoulder of W approach
  ];

  for (const a of approaches) {
    const idx = STRAIGHT_INDEX[a.dir];
    const ch = signalState[idx];
    const cls = classifySignalChar(ch);
    const [ax, ay] = a.anchor;
    const bulbs: ("red" | "amber" | "green")[] = ["red", "amber", "green"];
    bulbs.forEach((b, i) => {
      const offset = (i - 1) * 3;
      const pos: [number, number] =
        a.stack === "v" ? [ax, ay + (a.dir === "N" ? offset : -offset)] : [
          ax + (a.dir === "E" ? offset : -offset),
          ay,
        ];
      // Active bulb renders larger so it dominates the eye.
      const isActive = cls === b;
      out.push({
        position: pos,
        color: lightColorFor(cls, b),
        radius: isActive ? 1.8 : 1.0,
      });
    });
  }
  return out;
}

const CROSSWALKS = crosswalks();
const DIVIDERS = dashedDividers();

export type IntersectionDeckGLProps = {
  snapshot: SignalSnapshot | null;
  title: string;
  subtitle?: string;
};

export default function IntersectionDeckGL({
  snapshot,
  title,
  subtitle,
}: IntersectionDeckGLProps) {
  const vehicles: Vehicle[] = snapshot?.vehicles ?? [];

  const layers = useMemo(() => {
    const backgroundLayer = new PolygonLayer<PolyDatum>({
      id: "bg-asphalt",
      data: [
        {
          polygon: rect(-BOUND, -BOUND, BOUND, BOUND),
          color: COLORS.asphalt,
        },
      ],
      getPolygon: (d) => d.polygon,
      getFillColor: (d) => d.color,
      getLineColor: [0, 0, 0, 0],
      stroked: false,
      filled: true,
      pickable: false,
    });

    const roadLayer = new PolygonLayer<PolyDatum>({
      id: "roads",
      data: ROADS,
      getPolygon: (d) => d.polygon,
      getFillColor: (d) => d.color,
      stroked: false,
      filled: true,
      pickable: false,
    });

    const crosswalkLayer = new PolygonLayer<PolyDatum>({
      id: "crosswalks",
      data: CROSSWALKS,
      getPolygon: (d) => d.polygon,
      getFillColor: (d) => d.color,
      stroked: false,
      filled: true,
      pickable: false,
      opacity: 0.85,
    });

    const dividerLayer = new PathLayer<PathDatum>({
      id: "dividers",
      data: DIVIDERS,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      getPath: ((d: PathDatum) => d.path) as any,
      getColor: (d) => [d.color[0], d.color[1], d.color[2], 180] as Color,
      getWidth: (d) => d.width,
      widthUnits: "common",
      widthMinPixels: 1,
      pickable: false,
    });

    // Vehicles render as small oriented rectangles (cars seen top-down) so
    // they're visually distinct from the round signal-head bulbs. The body
    // points along the vehicle's heading; the windshield strip differentiates
    // the front from the back.
    // Halo for halted vehicles — a larger, semi-transparent red rectangle
    // underneath the car body so stopped vehicles read as a queue at a glance.
    const haltedVehicles = vehicles.filter((v) => v.speed < HALT_SPEED_MPS);
    const vehicleHaloLayer = new PolygonLayer<Vehicle>({
      id: "vehicles-halo",
      data: haltedVehicles,
      getPolygon: (v) => {
        const { length, width } = vehicleSize(v);
        return carCorners(v, length / 2 + 1.6, width / 2 + 1.6, frontBumperOffset(v));
      },
      getFillColor: [248, 113, 113, 90],
      stroked: false,
      filled: true,
      pickable: false,
      updateTriggers: {
        getPolygon: haltedVehicles
          .map((v) => `${v.x},${v.y},${v.heading}`)
          .join("|"),
      },
    });

    const vehicleBodyLayer = new PolygonLayer<Vehicle>({
      id: "vehicles-body",
      data: vehicles,
      getPolygon: (v) => carBodyPolygon(v),
      getFillColor: (v) => speedToColor(v.speed),
      getLineColor: [10, 10, 10, 235],
      stroked: true,
      lineWidthMinPixels: 1,
      filled: true,
      pickable: true,
      updateTriggers: {
        getPolygon: vehicles.map((v) => `${v.x},${v.y},${v.heading}`).join("|"),
        getFillColor: vehicles.map((v) => v.speed).join(","),
      },
    });
    const vehicleWindshieldLayer = new PolygonLayer<Vehicle>({
      id: "vehicles-windshield",
      data: vehicles,
      getPolygon: (v) => carWindshieldPolygon(v),
      getFillColor: [255, 255, 255, 110],
      stroked: false,
      filled: true,
      pickable: false,
      updateTriggers: {
        getPolygon: vehicles.map((v) => `${v.x},${v.y},${v.heading}`).join("|"),
      },
    });

    const headingLayer = new PathLayer<Vehicle>({
      id: "vehicle-headings",
      data: vehicles,
      getPath: (v) => {
        const rad = ((90 - v.heading) * Math.PI) / 180;
        const dx = Math.cos(rad) * 3;
        const dy = Math.sin(rad) * 3;
        return [
          [v.x, v.y],
          [v.x + dx, v.y + dy],
        ];
      },
      getColor: [255, 255, 255, 200],
      getWidth: 0.6,
      widthUnits: "common",
      widthMinPixels: 1,
      pickable: false,
    });

    // Black housing rectangle behind every signal stack so it reads as
    // a traffic-light box, not just three loose coloured dots.
    const signalHousings = snapshot ? buildSignalHousings(snapshot.signal_state) : [];
    const signalHousingLayer = new PolygonLayer<{ polygon: number[][]; }>({
      id: "signal-housings",
      data: signalHousings,
      getPolygon: (d) => d.polygon,
      getFillColor: [12, 12, 12, 235],
      getLineColor: [60, 60, 60, 220],
      stroked: true,
      filled: true,
      lineWidthMinPixels: 0.5,
      pickable: false,
    });

    const signalDots = snapshot ? buildSignals(snapshot.signal_state) : [];
    const signalLayer = new ScatterplotLayer<SignalDot>({
      id: "signals",
      data: signalDots,
      getPosition: (d) => [d.position[0], d.position[1]],
      getRadius: (d) => d.radius,
      getFillColor: (d) => d.color,
      stroked: false,
      radiusUnits: "common",
      radiusMinPixels: 3,
      pickable: false,
      updateTriggers: {
        getFillColor: snapshot?.signal_state ?? "",
      },
    });

    return [
      backgroundLayer,
      roadLayer,
      crosswalkLayer,
      dividerLayer,
      vehicleHaloLayer,
      vehicleBodyLayer,
      vehicleWindshieldLayer,
      headingLayer,
      signalHousingLayer,
      signalLayer,
    ];
  }, [vehicles, snapshot]);

  // Hoisted out of render. A fresh OrthographicView per frame caused deck.gl
  // to reset its viewport state (pan/zoom snapped back on every WS frame).
  const initialViewState = INITIAL_VIEW_STATE;
  const view = ORTHO_VIEW;

  return (
    <div className="relative w-full aspect-square overflow-hidden rounded-xl border border-neutral-800 bg-[#0a0a0a]">
      <div className="absolute top-3 left-3 z-10 pointer-events-none">
        <div className="text-sm font-semibold text-neutral-100">{title}</div>
        {subtitle && <div className="text-xs text-neutral-400">{subtitle}</div>}
      </div>
      {snapshot && (
        <div className="absolute top-3 right-3 z-10 pointer-events-none text-right">
          <div className="text-xs uppercase tracking-wider text-neutral-500">queue</div>
          <div className="text-2xl font-mono font-semibold text-neutral-100 tabular-nums">
            {snapshot.vehicles.filter((v) => v.speed < HALT_SPEED_MPS).length}
          </div>
          <div className="text-[10px] text-neutral-500">
            phase {snapshot.phase} · {snapshot.phase_elapsed_s.toFixed(1)}s
          </div>
        </div>
      )}
      {snapshot && (
        <div className="absolute bottom-3 left-3 z-10 pointer-events-none">
          <PhaseBadge signalState={snapshot.signal_state} />
        </div>
      )}
      <DeckGL
        views={view}
        initialViewState={initialViewState}
        controller={true}
        layers={layers}
        getCursor={() => "default"}
        getTooltip={(info: PickingInfo) => {
          const obj = info.object as Vehicle | undefined;
          if (!obj || !("id" in obj)) return null;
          return {
            text: `${obj.id}\nspeed: ${obj.speed.toFixed(1)} m/s`,
            style: { backgroundColor: "#111", color: "#eee", fontSize: "11px" },
          };
        }}
      />
    </div>
  );
}
