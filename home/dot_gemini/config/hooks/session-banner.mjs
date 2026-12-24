#!/usr/bin/env node
// Antigravity SessionStart visual hook — minimalist header (user_markdown only, 0 tokens to model)

import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";

function readInput() {
  try {
    const raw = fs.readFileSync(0, "utf8").trim();
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function getGitInfo(dir) {
  if (!dir) return null;
  try {
    const out = execFileSync("git", ["-C", dir, "status", "--porcelain=v1", "-b"], {
      encoding: "utf8",
      timeout: 1200,
      windowsHide: true,
      stdio: ["ignore", "pipe", "ignore"],
    });
    const lines = out.split(/\r?\n/).filter(Boolean);
    if (lines.length === 0) return null;
    const header = lines[0].replace(/^##\s*/, "");
    const branch = header.split("...")[0].replace(/^No commits yet on\s+/, "").trim();
    const dirtyCount = lines.length - 1;
    return { branch: branch || "HEAD", dirtyCount };
  } catch {
    return null;
  }
}

const input = readInput();
const dir = (Array.isArray(input.workspacePaths) && input.workspacePaths[0]) || input.cwd || "";
const folder = dir ? path.basename(dir) || dir : "antigravity";
const git = getGitInfo(dir);

const segments = [`\`λ\` **${folder}**`];
if (git) {
  segments.push(`\`⎇ ${git.branch}\``);
  segments.push(git.dirtyCount > 0 ? `\`~${git.dirtyCount}\`` : "*clean*");
}

const output = {
  injectSteps: [
    {
      systemMessage: {
        systemMessage: "",
        metadata: {
          user_markdown: segments.join(" · "),
        },
      },
    },
  ],
};

process.stdout.write(`${JSON.stringify(output)}\n`);
