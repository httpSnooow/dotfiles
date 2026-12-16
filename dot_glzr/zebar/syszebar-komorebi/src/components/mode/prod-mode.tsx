import { createEffect, on, onMount } from "solid-js";
import { createStore } from "solid-js/store";
import { Bar } from "../bar";
import { createProviderGroup } from "zebar";
import {
  PROVIDERS_CONFIG,
  PROVIDER_IDS,
  type ProviderId,
} from "../../util/providers";
import { module } from "../../util/modules";

const providers = createProviderGroup(PROVIDERS_CONFIG);
type OutputMap = typeof providers.outputMap;

const queues = new Map<ProviderId, Promise<void>>();
const stopped = new Set<ProviderId>();

function enqueue(id: ProviderId, task: () => Promise<void>) {
  const prev = queues.get(id) ?? Promise.resolve();
  const next = prev.catch(() => {}).then(task);
  queues.set(id, next);
  return next;
}

export const ProdMode = () => {
  const [output, setOutput] = createStore<OutputMap>(providers.outputMap);

  function registerOutput(id: ProviderId) {
    const raw = providers.raw[id] as any;
    raw.onOutput((out: any) => setOutput(id as any, out));
    if (typeof raw.onError === "function") {
      raw.onError((err: unknown) =>
        console.warn(`[providers] error on "${id}"`, err),
      );
    }
    if (raw.output != null) {
      setOutput(id as any, raw.output);
    }
  }

  function handleProviders(id: ProviderId, enabled: boolean, isInitial = false) {
    return enqueue(id, async () => {
      if (enabled) {
        registerOutput(id);
        // On initial mount, createProviderGroup already started the provider;
        // avoid calling restart() concurrently across monitors (which races on shared sockets like komorebi).
        if (!isInitial || stopped.has(id)) {
          stopped.delete(id);
          await providers.raw[id]
            .restart()
            .catch((err: unknown) =>
              console.warn(`[providers] can't start "${id}"`, err),
            );
        }
      } else {
        stopped.add(id);
        await providers.raw[id]
          .stop()
          .catch((err: unknown) =>
            console.warn(`[providers] can't stop "${id}"`, err),
          );
        setOutput(id, null as OutputMap[typeof id]);
      }
    });
  }

  onMount(() => {
    for (const id of PROVIDER_IDS) {
      handleProviders(id, module[id], true);
    }
  });

  for (const id of PROVIDER_IDS) {
    createEffect(
      on(
        () => module[id],
        (enabled) => handleProviders(id, enabled, false),
        { defer: true },
      ),
    );
  }

  return <Bar provider={output} />;
};
