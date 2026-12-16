import { For } from "solid-js";
import type { IProviders } from "../util/mock";
import type { ModuleId } from "../util/modules";
import { Battery } from "./battery";
import { Clock } from "./clock";
import { Cpu } from "./cpu";
import { Memory } from "./memory";
import { Network } from "./network";
import { Weather } from "./weather";
import { Media } from "./media";
import { Komorebi } from "./komorebi";
import { Settings, settingsOpen } from "./settings";
import { module } from "../util/modules";
import { barStyle } from "../util/bar-style";
import { barMargins } from "../util/bar-margin";
import { barBorders } from "../util/bar-border";
import type { BarStyle } from "../util/bar-style";
import { moduleContainers, type ColumnId } from "../util/module-containers";

const barVariants: Record<BarStyle, string> = {
  default: "bg-surface border border-line px-2 items-center",
  full: "bg-surface px-2 border-b border-line items-center",
  modular: "items-stretch",
};

const barBorderStyle = () => {
  const b = barBorders[barStyle.value];
  if (barStyle.value === "full") {
    return {
      "border-bottom-width": `${b.width}px`,
      "border-radius": `${b.radius}px`,
    };
  }
  return {
    "border-width": `${b.width}px`,
    "border-radius": `${b.radius}px`,
  };
};

const ModularBox = (props: { children: any }) => {
  return (
    <div
      class="flex items-center h-full"
      style={barStyle.value === "modular" ? barBorderStyle() : undefined}
      classList={{
        "bg-surface border border-line": barStyle.value === "modular",
      }}
    >
      {props.children}
    </div>
  );
};

function visibleItems(col: ColumnId) {
  return moduleContainers[col].filter((id) => module[id as ModuleId] || id === "settings");
}

function renderModule(id: string, provider: IProviders, col: ColumnId) {
  switch (id) {
    case "komorebi":
    case "glazewm":
      return <Komorebi komorebi={provider.komorebi} />;
    case "clock":
      return (
        <ModularBox>
          <Clock />
        </ModularBox>
      );
    case "network":
      return (
        <ModularBox>
          <Network network={provider.network} />
        </ModularBox>
      );
    case "memory":
      return (
        <ModularBox>
          <Memory memory={provider.memory} />
        </ModularBox>
      );
    case "cpu":
      return (
        <ModularBox>
          <Cpu cpu={provider.cpu} />
        </ModularBox>
      );
    case "battery":
      return (
        <ModularBox>
          <Battery battery={provider.battery} />
        </ModularBox>
      );
    case "weather":
      return (
        <ModularBox>
          <Weather weather={provider.weather} />
        </ModularBox>
      );
    case "media":
      return (
        <>
          {provider.media?.currentSession && (
            <ModularBox>
              <Media media={provider.media} />
            </ModularBox>
          )}
        </>
      );
    case "settings":
      return (
        <div class={`${module["settings"] || settingsOpen() ? "" : "hidden"} group-hover:flex h-full`}>
          <ModularBox>
            <Settings column={col} />
          </ModularBox>
        </div>
      );
    default:
      return null;
  }
}

interface Props {
  provider: IProviders;
}

export const Bar = (props: Props) => {
  const margins = () => barMargins[barStyle.value];

  const marginStyle = () => {
    if (margins().compactX) {
      return {
        "padding-top": `${margins().top}px`,
        "padding-bottom": `${margins().bottom}px`,
        "display": "flex",
        "justify-content": "center",
      };
    }
    return {
      "padding-top": `${margins().top}px`,
      "padding-right": `${margins().x}px`,
      "padding-bottom": `${margins().bottom}px`,
      "padding-left": `${margins().x}px`,
    };
  };

  return (
    <div class="h-10 relative" style={marginStyle()}>
      <main
        style={barStyle.value === "modular" ? undefined : barBorderStyle()}
        class={`h-full min-h-min text-content ${barVariants[barStyle.value]} ${margins().compactX ? "w-fit flex gap-2" : "grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] gap-2"}`}
      >
        <div class="flex justify-start items-center gap-2 group min-w-0">
          <For each={visibleItems("left")}>
            {(id) => renderModule(id, props.provider, "left")}
          </For>
        </div>
        <div class="flex justify-center items-center gap-2 group">
          <For each={visibleItems("center")}>
            {(id) => renderModule(id, props.provider, "center")}
          </For>
        </div>
        <div class="flex justify-end items-center gap-2 group">
          <For each={visibleItems("right")}>
            {(id) => renderModule(id, props.provider, "right")}
          </For>
        </div>
      </main>
    </div>
  );
};
