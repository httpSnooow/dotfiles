import { createStore } from "solid-js/store";

export type ModuleId =
  | "komorebi"
  | "clock"
  | "network"
  | "memory"
  | "cpu"
  | "battery"
  | "weather"
  | "media"
  | "settings";

export type ModuleIdWithIcon = Exclude<ModuleId, "komorebi">;
export type ModuleIdWithLabel = Exclude<ModuleId, "komorebi" | "settings" | "media">;

interface ModuleDef {
  id: ModuleId;
  label: string;
}

const MODULES: ModuleDef[] = [
  { id: "komorebi", label: "Komorebi" },
  { id: "clock", label: "Clock" },
  { id: "network", label: "Network" },
  { id: "memory", label: "Memory" },
  { id: "cpu", label: "CPU" },
  { id: "battery", label: "Battery" },
  { id: "weather", label: "Weather" },
  { id: "media", label: "Media" },
  { id: "settings", label: "Settings" },
];

const DEFAULT_OFF: Partial<Record<ModuleId, boolean>> = {
  network: false,
  media: false,
  settings: false,
};

export const ALL_ENABLED: Record<ModuleId, boolean> = Object.fromEntries(
  MODULES.map((m) => [m.id, DEFAULT_OFF[m.id] ?? true]),
) as Record<ModuleId, boolean>;

const MODULES_KEY = "syszebar-modules";

function normalizeModules(raw: Record<string, unknown>): Record<ModuleId, boolean> {
  const merged = { ...ALL_ENABLED, ...raw } as Record<string, boolean>;
  if (raw.komorebi === undefined && typeof raw.glazewm === "boolean") {
    merged.komorebi = raw.glazewm;
  }
  return Object.fromEntries(
    MODULES.map((m) => [m.id, Boolean(merged[m.id])]),
  ) as Record<ModuleId, boolean>;
}

function loadModules(): Record<ModuleId, boolean> {
  const stored = localStorage.getItem(MODULES_KEY);
  if (!stored) return { ...ALL_ENABLED };
  try {
    const parsed = JSON.parse(stored);
    return normalizeModules(parsed);
  } catch {
    return { ...ALL_ENABLED };
  }
}

export const [module, setModule] = createStore<Record<ModuleId, boolean>>(loadModules());

export function saveToggleModule(id: ModuleId) {
  const next = !module[id];
  setModule(id, next);
  localStorage.setItem(MODULES_KEY, JSON.stringify({ ...module, [id]: next }));
}

export function startStorageSyncModule() {
  const handler = (e: StorageEvent) => {
    if (e.key === MODULES_KEY && typeof e.newValue === "string") {
      try {
        const parsed = JSON.parse(e.newValue);
        setModule(normalizeModules(parsed));
      } catch {
        // ignore malformed storage sync payloads
      }
    }
  };
  window.addEventListener("storage", handler);
  return () => window.removeEventListener("storage", handler);
}
