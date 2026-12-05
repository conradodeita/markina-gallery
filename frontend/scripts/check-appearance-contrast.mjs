import { readFileSync } from "node:fs";

const css = readFileSync(new URL("../app/appearance.css", import.meta.url), "utf8");
const designTokens = readFileSync(new URL("../app/design-tokens.css", import.meta.url), "utf8");
const consumerStyles = [
  ["Monitor", "../app/admin/system-monitor/monitor.module.css"],
  ["Onboarding", "../app/admin/settings/onboarding-panel.module.css"],
  ["Endereço do tenant", "../app/admin/settings/tenant-address-panel.module.css"],
  ["Encerramento do tenant", "../app/admin/settings/tenant-closure-panel.module.css"],
  ["Créditos", "../app/admin/credits/credits.module.css"],
  ["Biblioteca do cliente", "../app/library/library.module.css"],
  ["Carrinho do cliente", "../app/library/cart/cart.module.css"],
  ["Galeria pública", "../app/public-galleries/[galleryId]/gallery.module.css"],
].map(([name, path]) => [name, readFileSync(new URL(path, import.meta.url), "utf8")]);
const expected = ["neutral", "ruby", "green", "earth", "blue", "pink", "sun", "ocean", "violet", "amber"];
const blocks = new Map(
  [...css.matchAll(/:root\[data-appearance-palette="([^"]+)"\]\s*\{([^}]+)\}/gs)]
    .map((match) => [match[1], match[2]]),
);
const failures = [];
const minima = new Map();
const darkSemanticBlock = css.match(/:root\[data-theme="dark"\]\[data-appearance-palette\]\s*\{([^}]+)\}/s)?.[1];
if (!darkSemanticBlock) throw new Error("Tokens semânticos escuros ausentes");

function color(value) {
  const hex = value.replace("#", "");
  return [0, 2, 4].map((offset) => Number.parseInt(hex.slice(offset, offset + 2), 16) / 255);
}

function luminance(value) {
  const linear = color(value).map((channel) =>
    channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4,
  );
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

function contrast(first, second) {
  const [bright, dark] = [luminance(first), luminance(second)].sort((a, b) => b - a);
  return (bright + 0.05) / (dark + 0.05);
}

function mixWithBlack(value, ratio) {
  const channels = color(value).map((channel) => Math.round(channel * 255 * ratio));
  return `#${channels.map((channel) => channel.toString(16).padStart(2, "0")).join("")}`;
}

function mix(first, second, firstWeight) {
  const firstChannels = color(first);
  const secondChannels = color(second);
  const channels = firstChannels.map((channel, index) =>
    Math.round((channel * firstWeight + secondChannels[index] * (1 - firstWeight)) * 255),
  );
  return `#${channels.map((channel) => channel.toString(16).padStart(2, "0")).join("")}`;
}

function check(group, foreground, background, minimum, label) {
  const value = contrast(foreground, background);
  const current = minima.get(group);
  if (!current || value < current.value) minima.set(group, { value, label });
  if (value < minimum) failures.push(`${value.toFixed(2)}:1 (${minimum}:1 exigido) ${label}`);
}

function token(block, mode, name) {
  const match = block.match(new RegExp(`--palette-${mode}-${name}:\\s*(#[0-9a-fA-F]{6})`));
  if (!match) throw new Error(`Token ausente: ${mode}/${name}`);
  return match[1];
}

function semanticToken(mode, name) {
  const source = mode === "dark" ? darkSemanticBlock : designTokens;
  const match = source.match(new RegExp(`--mk-${name}:\\s*(#[0-9a-fA-F]{6})`));
  if (!match) throw new Error(`Token semântico ausente: ${mode}/${name}`);
  return match[1];
}

const requiredConsumerRules = [
  ["indicador saudável do Monitor", /\.badge\[data-state="healthy"\]\s*\{[^}]*color:\s*var\(--mk-success\)/s],
  ["indicadores de atenção do Monitor", /\.badge\[data-state="attention"\][^}]*color:\s*var\(--mk-warning\)/s],
  ["indicador crítico do Monitor", /\.badge\[data-state="critical"\]\s*\{[^}]*color:\s*var\(--mk-danger\)/s],
  ["estado ativo do Monitor", /--monitor-active:\s*var\(--mk-success\)/],
  ["estado inativo do Monitor", /--monitor-inactive:\s*var\(--mk-danger\)/],
  ["passo concluído do onboarding", /\.checkComplete\s*\{[^}]*var\(--mk-success-soft\)[^}]*var\(--mk-success\)/s],
  ["passo de endereço concluído", /\.complete\s*\{[^}]*var\(--mk-success-soft\)[^}]*var\(--mk-success\)/s],
  ["estado de encerramento", /\.badge\[data-state="closing"\]\s*\{[^}]*var\(--mk-warning-soft\)[^}]*var\(--mk-warning\)/s],
  ["aviso da página de créditos", /\.testNotice\s*\{[^}]*color:\s*var\(--mk-warning\)[^}]*background:\s*var\(--mk-warning-soft\)/s],
  ["erro da compra de créditos", /\.purchaseError\s*\{[^}]*background:\s*color-mix\(in srgb,\s*var\(--mk-danger\)\s*7%,\s*var\(--mk-surface\)\)[^}]*color:\s*var\(--mk-danger\)/s],
  ["superfície da biblioteca", /:global\(\.client-frame\):has\(\.library\)\s*\{\s*background:\s*var\(--mk-canvas\)/s],
  ["ação da biblioteca", /\.actions > a\s*\{[^}]*background:\s*var\(--mk-action\)[^}]*color:\s*var\(--mk-action-ink\)/s],
  ["ação do carrinho", /\.primary\s*\{[^}]*background:\s*var\(--mk-action\)[^}]*color:\s*var\(--mk-action-ink\)/s],
  ["ação da galeria pública", /--collection-action:\s*var\(--mk-action\)/],
  ["texto da ação da galeria pública", /--collection-action-ink:\s*var\(--mk-action-ink\)/],
];
for (const [label, pattern] of requiredConsumerRules) {
  if (!consumerStyles.some(([, source]) => pattern.test(source))) {
    throw new Error(`Uso de token semântico ausente: ${label}`);
  }
}

