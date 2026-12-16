import { execFileSync } from "node:child_process";

const run = (args) =>
  execFileSync("komorebic-no-console", args, {
    encoding: "utf8",
    windowsHide: true,
  });

try {
  const state = JSON.parse(run(["state"]));
  const mon = state.monitors.elements[state.monitors.focused];
  const ws = mon?.workspaces?.elements[mon.workspaces.focused];
  if (!ws) process.exit(0);

  if (ws.maximized_window) {
    run(["toggle-maximize"]);
  } else if (ws.monocle_container) {
    run(["toggle-monocle"]);
  } else if (
    ws.layer === "Floating" &&
    (ws.floating_windows?.elements?.length ?? 0) > 0
  ) {
    run(["toggle-float"]);
  } else {
    run(["manage"]);
  }
} catch {
  // ignore if komorebi is unavailable
}
