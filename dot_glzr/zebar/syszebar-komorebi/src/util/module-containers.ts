import { createStore } from "solid-js/store";

export type ColumnId = "left" | "center" | "right";

export type ContainerMap = Record<ColumnId, string[]>;

const KEY = "syszebar-containers";

export const DEFAULTS: ContainerMap = {
  left: ["komorebi", "media"],
  center: ["clock"],
  right: ["network", "memory", "cpu", "battery", "weather", "settings"],
};

function migrateContainers(raw: Partial<ContainerMap>): ContainerMap {
  const mapCol = (items: string[] | undefined, fallback: string[]) =>
    (items ?? fallback).map((id) => (id === "glazewm" ? "komorebi" : id));

  const next: ContainerMap = {
    left: mapCol(raw.left, [...DEFAULTS.left]),
    center: mapCol(raw.center, [...DEFAULTS.center]),
    right: mapCol(raw.right, [...DEFAULTS.right]),
  };

  // Deduplicate and ensure komorebi exists in some column
  const seen = new Set<string>();
  for (const col of ["left", "center", "right"] as ColumnId[]) {
    next[col] = next[col].filter((id) => {
      if (seen.has(id)) return false;
      seen.add(id);
      return true;
    });
  }
  if (!seen.has("komorebi")) {
    next.left.unshift("komorebi");
  }
  return next;
}

function load(): ContainerMap {
  const stored = localStorage.getItem(KEY);
  if (!stored) {
    return {
      left: [...DEFAULTS.left],
      center: [...DEFAULTS.center],
      right: [...DEFAULTS.right],
    };
  }
  try {
    const parsed = JSON.parse(stored);
    return migrateContainers(parsed);
  } catch {
    return {
      left: [...DEFAULTS.left],
      center: [...DEFAULTS.center],
      right: [...DEFAULTS.right],
    };
  }
}

export const [moduleContainers, setModuleContainers] = createStore<ContainerMap>(load());

export function saveModuleContainers(containers: ContainerMap) {
  localStorage.setItem(KEY, JSON.stringify(containers));
}

export function startStorageSyncContainers() {
  const handler = (e: StorageEvent) => {
    if (e.key === KEY && typeof e.newValue === "string") {
      try {
        const parsed = migrateContainers(JSON.parse(e.newValue) as Partial<ContainerMap>);
        for (const col of ["left", "center", "right"] as ColumnId[]) {
          setModuleContainers(col, parsed[col]);
        }
      } catch {
        // ignore malformed storage sync payloads
      }
    }
  };
  window.addEventListener("storage", handler);
  return () => window.removeEventListener("storage", handler);
}
