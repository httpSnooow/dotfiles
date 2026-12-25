#!/usr/bin/env node
// Antigravity CLI custom status line — Zebar Pills (Rose Pine / Nebula palette)
// Source of truth: ~/.config/colors/palette.yaml
// Left/right flex layout with rounded Nerd Font caps, gradient context bar, and weekly quota.

import fs from "node:fs";
import path from "node:path";

const RESET = "\x1b[0m";

const RGB = {
  base:    [39, 46, 51],    // #272e33
  surface: [46, 56, 60],    // #2e383c
  overlay: [55, 65, 69],    // #374145
  muted:   [133, 146, 137], // #859289
  subtle:  [157, 169, 160], // #9da9a0
  text:    [211, 198, 170], // #d3c6aa
  rose:    [131, 192, 146], // #83c092
  iris:    [214, 153, 182], // #d699b6
  foam:    [127, 187, 179], // #7fbbb3
  pine:    [167, 192, 128],  // #a7c080
  gold:    [219, 188, 127], // #dbbc7f
  love:    [230, 126, 128], // #e67e80
};

const fg = ([r, g, b]) => `\x1b[38;2;${r};${g};${b}m`;
const bg = ([r, g, b]) => `\x1b[48;2;${r};${g};${b}m`;

const CAP_L = "\uE0B6"; // 
const CAP_R = "\uE0B4"; // 

