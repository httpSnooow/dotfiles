import { createEffect, createMemo, createSignal, For, onCleanup, onMount, Show } from "solid-js";
import { shellExec, type KomorebiOutput, type KomorebiWorkspace } from "zebar";
import { barStyle } from "../util/bar-style";
import { barBorders } from "../util/bar-border";

interface Props {
  komorebi: KomorebiOutput | null;
}

const LAYOUT_SHORT_NAMES: Record<string, string> = {
  bsp: "BSP",
  vertical_stack: "VSTK",
  horizontal_stack: "HSTK",
  ultrawide_vertical_stack: "UW",
  rows: "ROWS",
  columns: "COLS",
  grid: "GRID",
  right_main_vertical_stack: "RMVS",
  scrolling: "SCRL",
  custom: "CUST",
};

const FLIP_GLYPHS: Record<string, string> = {
  horizontal: "⇄",
  vertical: "⇅",
  horizontal_and_vertical: "❖",
};

async function runKomorebic(args: string[]) {
  try {
    await shellExec("komorebic-no-console", args);
  } catch {
    try {
      await shellExec("komorebic", args);
    } catch (err) {
      console.warn("[komorebi] command failed:", args.join(" "), err);
    }
  }
}

function getWorkspaceWindowCount(ws: KomorebiWorkspace): number {
  const tilingCount = ws.tilingContainers?.reduce((acc, c) => acc + (c.windows?.length ?? 0), 0) ?? 0;
  const floatingCount = ws.floatingWindows?.length ?? 0;
  const monocleCount = ws.monocleContainer?.windows?.length ?? 0;
  const maximizedCount = ws.maximizedWindow ? 1 : 0;
  return tilingCount + floatingCount + monocleCount + maximizedCount;
}

function getFocusedWindowTitle(ws: KomorebiWorkspace | undefined): string {
  if (!ws) return "";
  if (ws.maximizedWindow?.title) return ws.maximizedWindow.title;
  const monocleWin = ws.monocleContainer?.windows?.[0];
  if (monocleWin?.title) return monocleWin.title;

  const focusedContainer = ws.tilingContainers?.[ws.focusedContainerIndex];
  if (focusedContainer?.windows?.length) {
    const idx =
      typeof (focusedContainer as unknown as { focusedWindowIndex?: number }).focusedWindowIndex === "number"
        ? (focusedContainer as unknown as { focusedWindowIndex: number }).focusedWindowIndex
        : 0;
    const win = focusedContainer.windows[idx] ?? focusedContainer.windows[0];
    if (win?.title) return win.title;
    if (win?.exe) return win.exe.replace(/\.exe$/i, "");
  }

  const floating = ws.floatingWindows?.[ws.floatingWindows.length - 1];
  if (floating?.title) return floating.title;
  if (floating?.exe) return floating.exe.replace(/\.exe$/i, "");
  return "";
}

function formatLayoutBadge(ws: KomorebiWorkspace | undefined): { label: string; title: string } {
  if (!ws) return { label: "BSP", title: "Layout" };
  if (ws.maximizedWindow) return { label: "MAX", title: "Maximized — Click to flip layout" };
  if (ws.monocleContainer) return { label: "MON", title: "Monocle — Click to flip layout" };
  const base = LAYOUT_SHORT_NAMES[ws.layout] ?? String(ws.layout).toUpperCase();
  const flipGlyph = ws.layoutFlip ? FLIP_GLYPHS[ws.layoutFlip] ?? "" : "";
  const label = flipGlyph ? `${base} ${flipGlyph}` : base;
  const flipDesc = ws.layoutFlip ? ` (flip: ${ws.layoutFlip})` : "";
  return {
    label,
    title: `Layout: ${ws.layout}${flipDesc} — Click to flip direction`,
  };
}

