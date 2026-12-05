import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { usePathname } from "next/navigation";
import { ThemeControl } from "./theme-control";
import { InstallApp } from "./install-app";
import { AppearanceToolbar } from "./appearance-toolbar";
import { APPEARANCE_PALETTES, THEME_KEY, themeBootstrap } from "./theme";

vi.mock("next/navigation", () => ({ usePathname: vi.fn() }));
vi.mock("./admin-session-toolbar", () => ({ AdminSessionToolbar: () => null }));

let dark = false;

it("não duplica controles globais no shell técnico do Monitor", () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ appearance_palette: "neutral" }), { status: 200 })));
  vi.mocked(usePathname).mockReturnValue("/admin/system-monitor");
  render(<AppearanceToolbar><button>Instalar</button></AppearanceToolbar>);
  expect(screen.getByRole("button", { name: "Instalar" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Claro" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Escuro" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Aparência" })).toBeNull();
});
let listeners: Set<() => void>;

beforeEach(() => {
  localStorage.clear();
  delete document.documentElement.dataset.themePreference;
  delete document.documentElement.dataset.appearancePalette;
  dark = false;
  listeners = new Set();
  vi.mocked(usePathname).mockReturnValue("/client/library");
  vi.stubGlobal("matchMedia", (query: string) => ({
    get matches() { return query.includes("color-scheme") ? dark : false; },
    addEventListener: (_: string, listener: () => void) => listeners.add(listener),
    removeEventListener: (_: string, listener: () => void) => listeners.delete(listener),
  }));
  if (!HTMLDialogElement.prototype.showModal) {
    HTMLDialogElement.prototype.showModal = function showModal() { this.setAttribute("open", ""); };
  }
  if (!HTMLDialogElement.prototype.close) {
    HTMLDialogElement.prototype.close = function close() { this.removeAttribute("open"); };
  }
});

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it("aplica a preferência salva antes da pintura e após remontagem", () => {
  localStorage.setItem(THEME_KEY, "dark");
  window.eval(themeBootstrap);
  expect(document.documentElement.dataset.theme).toBe("dark");
  const { unmount } = render(<ThemeControl />);
  expect(screen.getByRole("button", { name: "Escuro" }).getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(screen.getByRole("button", { name: "Claro" }));
  expect(localStorage.getItem(THEME_KEY)).toBe("light");
  unmount();
  render(<ThemeControl />);
  expect(document.documentElement.dataset.theme).toBe("light");
});

it("usa Claro por padrão sem escolha explícita, mesmo se o dispositivo preferir Escuro", () => {
  dark = true;
  window.eval(themeBootstrap);
  render(<>
    <ThemeControl />
    <ThemeControl quickIcons={{ light: <span>sol</span>, dark: <span>lua</span> }} />
    <ThemeControl allowPalette />
  </>);
  expect(document.documentElement.dataset.theme).toBe("light");
  const lightButtons = screen.getAllByRole("button", { name: "Claro" });
  expect(lightButtons).toHaveLength(2);
  expect(lightButtons.every((button) => button.getAttribute("aria-pressed") === "true")).toBe(true);
  expect(screen.getByRole("button", { name: "Aparência" })).toBeTruthy();
});

it("ignora `system` legado sem apagar a chave ou acompanhar o dispositivo", () => {
  localStorage.setItem(THEME_KEY, "system");
  dark = true;
  window.eval(themeBootstrap);
  render(<ThemeControl />);

  expect(document.documentElement.dataset.theme).toBe("light");
  expect(document.documentElement.dataset.themePreference).toBe("light");
  expect(screen.getByRole("button", { name: "Claro" }).getAttribute("aria-pressed")).toBe("true");
  expect(localStorage.getItem(THEME_KEY)).toBe("system");
  expect(listeners.size).toBe(0);

  act(() => { dark = false; listeners.forEach((listener) => listener()); });
  expect(document.documentElement.dataset.theme).toBe("light");
});

it("funciona sem armazenamento e com PWA instalado", () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
  window.eval(themeBootstrap);
  render(<><ThemeControl /><InstallApp /></>);
  fireEvent.click(screen.getByRole("button", { name: "Escuro" }));
  expect(document.documentElement.dataset.theme).toBe("dark");
  act(() => window.dispatchEvent(new Event("appinstalled")));
  expect(screen.getByRole("group", { name: "Modo de aparência" })).toBeTruthy();
});

it("sincroniza remoção e mudança de modo em outra aba", () => {
  window.eval(themeBootstrap);
  render(<ThemeControl />);
  act(() => { localStorage.setItem(THEME_KEY, "dark"); window.dispatchEvent(new StorageEvent("storage", { key: THEME_KEY })); });
  expect(document.documentElement.dataset.theme).toBe("dark");
  act(() => { localStorage.removeItem(THEME_KEY); window.dispatchEvent(new StorageEvent("storage", { key: THEME_KEY })); });
  expect(document.documentElement.dataset.theme).toBe("light");
});

it("não oferece escolha de paleta ao cliente", () => {
  render(<ThemeControl />);
  expect(screen.queryByRole("button", { name: "Aparência" })).toBeNull();
  expect(screen.queryByRole("radiogroup", { name: "Paletas de cores" })).toBeNull();
  expect(screen.getByRole("button", { name: "Claro" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Escuro" })).toBeTruthy();
});

it("mantém a escolha de paleta nas rotas administrativas antigas do fotógrafo e a oculta na plataforma do proprietário", () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ appearance_palette: "neutral" }), { status: 200 })));
  vi.mocked(usePathname).mockReturnValue("/admin/legacy-photo-management");
  const { rerender } = render(<AppearanceToolbar><div>Área administrativa</div></AppearanceToolbar>);
  expect(screen.getByRole("button", { name: "Aparência" })).toBeTruthy();

  vi.mocked(usePathname).mockReturnValue("/admin/platform");
  rerender(<AppearanceToolbar><div>Plataforma</div></AppearanceToolbar>);
  expect(screen.queryByRole("button", { name: "Aparência" })).toBeNull();
  expect(screen.queryByRole("group", { name: "Modo de aparência" })).toBeNull();
});

