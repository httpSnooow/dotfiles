// Aplica uma única vez a configuração exata exportada do joarieldev.syszebar (GlazeWM)
const MIGRATION_KEY = "syszebar-glazewm-preset-v1";

if (!localStorage.getItem(MIGRATION_KEY)) {
  const preset: Record<string, string> = {
    "syszebar-theme": "custom",
    "syszebar-custom-color": "#1a1720",
    "syszebar-transparent": "true",
    "syszebar-alpha": "0.68",
    "syszebar-bar-style": "modular",
    "syszebar-bar-margins": JSON.stringify({
      default: { top: 10, bottom: 0, x: 10, compactX: false },
      full: { top: 0, bottom: 0, x: 0, compactX: false },
      modular: { top: 10, bottom: 2, x: 10, compactX: false },
    }),
    "syszebar-bar-borders": JSON.stringify({
      default: { radius: 10, width: 0 },
      full: { radius: 0, width: 0 },
      modular: { radius: 10, width: 0 },
    }),
    "syszebar-typography": JSON.stringify({
      fontSize: 12,
      iconSize: 15,
      fontFamily: "JetBrains Mono",
      textColor: "#f8f2f5",
    }),
    "syszebar-modules": JSON.stringify({
      komorebi: true,
      clock: true,
      network: false,
      memory: true,
      cpu: true,
      battery: true,
      weather: true,
      media: false,
      settings: false,
    }),
    "syszebar-clock-format": "datetime",
    "syszebar-module-display": "icon",
    "syszebar-module-colors": JSON.stringify({
      clock: "#f8f2f5",
      network: "#9ccfd8",
      memory: "#c4a7e7",
      cpu: "#9ccfd8",
      battery: "#f6c177",
      weather: "#bea3c7",
      media: "#eb6f92",
      settings: "#908caa",
    }),
  };

  for (const [k, v] of Object.entries(preset)) {
    localStorage.setItem(k, v);
  }
  localStorage.setItem(MIGRATION_KEY, "1");
}