export const Komorebi = (props: Props) => {
  let ref: HTMLDivElement | undefined;
  const [showLeft, setShowLeft] = createSignal(false);
  const [showRight, setShowRight] = createSignal(false);

  const checkScroll = () => {
    if (!ref) return;
    setShowLeft(ref.scrollLeft > 0);
    setShowRight(ref.scrollLeft + ref.clientWidth < ref.scrollWidth - 1);
  };

  const workspaces = createMemo(() => props.komorebi?.currentWorkspaces ?? []);

  const isMonitorFocused = createMemo(() => {
    const k = props.komorebi;
    if (!k?.currentMonitor || !k?.focusedMonitor) return false;
    return (
      k.currentMonitor.id === k.focusedMonitor.id &&
      k.currentMonitor.deviceId === k.focusedMonitor.deviceId
    );
  });

  const displayedWorkspace = createMemo(() => props.komorebi?.displayedWorkspace);

  const layoutInfo = createMemo(() => formatLayoutBadge(displayedWorkspace()));

  const focusedWindowTitle = createMemo(() => getFocusedWindowTitle(displayedWorkspace()));

  const focusWorkspace = (ws: KomorebiWorkspace, idx: number) => {
    const k = props.komorebi;
    if (!k) return;
    const monitorIdx = k.allMonitors.findIndex(
      (m) => m.id === k.currentMonitor.id && m.deviceId === k.currentMonitor.deviceId,
    );
    if (monitorIdx >= 0) {
      void runKomorebic(["focus-monitor-workspace", String(monitorIdx), String(idx)]);
    } else if (ws.name) {
      void runKomorebic(["focus-named-workspace", ws.name]);
    }
  };

  const wsBtnClasses = (ws: KomorebiWorkspace, idx: number) => {
    const isDisplayed = props.komorebi?.currentMonitor?.focusedWorkspaceIndex === idx;
    const hasFocus = isMonitorFocused() && isDisplayed;
    const occupied = getWorkspaceWindowCount(ws) > 0;

    const base =
      "px-1.5 flex items-center justify-center gap-1 cursor-pointer hover:text-content leading-none select-none";
    const text = hasFocus
      ? "text-content font-semibold"
      : isDisplayed
        ? "text-content"
        : occupied
          ? "text-muted"
          : "text-muted/55";

    if (barStyle.value !== "modular") {
      return `${base} ${text}`;
    }

    const border = hasFocus ? "border-ws-line" : "border-line";
    return `${base} ${text} bg-surface border ${border} hover:border-ws-line min-w-7`;
  };

  const modularBorderStyle = () => {
    if (barStyle.value !== "modular") return {};
    const b = barBorders[barStyle.value];
    return {
      "border-width": `${b.width}px`,
      "border-radius": `${b.radius}px`,
    };
  };

  createEffect(() => {
    workspaces().length;
    queueMicrotask(checkScroll);
  });

  onMount(() => {
    const el = ref;
    if (!el) return;
    checkScroll();

    const handler = (e: WheelEvent) => {
      if (el.scrollWidth > el.clientWidth) {
        e.preventDefault();
        el.scrollLeft += e.deltaY;
        checkScroll();
      }
    };
    el.addEventListener("wheel", handler, { passive: false });
    onCleanup(() => el.removeEventListener("wheel", handler));
  });

  return (
    <div class="flex h-full items-center gap-1.5 min-w-0">
      <div class="flex h-full items-center max-w-65 shrink-0">
        <Show when={showLeft()}>
          <span
            role="button"
            tabindex="0"
            class="cursor-pointer text-muted hover:text-content flex items-center leading-none"
            onClick={() => ref?.scrollBy({ left: -80 })}
            onKeyDown={(e) => {
              if (e.key !== "Enter" && e.key !== " ") return;
              e.preventDefault();
              ref?.scrollBy({ left: -80 });
            }}
          >
            ⏴
          </span>
        </Show>
        <div
          ref={ref}
          onScroll={checkScroll}
          class="flex gap-1 overflow-x-auto h-full scrollbar-none [-ms-overflow-style:none] [&::-webkit-scrollbar]:hidden"
        >
          <For each={workspaces()}>
            {(ws, idx) => (
              <span
                role="button"
                tabindex="0"
                class={wsBtnClasses(ws, idx())}
                style={modularBorderStyle()}
                onClick={() => focusWorkspace(ws, idx())}
                onKeyDown={(e) => {
                  if (e.key !== "Enter" && e.key !== " ") return;
                  e.preventDefault();
                  focusWorkspace(ws, idx());
                }}
              >
                <span>{ws.name ?? String(idx() + 1)}</span>
              </span>
            )}
          </For>
        </div>
        <Show when={showRight()}>
          <span
            role="button"
            tabindex="0"
            class="cursor-pointer text-muted hover:text-content flex items-center leading-none"
            onClick={() => ref?.scrollBy({ left: 80 })}
            onKeyDown={(e) => {
              if (e.key !== "Enter" && e.key !== " ") return;
              e.preventDefault();
              ref?.scrollBy({ left: 80 });
            }}
          >
            ⏵
          </span>
        </Show>
      </div>

      <Show when={props.komorebi}>
        <span
          role="button"
          tabindex="0"
          title={layoutInfo().title}
          style={modularBorderStyle()}
          class={
            barStyle.value === "modular"
              ? "h-full px-2 flex items-center justify-center bg-surface border border-line hover:border-ws-line text-muted hover:text-content text-[0.75em] tracking-wide cursor-pointer leading-none shrink-0 select-none"
              : "px-1.5 py-0.5 flex items-center justify-center border border-line/60 rounded text-muted hover:text-content text-[0.75em] tracking-wide cursor-pointer leading-none shrink-0 select-none"
          }
          onClick={() => void runKomorebic(["flip-layout", "horizontal-and-vertical"])}
          onKeyDown={(e) => {
            if (e.key !== "Enter" && e.key !== " ") return;
            e.preventDefault();
            void runKomorebic(["flip-layout", "horizontal-and-vertical"]);
          }}
        >
          {layoutInfo().label}
        </span>
      </Show>

      <Show when={focusedWindowTitle()}>
        <div
          style={modularBorderStyle()}
          class={
            barStyle.value === "modular"
              ? "h-full px-2 flex items-center bg-surface border border-line min-w-0 max-w-52"
              : "px-1 flex items-center min-w-0 max-w-52"
          }
        >
          <span
            title={focusedWindowTitle()}
            class={`truncate leading-none ${isMonitorFocused() ? "text-content" : "text-muted"}`}
          >
            {focusedWindowTitle()}
          </span>
        </div>
      </Show>
    </div>
  );
};
