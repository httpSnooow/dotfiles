/* ============================================================================
 * VS Code Smear Cursor — Fisica Critically-Damped estilo Neovide / smear-cursor.nvim
 * Carregado via "custom-ui-style.external.imports"
 *
 * Referencias aplicadas:
 *   - Neovide (neovide/neovide): critically damped 4-corner spring +
 *     shortAnimationLength (0.04s) para digitacao responsiva + trailSize (0.8)
 *   - LengineerC/vscode-neovide-cursor & qwreey: animacao 0.10s / 0.04s em canvas HiDPI
 *   - sphamba/smear-cursor.nvim & r/neovim: presets (neovide, snappy, smear, subtle),
 *     scroll_buffer_space, smear entre splits e Editor <-> Terminal (Ctrl+')
 *   - Paleta Rose Pine x Nebula alinhada com custom.css e cursor.lua
 *
 * Apos editar este arquivo, execute: "Custom UI Style: Reload" (Ctrl+Shift+P)
 * ============================================================================ */

(() => {
  if (window.__vscodeSmearCursorLoaded) return;
  window.__vscodeSmearCursorLoaded = true;

  // --------------------------------------------------------------------------
  // Presets populares da comunidade (Neovide / r/neovim / smear-cursor.nvim)
  //   "neovide" -> Equilibrio mais popular (Neovide + r/neovim + vscode-neovide-cursor)
  //   "snappy"  -> Preset "Faster smear" do smear-cursor.nvim (super rapido)
  //   "smear"   -> Cauda mais longa e elastica (Neovide default 0.135s / seu cursor.lua)
  //   "subtle"  -> Discreto estilo Kitty cursor_trail / Zed
  // --------------------------------------------------------------------------
  const PRESETS = {
    neovide: {
      animationLength: 0.10,       // Saltos normais (w, b, j, k, G, splits, terminal)
      shortAnimationLength: 0.04,  // Digitacao / passos curtos de 1-2 chars
      trailSize: 0.80,             // [0..1] frente instantanea + cauda marcada
      trailingExponent: 1.5,       // Curva de atraso dos cantos em diagonais
      maxLengthPx: 380,            // Limite de estiramento em saltos gigantes no editor
      maxLengthInsertPx: 140,      // Limite no modo Insert
      maxLengthCrossPanePx: 750,   // Limite maior ao saltar entre Editor <-> Terminal / splits
    },
    snappy: {
      animationLength: 0.065,
      shortAnimationLength: 0.03,
      trailSize: 0.72,
      trailingExponent: 1.35,
      maxLengthPx: 300,
      maxLengthInsertPx: 110,
      maxLengthCrossPanePx: 650,
    },
    smear: {
      animationLength: 0.135,
      shortAnimationLength: 0.05,
      trailSize: 0.85,
      trailingExponent: 1.6,
      maxLengthPx: 460,
      maxLengthInsertPx: 170,
      maxLengthCrossPanePx: 850,
    },
    subtle: {
      animationLength: 0.055,
      shortAnimationLength: 0.025,
      trailSize: 0.55,
      trailingExponent: 1.25,
      maxLengthPx: 220,
      maxLengthInsertPx: 90,
      maxLengthCrossPanePx: 500,
    },
  };

  const ACTIVE_PRESET = "neovide";

  const CONFIG = {
    ...PRESETS[ACTIVE_PRESET],
    // Distancia minima (px) para disparar smear (1px = inclui saltos de 1 caractere)
    minDistancePx: 1,
    // Criterios de parada para zerar CPU em idle
    stopDistancePx: 0.35,
    stopVelocityPxPerSec: 6,
    // Suporte a multi-cursor (Ctrl+D / Alt+Click / Visual Block)
    maxCursors: 16,
    // Cores por modo Neovim + Terminal (bloco nitido sem glow estilo WezTerm)
    colors: {
      block: { rgb: [190, 163, 199], glow: null, glowBlur: 0 },                                  // --rp-rose
      line: { rgb: [156, 207, 216], glow: "rgba(156, 207, 216, 0.26)", glowBlur: 4 },            // --rp-foam
      underline: { rgb: [235, 111, 146], glow: "rgba(235, 111, 146, 0.24)", glowBlur: 4 }        // --rp-love
    },
    // Pausa visual quando Quick Open / Command Palette esta aberto
    hideOnQuickInput: true,
  };

  // --------------------------------------------------------------------------
  // Canvas overlay HiDPI (zero custo de CPU em idle)
  // --------------------------------------------------------------------------
  let canvas = null;
  let ctx = null;
  let dpr = window.devicePixelRatio || 1;
  let viewWidth = window.innerWidth;
  let viewHeight = window.innerHeight;

  function ensureCanvas() {
    if (canvas && canvas.isConnected) return true;
    if (!document.body) return false;

    canvas = document.createElement("canvas");
    canvas.id = "vscode-smear-cursor-canvas";
    Object.assign(canvas.style, {
      position: "fixed",
      inset: "0",
      width: "100vw",
      height: "100vh",
      pointerEvents: "none",
      zIndex: "30",
    });
    document.body.appendChild(canvas);
    ctx = canvas.getContext("2d");
    resizeCanvas();
    return true;
  }

  function resizeCanvas() {
    if (!canvas || !ctx) return;
    dpr = window.devicePixelRatio || 1;
    viewWidth = window.innerWidth;
    viewHeight = window.innerHeight;
    canvas.width = Math.round(viewWidth * dpr);
    canvas.height = Math.round(viewHeight * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function clearCanvas() {
    if (!ctx) return;
    ctx.clearRect(0, 0, viewWidth, viewHeight);
  }

  // --------------------------------------------------------------------------
  // Geometria, convex hull e mola criticamente amortecida (Neovide exact ODE)
  // --------------------------------------------------------------------------
  function rectToCorners(rect) {
    return [
      { x: rect.left, y: rect.top },
      { x: rect.right, y: rect.top },
      { x: rect.right, y: rect.bottom },
      { x: rect.left, y: rect.bottom },
    ];
  }

  function cornersCenter(corners) {
    return {
      x: (corners[0].x + corners[1].x + corners[2].x + corners[3].x) * 0.25,
      y: (corners[0].y + corners[1].y + corners[2].y + corners[3].y) * 0.25,
    };
  }

  // Solucao analitica exata da mola criticamente amortecida (zeta = 1.0)
  function stepCriticallyDamped(pos, vel, target, durationSec, dtSec) {
    if (durationSec <= 0.002) {
      return { pos: target, vel: 0 };
    }
    const omega = 6.0 / durationSec;
    const x0 = pos - target;
    const exp = Math.exp(-omega * dtSec);
    const a = vel + omega * x0;
    const newX = exp * (x0 + a * dtSec);
    const newV = exp * (vel - a * omega * dtSec);
    return { pos: target + newX, vel: newV };
  }

  // Andrew's monotone chain convex hull (evita auto-intersecao em reversoes rapidas)
  function convexHull(points) {
    const pts = points
      .map((p) => ({ x: p.x, y: p.y }))
      .sort((a, b) => (a.x === b.x ? a.y - b.y : a.x - b.x));

    if (pts.length <= 2) return pts;

    const cross = (o, a, b) =>
      (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);

    const lower = [];
    for (const p of pts) {
      while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) {
        lower.pop();
      }
      lower.push(p);
    }

    const upper = [];
    for (let i = pts.length - 1; i >= 0; i--) {
      const p = pts[i];
      while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) {
        upper.pop();
      }
      upper.push(p);
    }

    upper.pop();
    lower.pop();
    return lower.concat(upper);
  }

  function parseCssRgb(cssColor) {
    if (!cssColor) return null;
    const match = cssColor.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/);
    if (!match) return null;
    return [Number(match[1]), Number(match[2]), Number(match[3])];
  }

  function isQuickInputVisible() {
    if (!CONFIG.hideOnQuickInput) return false;
    const el = document.querySelector(".quick-input-widget");
    if (!el) return false;
    return el.style.display !== "none" && !el.classList.contains("quick-input-widget-closing");
  }

  // --------------------------------------------------------------------------
  // Leitura do cursor ativo: Terminal Integrado (xterm.js) OU Monaco Editor
  // --------------------------------------------------------------------------
  function getActiveTerminalSnapshot() {
    const activeEl = document.activeElement;
    let xterm = activeEl ? activeEl.closest(".xterm") : null;
    if (!xterm) {
      xterm = document.querySelector(".xterm.focus");
    }
    if (!xterm) return null;

    const screen = xterm.querySelector(".xterm-screen") || xterm;
    const screenRect = screen.getBoundingClientRect();
    if (screenRect.width <= 0 || screenRect.height <= 0) return null;

    // 1) DOM renderer (terminal.integrated.gpuAcceleration = "off"): .xterm-cursor
    let cursorRect = null;
    let mode = "block";
    const domCursor = xterm.querySelector(".xterm-cursor, .terminal-cursor");
    if (domCursor) {
      const style = window.getComputedStyle(domCursor);
      if (style.visibility !== "hidden" && style.display !== "none") {
        const r = domCursor.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
          cursorRect = r;
          if (domCursor.classList.contains("xterm-cursor-bar")) mode = "line";
          else if (domCursor.classList.contains("xterm-cursor-underline")) mode = "underline";
        }
      }
    }

    // 2) Fallback: helper textarea caso esteja posicionada dentro da tela (IME/WebGL)
    if (!cursorRect) {
      const helper = xterm.querySelector(".xterm-helper-textarea");
      if (helper) {
        const r = helper.getBoundingClientRect();
        const insideScreen =
          r.left >= screenRect.left - 2 &&
          r.left <= screenRect.right + 2 &&
          r.top >= screenRect.top - 2 &&
          r.top <= screenRect.bottom + 2;
        if (insideScreen) {
          const fontSize = parseFloat(window.getComputedStyle(screen).fontSize) || 14;
          const w = r.width > 2 ? r.width : Math.round(fontSize * 0.6);
          const h = r.height > 2 ? r.height : Math.round(fontSize * 1.25);
          cursorRect = {
            left: r.left,
            top: r.top,
            right: r.left + w,
            bottom: r.top + h,
            width: w,
            height: h,
          };
        }
      }
    }

    if (!cursorRect) return null;

    const paletteColor = CONFIG.colors[mode] || CONFIG.colors.block;
    const observeTarget = xterm.querySelector(".xterm-rows") || xterm;

    return {
      kind: "terminal",
      host: xterm,
      observeTarget,
      cursors: [cursorRect],
      mode,
      rgb: paletteColor.rgb,
      glow: paletteColor.glow,
      glowBlur: paletteColor.glowBlur,
      scrollOffsetX: 0,
      scrollOffsetY: 0,
      clipRect: screenRect,
    };
  }

  function getActiveEditorSnapshot() {
    const editor = document.querySelector(".editor-instance .monaco-editor.focused");
    if (!editor) return null;

    const layer = editor.querySelector(".cursors-layer");
    if (!layer) return null;

    const cursorEls = layer.querySelectorAll(".cursor");
    if (!cursorEls.length) return null;

    let mode = "block";
    if (layer.classList.contains("cursor-line-style")) {
      mode = "line";
    } else if (layer.classList.contains("cursor-underline-style")) {
      mode = "underline";
    }

    const cursors = [];
    const limit = Math.min(cursorEls.length, CONFIG.maxCursors);
    let computedFallbackRgb = null;

    for (let i = 0; i < limit; i++) {
      const el = cursorEls[i];
      const style = window.getComputedStyle(el);
      if (style.visibility === "hidden" || style.display === "none") continue;
      const rect = el.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) continue;
      if (!computedFallbackRgb) {
        computedFallbackRgb = parseCssRgb(style.backgroundColor);
      }
      cursors.push(rect);
    }

    if (!cursors.length) return null;

    const paletteColor = CONFIG.colors[mode] || CONFIG.colors.block;
    const rgb = paletteColor.rgb || computedFallbackRgb || [190, 163, 199];
    const glow = paletteColor.glow ?? null;
    const glowBlur = paletteColor.glowBlur ?? 0;

    // Offset de scroll em buffer-space (equivalente a scroll_buffer_space = true)
    const linesContent = editor.querySelector(".lines-content");
    const editorRect = editor.getBoundingClientRect();
    let scrollOffsetX = 0;
    let scrollOffsetY = 0;
    if (linesContent) {
      const lcRect = linesContent.getBoundingClientRect();
      scrollOffsetX = lcRect.left - editorRect.left;
      scrollOffsetY = lcRect.top - editorRect.top;
    }

    const scrollable = editor.querySelector(".monaco-scrollable-element.editor-scrollable");
    const clipRect = (scrollable || editor).getBoundingClientRect();

    return {
      kind: "editor",
      host: editor,
      observeTarget: layer,
      cursors,
      mode,
      rgb,
      glow,
      glowBlur,
      scrollOffsetX,
      scrollOffsetY,
      clipRect,
    };
  }

  function getActiveTargetSnapshot() {
    return getActiveTerminalSnapshot() || getActiveEditorSnapshot();
  }

  // --------------------------------------------------------------------------
  // Estado por cursor + atribuicao de duracao por canto (Neovide corner rank)
  // --------------------------------------------------------------------------
  function createCursorState(rect) {
    const corners = rectToCorners(rect);
    return {
      current: corners.map((p) => ({ x: p.x, y: p.y })),
      target: corners.map((p) => ({ x: p.x, y: p.y })),
      vel: [
        { x: 0, y: 0 },
        { x: 0, y: 0 },
        { x: 0, y: 0 },
        { x: 0, y: 0 },
      ],
      durations: [
        CONFIG.animationLength,
        CONFIG.animationLength,
        CONFIG.animationLength,
        CONFIG.animationLength,
      ],
      maxDist: 0,
      maxVel: 0,
    };
  }

  function assignCornerDurations(state, newTarget, mode, rect, isCrossPane) {
    const oldC = cornersCenter(state.current);
    const newC = cornersCenter(newTarget);
    const dx = newC.x - oldC.x;
    const dy = newC.y - oldC.y;
    const dist = Math.hypot(dx, dy);

    const approxCharWidth = Math.max(rect.height * 0.55, rect.width, 8);
    const isShortHorizontal =
      !isCrossPane &&
      Math.abs(dy) < rect.height * 0.5 &&
      Math.abs(dx) <= approxCharWidth * 2.4;

    const baseLength = isShortHorizontal
      ? CONFIG.shortAnimationLength
      : CONFIG.animationLength;

    const leadLength = Math.max(0.008, baseLength * (1 - CONFIG.trailSize));
    const trailLength = baseLength;

    if (dist < 0.001) {
      state.durations = [leadLength, leadLength, leadLength, leadLength];
      return;
    }

    const ux = dx / dist;
    const uy = dy / dist;

    // Projeta cada canto na direcao do movimento (leading = 1, trailing = 0)
    const projs = newTarget.map((c) => (c.x - newC.x) * ux + (c.y - newC.y) * uy);
    let minP = Infinity;
    let maxP = -Infinity;
    for (const p of projs) {
      if (p < minP) minP = p;
      if (p > maxP) maxP = p;
    }
    const span = maxP - minP;

    state.durations = projs.map((p) => {
      const rank = span > 0.001 ? (p - minP) / span : 1;
      const lagFactor = Math.pow(Math.max(0, Math.min(1, 1 - rank)), CONFIG.trailingExponent);
      return leadLength + (trailLength - leadLength) * lagFactor;
    });

    const maxLen = isCrossPane
      ? CONFIG.maxLengthCrossPanePx
      : mode === "line"
        ? CONFIG.maxLengthInsertPx
        : CONFIG.maxLengthPx;

    if (dist > maxLen) {
      const shiftScale = (dist - maxLen) / dist;
      const sx = dx * shiftScale;
      const sy = dy * shiftScale;
      for (let i = 0; i < 4; i++) {
        state.current[i].x += sx;
        state.current[i].y += sy;
      }
    }
  }

  let cursorStates = [];
  let lastHost = null;
  let lastKind = null;
  let lastScrollX = 0;
  let lastScrollY = 0;
  let crossPaneTransition = false;
  let crossWorkbenchTransition = false;
  let activeColor = CONFIG.colors.block;
  let activeClipRect = null;
  let animating = false;
  let rafId = null;
  let lastFrameTime = 0;
  let idleFrames = 0;

  function syncFromDom() {
    if (isQuickInputVisible()) {
      clearCanvas();
      return { valid: false, changed: false };
    }

    const snap = getActiveTargetSnapshot();
    if (!snap) {
      clearCanvas();
      return { valid: false, changed: false };
    }

    activeColor = { rgb: snap.rgb, glow: snap.glow, glowBlur: snap.glowBlur };

    if (!cursorStates.length) {
      cursorStates = snap.cursors.map(createCursorState);
      lastHost = snap.host;
      lastKind = snap.kind;
      lastScrollX = snap.scrollOffsetX;
      lastScrollY = snap.scrollOffsetY;
      activeClipRect = snap.clipRect;
      crossPaneTransition = false;
      crossWorkbenchTransition = false;
      return { valid: true, changed: false };
    }

    const switchedHost = snap.host !== lastHost;

    if (!switchedHost) {
      // Compensa scroll em buffer-space no editor (evita smear falso no scroll)
      if (snap.kind === "editor") {
        const dScrollX = snap.scrollOffsetX - lastScrollX;
        const dScrollY = snap.scrollOffsetY - lastScrollY;
        if (Math.abs(dScrollX) > 0.01 || Math.abs(dScrollY) > 0.01) {
          for (const st of cursorStates) {
            for (let i = 0; i < 4; i++) {
              st.current[i].x += dScrollX;
              st.current[i].y += dScrollY;
              st.target[i].x += dScrollX;
              st.target[i].y += dScrollY;
            }
          }
        }
        lastScrollX = snap.scrollOffsetX;
        lastScrollY = snap.scrollOffsetY;
      }
      activeClipRect = snap.clipRect;
    } else {
      // Salto entre splits OU entre Editor <-> Terminal (ex: Ctrl+')
      const switchedKind = snap.kind !== lastKind;
      lastHost = snap.host;
      lastKind = snap.kind;
      lastScrollX = snap.scrollOffsetX;
      lastScrollY = snap.scrollOffsetY;
      crossPaneTransition = true;
      crossWorkbenchTransition = switchedKind || snap.kind === "terminal";

      if (crossWorkbenchTransition) {
        const workbench = document.querySelector(".monaco-workbench");
        activeClipRect = workbench ? workbench.getBoundingClientRect() : null;
      } else {
        const partEditor = document.querySelector(".part.editor");
        activeClipRect = partEditor ? partEditor.getBoundingClientRect() : snap.clipRect;
      }
    }

    // Ajusta quantidade de cursores (multi-cursor dinamico)
    while (cursorStates.length < snap.cursors.length) {
      cursorStates.push(createCursorState(snap.cursors[cursorStates.length]));
    }
    if (cursorStates.length > snap.cursors.length) {
      cursorStates.length = snap.cursors.length;
    }

    let anyChanged = false;
    for (let c = 0; c < snap.cursors.length; c++) {
      const st = cursorStates[c];
      const rect = snap.cursors[c];
      const newTarget = rectToCorners(rect);

      let maxTargetDelta = 0;
      for (let i = 0; i < 4; i++) {
        const d = Math.hypot(newTarget[i].x - st.target[i].x, newTarget[i].y - st.target[i].y);
        if (d > maxTargetDelta) maxTargetDelta = d;
      }

      if (maxTargetDelta >= CONFIG.minDistancePx) {
        anyChanged = true;
        assignCornerDurations(st, newTarget, snap.mode, rect, switchedHost);
        st.target = newTarget;
      } else {
        st.target = newTarget;
      }
    }

    if (anyChanged) idleFrames = 0;
    return { valid: true, changed: anyChanged };
  }

  function renderAllSmears() {
    clearCanvas();
    if (!ctx || !cursorStates.length) return;

    const [r, g, b] = activeColor.rgb;
    let clip = activeClipRect;
    if (crossWorkbenchTransition) {
      clip = document.querySelector(".monaco-workbench")?.getBoundingClientRect() || null;
    } else if (crossPaneTransition) {
      clip = document.querySelector(".part.editor")?.getBoundingClientRect() || activeClipRect;
    }

    ctx.save();
    if (clip) {
      ctx.beginPath();
      ctx.rect(clip.left, clip.top, clip.width, clip.height);
      ctx.clip();
    }

    if (activeColor.glow && activeColor.glowBlur > 0) {
      ctx.shadowColor = activeColor.glow;
      ctx.shadowBlur = activeColor.glowBlur;
    } else {
      ctx.shadowColor = "transparent";
      ctx.shadowBlur = 0;
    }

    for (const st of cursorStates) {
      if (st.maxDist <= CONFIG.stopDistancePx) continue;

      const hull = convexHull(st.current);
      if (hull.length < 3) continue;

      const tailC = cornersCenter(st.current);
      const headC = cornersCenter(st.target);
      const dist = Math.hypot(headC.x - tailC.x, headC.y - tailC.y);

      let gradStart = tailC;
      if (dist > 0.5) {
        const ux = (headC.x - tailC.x) / dist;
        const uy = (headC.y - tailC.y) / dist;
        let minProj = Infinity;
        for (const p of hull) {
          const proj = (p.x - headC.x) * ux + (p.y - headC.y) * uy;
          if (proj < minProj) {
            minProj = proj;
            gradStart = p;
          }
        }
      }

      if (Math.hypot(headC.x - gradStart.x, headC.y - gradStart.y) > 2) {
        const grad = ctx.createLinearGradient(gradStart.x, gradStart.y, headC.x, headC.y);
        grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0.10)`);
        grad.addColorStop(0.45, `rgba(${r}, ${g}, ${b}, 0.55)`);
        grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0.88)`);
        ctx.fillStyle = grad;
      } else {
        ctx.fillStyle = `rgba(${r}, ${g}, ${b}, 0.84)`;
      }

      ctx.beginPath();
      ctx.moveTo(hull[0].x, hull[0].y);
      for (let i = 1; i < hull.length; i++) {
        ctx.lineTo(hull[i].x, hull[i].y);
      }
      ctx.closePath();
      ctx.fill();
    }

    ctx.restore();
  }

  function tick(now) {
    rafId = null;

    if (!ensureCanvas()) {
      animating = false;
      return;
    }

    const dtSec = Math.min(0.05, Math.max(0.001, (now - lastFrameTime) / 1000));
    lastFrameTime = now;

    const { valid, changed } = syncFromDom();
    if (!valid || !cursorStates.length) {
      clearCanvas();
      // Mantem alguns frames enquanto o painel do terminal abre (Ctrl+')
      idleFrames++;
      if (idleFrames >= 16) {
        animating = false;
        return;
      }
      rafId = window.requestAnimationFrame(tick);
      return;
    }

    let globalMaxDist = 0;
    let globalMaxVel = 0;

    for (const st of cursorStates) {
      let maxDist = 0;
      let maxVel = 0;
      for (let i = 0; i < 4; i++) {
        const rx = stepCriticallyDamped(
          st.current[i].x,
          st.vel[i].x,
          st.target[i].x,
          st.durations[i],
          dtSec
        );
        const ry = stepCriticallyDamped(
          st.current[i].y,
          st.vel[i].y,
          st.target[i].y,
          st.durations[i],
          dtSec
        );
        st.current[i].x = rx.pos;
        st.current[i].y = ry.pos;
        st.vel[i].x = rx.vel;
        st.vel[i].y = ry.vel;

        const rem = Math.hypot(st.target[i].x - rx.pos, st.target[i].y - ry.pos);
        const spd = Math.hypot(rx.vel, ry.vel);
        if (rem > maxDist) maxDist = rem;
        if (spd > maxVel) maxVel = spd;
      }
      st.maxDist = maxDist;
      st.maxVel = maxVel;
      if (maxDist > globalMaxDist) globalMaxDist = maxDist;
      if (maxVel > globalMaxVel) globalMaxVel = maxVel;
    }

    if (
      globalMaxDist <= CONFIG.stopDistancePx &&
      globalMaxVel <= CONFIG.stopVelocityPxPerSec &&
      !changed
    ) {
      for (const st of cursorStates) {
        for (let i = 0; i < 4; i++) {
          st.current[i].x = st.target[i].x;
          st.current[i].y = st.target[i].y;
          st.vel[i].x = 0;
          st.vel[i].y = 0;
        }
        st.maxDist = 0;
        st.maxVel = 0;
      }
      crossPaneTransition = false;
      crossWorkbenchTransition = false;
      clearCanvas();
      idleFrames++;
      // Mantem frames de folga para latencia async (vscode-neovim / terminal)
      if (idleFrames >= 10) {
        animating = false;
        return;
      }
    } else {
      idleFrames = 0;
      renderAllSmears();
    }

    rafId = window.requestAnimationFrame(tick);
  }

  function wakeUp() {
    idleFrames = 0;
    if (!observedTarget || !observedTarget.isConnected) {
      attachCursorObserver();
    }
    if (animating) return;
    if (!ensureCanvas()) return;
    animating = true;
    lastFrameTime = performance.now();
    rafId = window.requestAnimationFrame(tick);
  }

  // --------------------------------------------------------------------------
  // Observadores leves (acordam o loop apenas quando o cursor se move)
  // --------------------------------------------------------------------------
  let cursorObserver = null;
  let observedTarget = null;

  function attachCursorObserver() {
    const snap = getActiveTargetSnapshot();
    if (!snap) return;
    if (snap.observeTarget === observedTarget) return;

    if (cursorObserver) {
      cursorObserver.disconnect();
    }

    observedTarget = snap.observeTarget;
    cursorObserver = new MutationObserver(() => {
      wakeUp();
    });

    cursorObserver.observe(observedTarget, {
      attributes: true,
      subtree: true,
      childList: true,
      attributeFilter: ["style", "class"],
    });

    wakeUp();
  }

  function bootstrap() {
    ensureCanvas();
    attachCursorObserver();

    // Observa mudancas de foco sem subtree MutationObserver global no .monaco-workbench
    let delayedAttachTimer = null;
    const scheduleAttach = (delayMs = 80) => {
      if (delayedAttachTimer) clearTimeout(delayedAttachTimer);
      delayedAttachTimer = setTimeout(() => {
        delayedAttachTimer = null;
        attachCursorObserver();
      }, delayMs);
    };

    window.addEventListener("resize", resizeCanvas, { passive: true });
    window.addEventListener("keydown", wakeUp, { capture: true, passive: true });
    window.addEventListener("mousedown", wakeUp, { capture: true, passive: true });
    window.addEventListener("mouseup", wakeUp, { capture: true, passive: true });
    window.addEventListener("wheel", wakeUp, { capture: true, passive: true });
    window.addEventListener(
      "focusin",
      () => {
        attachCursorObserver();
        if (!observedTarget || !observedTarget.isConnected) {
          scheduleAttach(120);
        }
        wakeUp();
      },
      { capture: true, passive: true }
    );
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) scheduleAttach(80);
    });

    // Fallback leve no boot ate o primeiro editor montar
    const waitInitialEditor = (attempts = 0) => {
      attachCursorObserver();
      if (observedTarget && observedTarget.isConnected) return;
      if (attempts < 20) {
        setTimeout(() => waitInitialEditor(attempts + 1), 250);
      }
    };

    waitInitialEditor();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrap, { once: true });
  } else {
    bootstrap();
  }
})();
