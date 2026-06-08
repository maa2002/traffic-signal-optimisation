"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export type Vehicle = {
  id: string;
  x: number;
  y: number;
  heading: number;
  speed: number;
  /** SUMO vType id — "car", "truck", etc. */
  kind?: string;
};

export type SignalSnapshot = {
  vehicles: Vehicle[];
  queue: number;
  signal_state: string;
  phase: number;
  phase_elapsed_s: number;
};

export type SimFrame = {
  step: number;
  sim_time_s: number;
  baseline: SignalSnapshot;
  smart: SignalSnapshot;
  decisions: number;
  extensions: number;
  api_available: boolean;
  policy: string;
  improvements: { queue_reduction_pct: number; delay_reduction_pct: number };
};

export type WsStatus = "idle" | "connecting" | "ready" | "running" | "done" | "error";

export type StartOpts = {
  duration_s: number;
  policy: string;
  rush_hour?: boolean;
};

export type WsControls = {
  start: (opts: StartOpts) => void;
  stop: () => void;
  reset: () => void;
};

export type UseSimWebSocketOpts = {
  mode?: "live" | "mock";
};

type ServerMsg =
  | { type: "ready" }
  | ({ type: "frame" } & SimFrame)
  | { type: "done"; total_steps: number }
  | { type: "error"; message: string };

function defaultUrl(): string {
  // Allow build-time override for deployed environments (Railway, Vercel, etc).
  const fromEnv = process.env.NEXT_PUBLIC_WS_URL;
  if (fromEnv) return fromEnv;
  if (typeof window === "undefined") return "ws://localhost:8000/ws/sim";
  return `ws://${window.location.hostname}:8000/ws/sim`;
}

const MOCK_TICK_MS = 200;
const APPROACH_LEN = 200;

type MockVehicleState = {
  id: string;
  dir: "N" | "S" | "E" | "W";
  progress: number;
  speed: number;
};

function makeMockVehicles(seed: number, count: number): MockVehicleState[] {
  const out: MockVehicleState[] = [];
  const dirs: ("N" | "S" | "E" | "W")[] = ["N", "S", "E", "W"];
  for (let i = 0; i < count; i++) {
    const dir = dirs[(seed + i) % 4] as "N" | "S" | "E" | "W";
    out.push({
      id: `mock.${seed}.${i}`,
      dir,
      progress: ((i * 17 + seed * 7) % 100) / 100,
      speed: 8 + ((i * 3) % 8),
    });
  }
  return out;
}

function placeVehicle(v: MockVehicleState): Vehicle {
  const t = Math.max(0, Math.min(1, v.progress));
  const r = (t - 0.5) * 2 * APPROACH_LEN;
  switch (v.dir) {
    case "N":
      return { id: v.id, x: -3, y: r, heading: 180, speed: v.speed };
    case "S":
      return { id: v.id, x: 3, y: -r, heading: 0, speed: v.speed };
    case "E":
      return { id: v.id, x: -r, y: 3, heading: 90, speed: v.speed };
    case "W":
      return { id: v.id, x: r, y: -3, heading: 270, speed: v.speed };
  }
}

function mockSignalState(phase: number): string {
  // 12 controlled lanes for a 4-way 1-lane intersection (3 per approach, but we use 12 chars for clarity).
  // Phase 0: N/S green, Phase 1: amber, Phase 2: E/W green, Phase 3: amber.
  switch (phase % 4) {
    case 0:
      return "GGGrrrGGGrrr";
    case 1:
      return "yyyrrryyyrrr";
    case 2:
      return "rrrGGGrrrGGG";
    case 3:
      return "rrryyyrrryyy";
    default:
      return "rrrrrrrrrrrr";
  }
}

function buildMockFrame(step: number, policy: string): SimFrame {
  const t = step * 0.2;
  const baselinePhase = Math.floor(t / 15) % 4;
  const smartPhase = Math.floor(t / 11) % 4;

  const baselineVehStates = makeMockVehicles(step, 14).map((v) => ({
    ...v,
    progress: (v.progress + (t * v.speed * 0.001)) % 1,
  }));
  const smartVehStates = makeMockVehicles(step + 1, 14).map((v) => ({
    ...v,
    progress: (v.progress + (t * (v.speed + 1) * 0.001)) % 1,
  }));

  const baselineQueue = Math.max(0, Math.round(8 + 5 * Math.sin(t / 7)));
  const smartQueue = Math.max(0, Math.round(baselineQueue * 0.85));

  return {
    step,
    sim_time_s: t,
    baseline: {
      vehicles: baselineVehStates.map(placeVehicle),
      queue: baselineQueue,
      signal_state: mockSignalState(baselinePhase),
      phase: baselinePhase,
      phase_elapsed_s: t % 15,
    },
    smart: {
      vehicles: smartVehStates.map(placeVehicle),
      queue: smartQueue,
      signal_state: mockSignalState(smartPhase),
      phase: smartPhase,
      phase_elapsed_s: t % 11,
    },
    decisions: Math.floor(step / 20),
    extensions: Math.floor(step / 35),
    api_available: true,
    policy,
    improvements: {
      queue_reduction_pct: 12 + 4 * Math.sin(t / 9),
      delay_reduction_pct: 8 + 3 * Math.cos(t / 11),
    },
  };
}