for (const name of expected) {
  const block = blocks.get(name);
  if (!block) throw new Error(`Paleta ausente: ${name}`);
  const hero = block.match(/--palette-hero:\s*(#[0-9a-fA-F]{6})/);
  if (!hero) throw new Error(`Token de faixa ausente: ${name}`);
  const heroShade = mixWithBlack(hero[1], 0.78);
  for (const [surface, background] of [["faixa", hero[1]], ["faixa sombreada", heroShade]]) {
    check("texto de destaque", "#ffffff", background, 4.5, `${name}: texto branco na ${surface}`);
    check("texto de destaque", "#f1f3f5", background, 4.5, `${name}: texto secundário na ${surface}`);
  }

  for (const mode of ["light", "dark"]) {
    const backgrounds = ["canvas", "surface", "subtle", "soft"].map((key) => [key, token(block, mode, key)]);
    const ink = mode === "light" ? "#1d2024" : "#f1f3f5";
    const muted = mode === "light" ? "#4d535a" : "#c3c8ce";
    const actionInk = mode === "light" ? "#ffffff" : "#17191b";
    const brand = token(block, mode, "brand");
    const strong = token(block, mode, "strong");
    const semanticStates = ["success", "warning", "danger", "info"];
    for (const [surface, background] of backgrounds) {
      check("texto normal", ink, background, 4.5, `${name}/${mode}: texto em ${surface}`);
      check("texto secundário", muted, background, 4.5, `${name}/${mode}: texto secundário em ${surface}`);
      check("links e marca", brand, background, 4.5, `${name}/${mode}: marca em ${surface}`);
      check("links e marca", strong, background, 4.5, `${name}/${mode}: marca forte em ${surface}`);
      for (const state of semanticStates) {
        check("estados", semanticToken(mode, state), background, 4.5, `${name}/${mode}: texto ${state} em ${surface}`);
      }
    }
    check("estados", semanticToken(mode, "success"), semanticToken(mode, "success-soft"), 4.5, `${name}/${mode}: selo de sucesso`);
    check("estados", semanticToken(mode, "warning"), semanticToken(mode, "warning-soft"), 4.5, `${name}/${mode}: selo de aviso`);
    check("estados", semanticToken(mode, "danger"), semanticToken(mode, "danger-soft"), 4.5, `${name}/${mode}: selo de erro`);
    check("estados", semanticToken(mode, "info"), semanticToken(mode, "info-soft"), 4.5, `${name}/${mode}: estado informativo`);
    check("estados", semanticToken(mode, "danger"), mix(semanticToken(mode, "danger"), token(block, mode, "surface"), 0.07), 4.5, `${name}/${mode}: erro de compra`);
    check("estados", brand, semanticToken(mode, "success-soft"), 4.5, `${name}/${mode}: marca em selo de sucesso`);
    for (const action of ["action", "hover"]) {
      check("texto em botões", actionInk, token(block, mode, action), 4.5, `${name}/${mode}: texto no botão ${action}`);
    }
    for (const surface of ["canvas", "surface", "subtle"]) {
      const background = token(block, mode, surface);
      check("bordas essenciais", token(block, mode, "border"), background, 3, `${name}/${mode}: borda em ${surface}`);
      check("foco visível", token(block, mode, "focus"), background, 3, `${name}/${mode}: foco em ${surface}`);
    }
  }
}

// O título flutuante usa um scrim preto de 68%; a fotografia mais clara possível é branca.
for (const foreground of ["#ffffff", "#f1f3f5"]) {
  check("texto em imagem", foreground, "#525252", 4.5, "scrim de título sobre foto branca");
}

if (failures.length) {
  console.error(`Falhas de contraste: ${failures.length}`);
  for (const failure of failures) console.error(failure);
  process.exitCode = 1;
} else {
  console.log(`Contraste aprovado: ${expected.length} paletas × claro/escuro; ${[...minima].map(([name, item]) => `${name} mínimo ${item.value.toFixed(2)}:1`).join("; ")}`);
}
