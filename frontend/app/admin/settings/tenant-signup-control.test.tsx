import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FeaturesPanel } from "./features-panel";
import { TenantSignupControl } from "./tenant-signup-control";

const capability = "/api/admin/platform/console/capabilities";
const endpoint = "/api/admin/platform/console/tenant-signup";
const checkbox = "Permitir cadastro de novos tenants";
const save = "Salvar cadastro de tenants";
const setting = (enabled: boolean, blocker: string | null = null) =>
  ({ enabled, accepting_signups: enabled && blocker === null, blocker });
const json = (data: unknown, status = 200) => Promise.resolve(Response.json(data, { status }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function confirm() {
  fireEvent.change(screen.getByLabelText("Senha atual"), { target: { value: "synthetic" } });
  fireEvent.change(screen.getByLabelText("Código do autenticador"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: save }));
}

describe("controle global do cadastro de tenants", () => {
  it("abre, recarrega e fecha com confirmação em formulário independente", async () => {
    let persisted = false;
    const fetcher = vi.fn((path: string, init?: RequestInit) => {
      if (path === capability) return json({ read_console: true });
      if (path.endsWith("/facial-photo-options")) return json({ facial_library_enabled: true, facial_camera_enabled: true });
      expect(path).toBe(endpoint);
      if (init?.method === "PUT") persisted = JSON.parse(String(init.body)).enabled;
      return json(setting(persisted));
    });
    vi.stubGlobal("fetch", fetcher);
    const { unmount } = render(<><FeaturesPanel /><TenantSignupControl /></>);
    const toggle = await screen.findByRole<HTMLInputElement>("checkbox", { name: checkbox });
    expect(toggle.checked).toBe(false);
    expect(screen.getByRole("switch", { name: "Escolher foto do dispositivo" })).toBeTruthy();
    fireEvent.click(toggle);
    expect(screen.getByText("Cadastro público fechado.")).toBeTruthy();
    confirm();
    await screen.findByText("Cadastro público aberto.");
    expect(fetcher).toHaveBeenLastCalledWith(endpoint, expect.objectContaining({
      method: "PUT", body: JSON.stringify({ enabled: true, current_password: "synthetic", totp_code: "123456" }),
    }));
    unmount();
    render(<TenantSignupControl />);
    const reopened = await screen.findByRole<HTMLInputElement>("checkbox", { name: checkbox });
    expect(reopened.checked).toBe(true);
    fireEvent.click(reopened);
    confirm();
    await screen.findByText("Cadastro público fechado.");
    expect(persisted).toBe(false);
  });

  it("oculta o controle e preserva as opções de galeria para quem não é proprietário", async () => {
    const fetcher = vi.fn((path: string) => path === capability ? json({ read_console: false })
      : json({ facial_library_enabled: true, facial_camera_enabled: true }));
    vi.stubGlobal("fetch", fetcher);
    render(<><FeaturesPanel /><TenantSignupControl /></>);
    await screen.findByRole("switch", { name: "Tirar foto com a câmera" });
    await waitFor(() => expect(fetcher).toHaveBeenCalledWith(capability, expect.anything()));
    expect(screen.queryByRole("checkbox", { name: checkbox })).toBeNull();
    expect(fetcher.mock.calls.map(([path]) => path)).not.toContain(endpoint);
  });

  it("mostra a indisponibilidade efetiva e permite fechar o valor salvo", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => path === capability
      ? json({ read_console: true }) : json(setting(init?.method !== "PUT", "recovery"))));
    render(<TenantSignupControl />);
    const toggle = await screen.findByRole<HTMLInputElement>("checkbox", { name: checkbox });
    expect(toggle.checked).toBe(true);
    expect(screen.getByText("Cadastro público fechado.")).toBeTruthy();
    expect(screen.getByText(/recuperação de senha por e-mail precisa/)).toBeTruthy();
    fireEvent.click(toggle);
    confirm();
    await screen.findByText("Configuração de cadastro salva.");
    expect(toggle.checked).toBe(false);
    expect(toggle.disabled).toBe(true);
  });

  it("mantém o estado confirmado após recusa e limpa os fatores enviados", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => path === capability
      ? json({ read_console: true }) : (init?.method === "PUT" ? json({}, 403) : json(setting(false)))));
    render(<TenantSignupControl />);
    fireEvent.click(await screen.findByRole("checkbox", { name: checkbox }));
    confirm();
    await screen.findByRole("alert");
    expect(screen.getByText("Cadastro público fechado.")).toBeTruthy();
    expect(screen.queryByText("Configuração de cadastro salva.")).toBeNull();
    expect(screen.getByLabelText<HTMLInputElement>("Senha atual").value).toBe("");
    expect(screen.getByLabelText<HTMLInputElement>("Código do autenticador").value).toBe("");
  });
});