export function useSimWebSocket(
  url?: string,
  opts: UseSimWebSocketOpts = {},
): {
  status: WsStatus;
  frame: SimFrame | null;
  error: string | null;
  controls: WsControls;
} {
  const mode = opts.mode ?? "live";
  const [status, setStatus] = useState<WsStatus>("idle");
  const [frame, setFrame] = useState<SimFrame | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Bumping `session` from stop() forces the useEffect below to tear down the
  // current WS and open a fresh one. We can't just close from a callback and
  // expect a reconnect — the effect only re-runs when its deps change.
  const [session, setSession] = useState(0);

  const wsRef = useRef<WebSocket | null>(null);
  const stoppedRef = useRef(false);
  const mockTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const mockStepRef = useRef(0);
  const mockPolicyRef = useRef<string>("max-pressure");
  const pendingStartRef = useRef<StartOpts | null>(null);

  useEffect(() => {
    if (mode === "mock") {
      setStatus("ready");
      return () => {
        if (mockTimerRef.current) clearInterval(mockTimerRef.current);
        mockTimerRef.current = null;
      };
    }

    const target = url ?? defaultUrl();
    setStatus("connecting");
    stoppedRef.current = false;
    const ws = new WebSocket(target);
    wsRef.current = ws;

    ws.onopen = () => {
      // ready will follow from server.
    };
    ws.onmessage = (ev) => {
      if (stoppedRef.current) return;
      let msg: ServerMsg;
      try {
        msg = JSON.parse(ev.data) as ServerMsg;
      } catch {
        return;
      }
      if (msg.type === "ready") {
        setStatus("ready");
        if (pendingStartRef.current) {
          ws.send(JSON.stringify({ action: "start", ...pendingStartRef.current }));
          pendingStartRef.current = null;
          setStatus("running");
        }
      } else if (msg.type === "frame") {
        const { type: _type, ...rest } = msg;
        void _type;
        setFrame(rest as SimFrame);
        // Only promote to "running" if we're still mid-stream — never resurrect
        // a terminal state. (The previous tautology here reverted "done" → "running"
        // on the next frame, defeating the Stop button.)
        setStatus((s) => (s === "done" || s === "error" ? s : "running"));
      } else if (msg.type === "done") {
        setStatus("done");
      } else if (msg.type === "error") {
        setError(msg.message);
        setStatus("error");
      }
    };
    ws.onerror = () => {
      if (stoppedRef.current) return;
      setError("websocket error");
      setStatus("error");
    };
    ws.onclose = () => {
      setStatus((s) =>
        stoppedRef.current ? "done" : s === "running" || s === "ready" ? "done" : s,
      );
    };

    return () => {
      ws.close();
      wsRef.current = null;
    };
    // `session` is included so stop() can force a reconnect by bumping it.
  }, [url, mode, session]);

  const start = useCallback(
    (o: StartOpts) => {
      setError(null);
      setFrame(null);

      if (mode === "mock") {
        mockPolicyRef.current = o.policy;
        mockStepRef.current = 0;
        if (mockTimerRef.current) clearInterval(mockTimerRef.current);
        const totalSteps = Math.max(1, Math.floor(o.duration_s / 0.2));
        setStatus("running");
        mockTimerRef.current = setInterval(() => {
          const step = mockStepRef.current++;
          if (step >= totalSteps) {
            if (mockTimerRef.current) clearInterval(mockTimerRef.current);
            mockTimerRef.current = null;
            setStatus("done");
            return;
          }
          setFrame(buildMockFrame(step, mockPolicyRef.current));
        }, MOCK_TICK_MS);
        return;
      }

      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        // Either we never connected or stop() closed it. Queue the start opts;
        // the onmessage("ready") handler will fire them once a fresh WS is up.
        pendingStartRef.current = o;
        // CONNECTING will become OPEN on its own → no reconnect needed.
        // CLOSED or CLOSING leaves the queued opts stranded → bump session
        // to tear down the dead socket and open a fresh one. (CLOSING is the
        // race when the user clicks Stop then Start within ms; without this
        // the pendingStart never fires.)
        if (
          !ws ||
          ws.readyState === WebSocket.CLOSED ||
          ws.readyState === WebSocket.CLOSING
        ) {
          setSession((s) => s + 1);
        }
        return;
      }
      ws.send(JSON.stringify({ action: "start", ...o }));
      setStatus("running");
    },
    [mode],
  );

  const stop = useCallback(() => {
    if (mode === "mock") {
      if (mockTimerRef.current) clearInterval(mockTimerRef.current);
      mockTimerRef.current = null;
      setStatus("done");
      return;
    }
    // Tear the socket down — the server cannot consume {action:"stop"} mid-
    // stream (its handler is blocked on stream_paired_sim), so the only way
    // to actually halt the frame firehose is to close. The server will see
    // the disconnect and run its finally cleanup.
    stoppedRef.current = true;
    pendingStartRef.current = null;
    const ws = wsRef.current;
    wsRef.current = null;
    if (ws) {
      ws.close();
    }
    setStatus("done");
  }, [mode]);

  const reset = useCallback(() => {
    if (mode === "mock") {
      if (mockTimerRef.current) clearInterval(mockTimerRef.current);
      mockTimerRef.current = null;
      mockStepRef.current = 0;
      setFrame(null);
      setError(null);
      setStatus("ready");
      return;
    }
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "reset" }));
    }
    setFrame(null);
    setError(null);
    setStatus("ready");
  }, [mode]);

  return { status, frame, error, controls: { start, stop, reset } };
}
