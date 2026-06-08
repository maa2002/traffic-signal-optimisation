#!/usr/bin/env node
// Minimal smoke test for the /ws/sim wire contract.
// Usage: node web/scripts/test-ws-client.mjs [ws://host:port/ws/sim]
//
// Requires Node 22+ (built-in WebSocket). Connects, sends a start frame,
// prints the first 5 frames and exits.

const url = process.argv[2] ?? "ws://localhost:8000/ws/sim";
const DURATION_S = 5;

const ws = new WebSocket(url);
let framesSeen = 0;
const MAX_FRAMES = 5;

const timeout = setTimeout(() => {
  console.error(`timeout waiting for ${MAX_FRAMES} frames`);
  process.exit(2);
}, 15000);

ws.addEventListener("open", () => {
  console.log(`open ${url}`);
});

ws.addEventListener("message", (ev) => {
  const msg = JSON.parse(ev.data.toString());
  if (msg.type === "ready") {
    console.log("ready -> sending start");
    ws.send(
      JSON.stringify({
        action: "start",
        duration_s: DURATION_S,
        policy: "max-pressure",
        rush_hour: true,
      }),
    );
  } else if (msg.type === "frame") {
    framesSeen++;
    console.log(
      `frame ${framesSeen}: step=${msg.step} t=${msg.sim_time_s}s ` +
        `baseline.veh=${msg.baseline.vehicles.length} smart.veh=${msg.smart.vehicles.length} ` +
        `q_red=${msg.improvements.queue_reduction_pct.toFixed(1)}%`,
    );
    if (framesSeen >= MAX_FRAMES) {
      clearTimeout(timeout);
      ws.close();
      process.exit(0);
    }
  } else if (msg.type === "done") {
    console.log(`done total_steps=${msg.total_steps}`);
    clearTimeout(timeout);
    process.exit(framesSeen > 0 ? 0 : 3);
  } else if (msg.type === "error") {
    console.error(`server error: ${msg.message}`);
    clearTimeout(timeout);
    process.exit(4);
  }
});

ws.addEventListener("error", (ev) => {
  console.error("ws error", ev);
  clearTimeout(timeout);
  process.exit(5);
});

ws.addEventListener("close", () => {
  console.log("closed");
});
