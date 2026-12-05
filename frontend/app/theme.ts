export type ThemeMode = "light" | "dark";
export type ThemePreference = ThemeMode;
export type AppearancePalette =
  | "neutral"
  | "ruby"
  | "green"
  | "earth"
  | "blue"
  | "pink"
  | "sun"
  | "ocean"
  | "violet"
  | "amber";

export const THEME_KEY = "pick-your-pic-theme";
export const THEME_EVENT = "pick-theme-change";

export const APPEARANCE_PALETTES: readonly {
  id: AppearancePalette;
  label: string;
  description: string;
  swatches: readonly [string, string, string, string, string];
  action: string;
}[] = [
  { id: "neutral", label: "Neutros", description: "Pérola, prata e grafite", swatches: ["#F1F0ED", "#D0CBC2", "#9B958A", "#5D6670", "#252A31"], action: "#475569" },
  { id: "ruby", label: "Rubi", description: "Rosas, rubis e vinho", swatches: ["#FCE7E5", "#F7B4B1", "#E85454", "#A61F3C", "#74162E"], action: "#A61F3C" },
  { id: "green", label: "Verde", description: "Menta, sálvia e floresta", swatches: ["#E5F0DB", "#B9D1A4", "#85A86E", "#22603D", "#123B2B"], action: "#22603D" },
  { id: "earth", label: "Terra", description: "Areia, caramelo e café", swatches: ["#F7EBDD", "#E3C7A4", "#B77F4B", "#74481F", "#4B2C19"], action: "#74481F" },
  { id: "blue", label: "Azul", description: "Gelo, céu e marinho", swatches: ["#E4EFF9", "#BBD1EC", "#789FD4", "#23557F", "#173C63"], action: "#23557F" },
  { id: "pink", label: "Rosa", description: "Blush, peônia e framboesa", swatches: ["#FCE8EF", "#F4BDD2", "#E77DA8", "#92295A", "#67183C"], action: "#92295A" },
  { id: "sun", label: "Sol", description: "Baunilha, mel e açafrão", swatches: ["#FFF3C8", "#F8DD83", "#F2B72F", "#805900", "#6A4200"], action: "#805900" },
  { id: "ocean", label: "Oceano", description: "Espuma do mar, água e petróleo", swatches: ["#DDF2EC", "#A7DCD3", "#43B8AE", "#006E6B", "#064943"], action: "#006E6B" },
  { id: "violet", label: "Violeta", description: "Lavanda, orquídea e ameixa", swatches: ["#F0E7FA", "#D7C2ED", "#B28AD7", "#65458D", "#3D265F"], action: "#65458D" },
  { id: "amber", label: "Âmbar", description: "Damasco, terracota e especiarias", swatches: ["#FCE8D6", "#F4C9A4", "#EA9150", "#8C4E17", "#66350F"], action: "#8C4E17" },
];

export function isAppearancePalette(value: unknown): value is AppearancePalette {
  return typeof value === "string" && APPEARANCE_PALETTES.some((palette) => palette.id === value);
}

export function readThemePreference(): ThemePreference {
  const active = document.documentElement.dataset.themePreference;
  if (active === "light" || active === "dark") return active;
  try {
    const value = localStorage.getItem(THEME_KEY);
    if (value === "light" || value === "dark") return value;
  } catch { /* A preferência permanece aplicável nesta página sem armazenamento. */ }
  return "light";
}

export function readTheme(): ThemeMode {
  const active = document.documentElement.dataset.theme;
  if (active === "light" || active === "dark") return active;
  return "light";
}

export function applyTheme(preference: ThemePreference) {
  const dark = preference === "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.documentElement.dataset.themePreference = preference;
  document.documentElement.style.colorScheme = dark ? "dark" : "light";
}

export function readAppearancePalette(): AppearancePalette {
  const active = document.documentElement.dataset.appearancePalette;
  return isAppearancePalette(active) ? active : "neutral";
}

export function applyAppearancePalette(palette: AppearancePalette) {
  document.documentElement.dataset.appearancePalette = palette;
}

// Executado antes da pintura: o modo é local e a paleta começa neutra até a API
// retornar a identidade do fotógrafo associado à sessão ou galeria autorizada.
export const themeBootstrap = `(function(){var p="light";try{var v=localStorage.getItem("${THEME_KEY}");if(v==="light"||v==="dark")p=v}catch(e){}var d=p==="dark";var r=document.documentElement;r.dataset.theme=d?"dark":"light";r.dataset.themePreference=p;r.dataset.appearancePalette="neutral";r.style.colorScheme=d?"dark":"light"})()`;
