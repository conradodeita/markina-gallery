import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FeaturesPanel } from "./features-panel";

const defaults = { facial_library_enabled: true, facial_camera_enabled: true };
const response = (value: object, status = 200) => Promise.resolve(new Response(JSON.stringify(value), { status }));
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("interruptores de funcionalidades", () => {
  it.each([[false, true], [true, false], [false, false]])("salva as opções independentes %s/%s e reabre com o valor persistido", async (library, camera) => {
    let stored = defaults;
    const fetchMock = vi.fn((_path: string, init?: RequestInit) => {
      if (init?.method === "PUT") stored = JSON.parse(String(init.body));
      return response(stored);
    });
    vi.stubGlobal("fetch", fetchMock);
    const { unmount } = render(<FeaturesPanel />);
    const librarySwitch = await screen.findByRole("switch", { name: "Escolher foto do dispositivo" });
    const cameraSwitch = screen.getByRole("switch", { name: "Tirar foto com a câmera" });
    expect((librarySwitch as HTMLInputElement).checked).toBe(true);
    expect((cameraSwitch as HTMLInputElement).checked).toBe(true);
    if (!library) fireEvent.click(librarySwitch);
    if (!camera) fireEvent.click(cameraSwitch);
    fireEvent.click(screen.getByRole("button", { name: "Salvar funcionalidades" }));
    await screen.findByText("Funcionalidades salvas.");
    expect(stored).toEqual({ facial_library_enabled: library, facial_camera_enabled: camera });
    unmount();
    render(<FeaturesPanel />);
    expect((await screen.findByRole("switch", { name: "Escolher foto do dispositivo" }) as HTMLInputElement).checked).toBe(library);
    expect((screen.getByRole("switch", { name: "Tirar foto com a câmera" }) as HTMLInputElement).checked).toBe(camera);
  });

  it("permite editar e salvar por teclado", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn((_path: string, init?: RequestInit) => response(init?.body ? JSON.parse(String(init.body)) : defaults));
    vi.stubGlobal("fetch", fetchMock);
    render(<FeaturesPanel />);
    await screen.findByRole("switch", { name: "Escolher foto do dispositivo" });
    await user.tab();
    await user.keyboard(" ");
    await user.tab();
    await user.tab();
    await user.keyboard("{Enter}");
    await screen.findByText("Funcionalidades salvas.");
    expect(fetchMock).toHaveBeenLastCalledWith("/api/admin/settings/facial-photo-options", expect.objectContaining({
      method: "PUT", body: JSON.stringify({ facial_library_enabled: false, facial_camera_enabled: true }),
    }));
  });

  it("não oferece controles sem carregar preferências e permite tentar novamente", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValueOnce(new Error("offline")).mockImplementation(() => response(defaults)));
    render(<FeaturesPanel />);
    expect(screen.queryByRole("switch")).toBeNull();
    await screen.findByRole("alert");
    fireEvent.click(screen.getByRole("button", { name: "Tentar novamente" }));
    await screen.findByRole("switch", { name: "Escolher foto do dispositivo" });
  });

  it("não confirma gravação recusada e mantém a edição para nova tentativa", async () => {
    let reject = true;
    vi.stubGlobal("fetch", vi.fn((_path: string, init?: RequestInit) => init?.method === "PUT"
      ? response(reject ? {} : JSON.parse(String(init.body)), reject ? 503 : 200) : response(defaults)));
    render(<FeaturesPanel />);
    fireEvent.click(await screen.findByRole("switch", { name: "Tirar foto com a câmera" }));
    fireEvent.click(screen.getByRole("button", { name: "Salvar funcionalidades" }));
    await screen.findByRole("alert");
    expect(screen.queryByText("Funcionalidades salvas.")).toBeNull();
    expect((screen.getByRole("switch", { name: "Tirar foto com a câmera" }) as HTMLInputElement).checked).toBe(false);
    reject = false;
    await waitFor(() => expect((screen.getByRole("button", { name: "Salvar funcionalidades" }) as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Salvar funcionalidades" }));
    await screen.findByText("Funcionalidades salvas.");
  });
});
