import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("./admin-navigation", () => ({ AdminNavigation: () => <nav><a href="/admin/platform">Plataforma</a></nav> }));
vi.mock("../theme-control", () => ({ ThemeControl: ({ allowPalette }: { allowPalette?: boolean }) => <button type="button">{allowPalette ? "Aparência" : "Tema"}</button> }));
vi.mock("../admin-session-toolbar", () => ({ AdminSessionToolbar: () => null }));
vi.mock("./onboarding-gate-notice", () => ({ OnboardingGateNotice: () => null }));
vi.mock("./tenant-address-notice", () => ({ TenantAddressNotice: () => null }));

import { OverviewShell } from "./overview-shell";

afterEach(cleanup);

describe("shell administrativo por contexto", () => {
  it("identifica o contexto técnico sem oferecer ações do fotógrafo", () => {
    render(<OverviewShell context="monitor"><h1>Monitor do sistema</h1></OverviewShell>);
    expect(screen.getByText("Monitor técnico")).toBeTruthy();
    expect(screen.getByText("Operador técnico")).toBeTruthy();
    expect(screen.queryByText("Central do fotógrafo")).toBeNull();
    expect(screen.queryByRole("link", { name: /Nova galeria/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Aparência" })).toBeNull();
  });
  it("identifica o proprietário e oferece busca e créditos no cabeçalho", () => {
    render(<OverviewShell context="owner"><h1>Plataforma</h1></OverviewShell>);
    expect(screen.getByText("Central do proprietário")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Consultar fotógrafos/ }).getAttribute("href")).toBe("#platform-directory");
    expect(screen.getByRole("link", { name: /Administrar créditos/ }).getAttribute("href")).toBe("/admin/credits");
    expect(screen.queryByRole("link", { name: /Nova galeria/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Aparência" })).toBeNull();
  });

  it("mantém Créditos neutro antes da decisão de capability", () => {
    render(<OverviewShell context="credits"><h1>Créditos</h1></OverviewShell>);
    expect(screen.getByText("Área administrativa")).toBeTruthy();
    expect(screen.getByText("Conta autenticada")).toBeTruthy();
    expect(screen.queryByText("Central do proprietário")).toBeNull();
    expect(screen.queryByRole("link", { name: /Administrar créditos/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Aparência" })).toBeNull();
  });

  it("expõe a escolha de paleta no menu do fotógrafo do layout novo", () => {
    render(<OverviewShell><h1>Início do fotógrafo</h1></OverviewShell>);
    expect(screen.getByRole("button", { name: "Aparência" })).toBeTruthy();
  });

  it("permite abrir e fechar o menu pelo teclado", async () => {
    const user = userEvent.setup();
    render(<OverviewShell context="owner"><h1>Plataforma</h1></OverviewShell>);
    const menu = screen.getByRole("button", { name: "Menu administrativo" });
    expect(menu.getAttribute("aria-expanded")).toBe("false");
    menu.focus();
    await user.keyboard("{Enter}");
    expect(menu.getAttribute("aria-expanded")).toBe("true");
    await user.keyboard(" ");
    expect(menu.getAttribute("aria-expanded")).toBe("false");
  });
});