function stripAnsi(str) {
  return str.replace(/\x1b\[[0-9;]*m/g, "");
}

function visibleLength(str) {
  return Array.from(stripAnsi(str)).length;
}

function lerpRgb(a, b, t) {
  const k = Math.max(0, Math.min(1, t));
  return [
    Math.round(a[0] + (b[0] - a[0]) * k),
    Math.round(a[1] + (b[1] - a[1]) * k),
    Math.round(a[2] + (b[2] - a[2]) * k),
  ];
}

// Smooth 3-stop gradient: Rose -> Gold -> Love
function gradientRgb(t) {
  const k = Math.max(0, Math.min(1, t));
  return k <= 0.5
    ? lerpRgb(RGB.rose, RGB.gold, k * 2)
    : lerpRgb(RGB.gold, RGB.love, (k - 0.5) * 2);
}

// Renders a rounded pill whose inner segments preserve the pill background cleanly.
function pill(innerParts, bgRgb = RGB.surface) {
  const items = innerParts.filter(Boolean);
  if (items.length === 0) return "";
  const bgCode = bg(bgRgb);
  const sep = `${bgCode}${fg(RGB.muted)} · `;
  const body = items.map((s) => `${bgCode}${s}`).join(sep);
  return `${fg(bgRgb)}${CAP_L}${bgCode} ${body}${bgCode} ${RESET}${fg(bgRgb)}${CAP_R}${RESET}`;
}

function readPayload() {
  try {
    const raw = fs.readFileSync(0, "utf8").trim();
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function stateSegment(state, confirmPending) {
  if (confirmPending || state === "reviewing") {
    return `${fg(RGB.gold)}λ ◆`;
  }
  switch (state) {
    case "working":
    case "tool_use":
    case "initializing":
    case "authenticating":
      return `${fg(RGB.iris)}λ ◌`;
    case "error":
      return `${fg(RGB.love)}λ ✕`;
    default:
      return `${fg(RGB.rose)}λ`;
  }
}

function vimSegment(vim) {
  if (!vim || !vim.mode) return null;
  switch (vim.mode) {
    case "INSERT":
      return `${fg(RGB.foam)}INS`;
    case "VISUAL":
      return `${fg(RGB.iris)}VIS`;
    case "VISUAL LINE":
      return `${fg(RGB.iris)}V·L`;
    default:
      return `${fg(RGB.rose)}NOR`;
  }
}

function modelSegment(model) {
  if (!model) return null;
  const raw = (model.display_name || model.id || "").trim();
  if (!raw) return null;
  const effort = model.effort ? model.effort.toLowerCase() : "";
  const hasEffort = effort && raw.toLowerCase().includes(`(${effort})`);
  return effort && !hasEffort
    ? `${fg(RGB.text)}${raw} ${fg(RGB.subtle)}(${effort})`
    : `${fg(RGB.text)}${raw}`;
}

function modeSegment(cycleMode) {
  if (!cycleMode) return null;
  switch (cycleMode) {
    case "auto":
      return `${fg(RGB.foam)}auto`;
    case "plan":
      return `${fg(RGB.iris)}plan`;
    case "accept-edits":
      return `${fg(RGB.gold)}edits`;
    default:
      return `${fg(RGB.subtle)}${cycleMode}`;
  }
}

function countersSegment(data) {
  const items = [];
  const runningSubagents = Array.isArray(data.subagents)
    ? data.subagents.filter((s) => s && s.status === "running").length
    : 0;
  if (runningSubagents > 0) items.push(`${fg(RGB.iris)}◇ ${runningSubagents}`);
  if (data.task_count > 0) items.push(`${fg(RGB.foam)}▸ ${data.task_count}`);
  if (data.artifact_count > 0) items.push(`${fg(RGB.rose)}◈ ${data.artifact_count}`);
  if (data.pending_input_count > 0) items.push(`${fg(RGB.gold)}…${data.pending_input_count}`);
  if (data.sandbox && data.sandbox.enabled) items.push(`${fg(RGB.pine)}sbx`);
  return items.length > 0 ? items.join(" ") : null;
}

// Fine gradient progress bar (Rose -> Gold -> Love)
function contextSegment(ctx, barWidth) {
  if (!ctx || typeof ctx.used_percentage !== "number" || Number.isNaN(ctx.used_percentage)) {
    return null;
  }
  const pct = Math.max(0, Math.min(100, ctx.used_percentage));
  const tipRgb = gradientRgb(pct / 100);
  const pctText = `${fg(tipRgb)}${Math.round(pct)}%`;

  if (barWidth <= 0) return pctText;

  const exact = (pct / 100) * barWidth;
  const full = Math.floor(exact);
  const hasHalf = exact - full >= 0.4 && full < barWidth;
  let bar = "";

  for (let i = 0; i < barWidth; i++) {
    const pos = barWidth > 1 ? i / (barWidth - 1) : pct / 100;
    if (i < full) {
      bar += `${fg(gradientRgb(pos))}━`;
    } else if (i === full && hasHalf) {
      bar += `${fg(gradientRgb(pos))}╸`;
    } else {
      bar += `${fg(RGB.muted)}─`;
    }
  }

  return `${bar} ${pctText}`;
}

function quotaSegment(quota) {
  if (!quota || typeof quota !== "object") return null;
  const entries = Object.entries(quota).filter(
    ([, v]) => v && !v.disabled && typeof v.remaining_fraction === "number"
  );
  if (entries.length === 0) return null;

  // Prefer weekly bucket if present; otherwise lowest remaining fraction.
  const weekly = entries.find(([k]) => k.toLowerCase().includes("week"));
  const chosen = weekly
    ? weekly[1]
    : entries.sort((a, b) => a[1].remaining_fraction - b[1].remaining_fraction)[0][1];

  const frac = Math.max(0, Math.min(1, chosen.remaining_fraction));
  const pct = Math.round(frac * 100);
  const glyph = frac >= 0.75 ? "●" : frac >= 0.5 ? "◕" : frac >= 0.25 ? "◒" : frac > 0 ? "◔" : "○";
  const color = frac >= 0.5 ? RGB.foam : frac >= 0.2 ? RGB.gold : RGB.love;
  return `${fg(color)}${glyph} ${fg(RGB.subtle)}${pct}%`;
}

function workspaceSegment(data) {
  const dir = data.workspace?.project_dir || data.workspace?.current_dir || data.cwd;
  if (!dir) return null;
  const folder = path.basename(dir) || dir;
  const vcs = data.vcs?.type ? `${fg(RGB.foam)}⎇ ` : "";
  return `${vcs}${fg(RGB.subtle)}${folder}`;
}

function buildLine(data, opts) {
  const leftPills = [
    pill([stateSegment(data.agent_state, Boolean(data.tool_confirmation_pending)), vimSegment(data.vim)], RGB.overlay),
    pill([modelSegment(data.model), modeSegment(data.cycle_mode)], RGB.surface),
    pill([countersSegment(data)], RGB.surface),
  ].filter(Boolean);

  const rightPills = [
    pill([
      contextSegment(data.context_window, opts.barWidth),
      opts.showQuota ? quotaSegment(data.quota) : null,
    ], RGB.surface),
    opts.showWorkspace ? pill([workspaceSegment(data)], RGB.surface) : "",
  ].filter(Boolean);

  const left = leftPills.join(" ");
  const right = rightPills.join(" ");
  return { left, right, total: visibleLength(left) + visibleLength(right) + (right ? 2 : 0) };
}

const data = readPayload();
const termWidth = Number(data.terminal_width) || 120;
const maxWidth = Math.max(40, termWidth - 2);

const presets = [
  { barWidth: 8, showQuota: true,  showWorkspace: true },
  { barWidth: 6, showQuota: true,  showWorkspace: true },
  { barWidth: 6, showQuota: true,  showWorkspace: false },
  { barWidth: 5, showQuota: false, showWorkspace: false },
  { barWidth: 0, showQuota: false, showWorkspace: false },
];

let chosen = buildLine(data, presets[presets.length - 1]);
for (const preset of presets) {
  const candidate = buildLine(data, preset);
  if (candidate.total <= maxWidth) {
    chosen = candidate;
    break;
  }
}

let output = chosen.left;
if (chosen.right) {
  const gap = Math.max(1, maxWidth - visibleLength(chosen.left) - visibleLength(chosen.right));
  output = `${chosen.left}${" ".repeat(gap)}${chosen.right}`;
}

process.stdout.write(`${output}\n`);