it("preserva a paleta allowlisted aplicada pelo bootstrap autenticado do servidor", () => {
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  document.documentElement.dataset.appearancePalette = "green";
  document.documentElement.dataset.appearancePaletteBootstrap = "server";
  vi.mocked(usePathname).mockReturnValue("/admin/settings");

  render(<AppearanceToolbar><div>Configurações</div></AppearanceToolbar>);

  expect(document.documentElement.dataset.appearancePalette).toBe("green");
  expect(document.documentElement.dataset.appearancePaletteBootstrap).toBeUndefined();
  expect(fetcher).not.toHaveBeenCalled();
});

it("permite ao fotógrafo escolher e persistir uma paleta enum no modal", async () => {
  const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method === "PATCH") return new Response(JSON.stringify({ appearance_palette: "violet" }), { status: 200 });
    return new Response(JSON.stringify({ appearance_palette: "neutral" }), { status: 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<ThemeControl allowPalette />);
  fireEvent.click(screen.getByRole("button", { name: "Aparência" }));

  const dialog = await screen.findByRole("dialog", { name: "Escolha uma paleta" });
  expect(dialog.getAttribute("aria-modal")).toBe("true");
  expect(dialog.getAttribute("aria-describedby")).toBe("palette-picker-description");
  expect(screen.getByText(/Seus clientes poderão alternar entre claro e escuro/)).toBeTruthy();
  const group = within(dialog).getByRole("radiogroup", { name: "Paletas de cores" });
  const radios = within(group).getAllByRole("radio");
  expect(radios).toHaveLength(APPEARANCE_PALETTES.length);
  expect(radios.filter((radio) => radio.getAttribute("aria-checked") === "true")).toHaveLength(1);
  for (const palette of APPEARANCE_PALETTES) {
    expect(within(group).getByRole("radio", { name: new RegExp(`^${palette.label}`) })).toBeTruthy();
  }
  fireEvent.click(screen.getByRole("radio", { name: /Violeta/ }));
  fireEvent.click(screen.getByRole("button", { name: "Salvar paleta" }));

  await waitFor(() => expect(document.documentElement.dataset.appearancePalette).toBe("violet"));
  expect(fetchMock).toHaveBeenCalledWith("/api/admin/branding/appearance", expect.objectContaining({
    method: "PATCH",
    body: JSON.stringify({ appearance_palette: "violet" }),
  }));
});

it("move a seleção do modal com as setas e mantém o foco na opção", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ appearance_palette: "neutral" }), { status: 200 })));
  render(<ThemeControl allowPalette />);
  fireEvent.click(screen.getByRole("button", { name: "Aparência" }));
  await screen.findByRole("dialog", { name: "Escolha uma paleta" });
  const neutral = screen.getByRole("radio", { name: /Neutros/ });
  const ruby = screen.getByRole("radio", { name: /Rubi/ });

  fireEvent.keyDown(neutral, { key: "ArrowRight" });

  expect(ruby.getAttribute("aria-checked")).toBe("true");
  expect(document.activeElement).toBe(ruby);
});

it("mantém a paleta atual e mostra erro recuperável se salvar falhar", async () => {
  vi.stubGlobal("fetch", vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method === "PATCH") return new Response(null, { status: 500 });
    return new Response(JSON.stringify({ appearance_palette: "green" }), { status: 200 });
  }));
  document.documentElement.dataset.appearancePalette = "green";
  render(<ThemeControl allowPalette />);
  fireEvent.click(screen.getByRole("button", { name: "Aparência" }));
  await screen.findByRole("dialog", { name: "Escolha uma paleta" });
  fireEvent.click(screen.getByRole("radio", { name: /Azul/ }));
  fireEvent.click(screen.getByRole("button", { name: "Salvar paleta" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Não foi possível salvar");
  expect(document.documentElement.dataset.appearancePalette).toBe("green");
});

it("carrega a paleta de cada contexto de galeria sem trocar o modo local do cliente", async () => {
  localStorage.setItem(THEME_KEY, "dark");
  window.eval(themeBootstrap);
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ appearance_palette: "green" }), { status: 200 }))
    .mockResolvedValueOnce(new Response(JSON.stringify({ appearance_palette: "ocean" }), { status: 200 }));
  vi.stubGlobal("fetch", fetchMock);
  const { rerender } = render(<AppearanceToolbar><div>Galeria</div></AppearanceToolbar>);
  await waitFor(() => expect(document.documentElement.dataset.appearancePalette).toBe("green"));

  vi.mocked(usePathname).mockReturnValue("/client/gallery/second-photographer");
  rerender(<AppearanceToolbar><div>Outra galeria</div></AppearanceToolbar>);

  await waitFor(() => expect(document.documentElement.dataset.appearancePalette).toBe("ocean"));
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(localStorage.getItem(THEME_KEY)).toBe("dark");
  expect(fetchMock).toHaveBeenCalledTimes(2);
  expect(fetchMock).toHaveBeenLastCalledWith("/api/branding", expect.objectContaining({ cache: "no-store" }));
});
