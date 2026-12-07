#!/usr/bin/env node
// Antigravity CLI custom window title — minimalist plain-text format
// Reads session state JSON from stdin and outputs a single clean line.

import fs from "node:fs";
import path from "node:path";

function readPayload() {
  try {
    const raw = fs.readFileSync(0, "utf8").trim();
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function stateGlyph(state, confirmPending) {
  if (confirmPending || state === "reviewing") return "◆";
  switch (state) {
    case "working":
    case "tool_use":
    case "initializing":
    case "authenticating":
      return "◌";
    case "error":
      return "✕";
    default:
      return "●";
  }
}

const data = readPayload();
const glyph = stateGlyph(data.agent_state, Boolean(data.tool_confirmation_pending));
const dir = data.workspace?.project_dir || data.workspace?.current_dir || data.cwd;
const folder = dir ? path.basename(dir) || dir : "agy";

const convTitle = (data.conversation_title || "").trim();
const shortTitle = convTitle.length > 32 ? `${convTitle.slice(0, 31)}…` : convTitle;

const output = shortTitle
  ? `${glyph} λ ${folder} · ${shortTitle}`
  : `${glyph} λ ${folder}`;

process.stdout.write(`${output}\n`);
