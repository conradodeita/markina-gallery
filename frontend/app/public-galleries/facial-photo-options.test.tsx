import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { FacialSearchResult } from "../facial-search-client";
import { FacialSearchPanel } from "./facial-search-panel";

const guidance = "Encontre a primeira foto, em seguida clique no rosto para encontrar as demais fotos";
const context = "c".repeat(64);
const available = { state: "consent_required", storage_context: context, manual_selection_available: true,
  minor_search_available: true, consent_version: "v1", facial_library_enabled: true, facial_camera_enabled: true };
const queued: FacialSearchResult = { id: "request-1", gallery_id: "gallery", status: "queued",
  progress: { index: { ready: 2, total: 2 }, comparison: { done: 0, total: 2 } }, reference_deleted: false,
  expires_at: "2099-01-01T00:00:00Z", poll_after_ms: 2000,
  estimate: { remaining_items: 2, seconds: null, confidence: "unavailable" } };
const response = (value: object, status = 200, headers?: HeadersInit) => Promise.resolve(new Response(JSON.stringify(value), { status, headers }));
const file = () => new File(["synthetic-jpeg"], "reference.jpg", { type: "image/jpeg" });
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); sessionStorage.clear(); });

describe("opções de foto da galeria", () => {
  it.each([[true, true], [false, true], [true, false], [false, false]])("mostra apenas os caminhos permitidos %s/%s", async (library, camera) => {
    vi.stubGlobal("fetch", vi.fn((path: string) => path.endsWith("/facial-search")
      ? response({ ...available, facial_library_enabled: library, facial_camera_enabled: camera }) : response({}, 404)));
    render(<FacialSearchPanel galleryId="gallery" result={null} onResult={vi.fn()} />);
    await screen.findByRole("heading", { name: "Procurar por reconhecimento facial" });
    if (!library && !camera) {
      expect(screen.getByText(guidance)).toBeTruthy();
      expect(screen.queryByRole("button", { name: "Enviar foto para procurar" })).toBeNull();
      return;
    }
    fireEvent.click(screen.getByRole("button", { name: "Enviar foto para procurar" }));
    expect(!!screen.queryByLabelText("Escolher foto JPEG da galeria do celular")).toBe(library);
    expect(!!screen.queryByRole("button", { name: "Escolher foto do celular" })).toBe(library);
    expect(!!screen.queryByRole("button", { name: "Usar câmera" })).toBe(camera);
  });

  it("não oferece seletor alternativo quando apenas câmera está ligada e ela está indisponível", async () => {
    vi.stubGlobal("navigator", { mediaDevices: undefined });
    vi.stubGlobal("fetch", vi.fn((path: string) => path.endsWith("/facial-search")
      ? response({ ...available, facial_library_enabled: false }) : response({}, 404)));
    render(<FacialSearchPanel galleryId="gallery" result={null} onResult={vi.fn()} />);
    fireEvent.click(await screen.findByRole("button", { name: "Enviar foto para procurar" }));
    fireEvent.click(screen.getByRole("button", { name: "Usar câmera" }));
    expect(screen.getByRole("alert").textContent).not.toContain("Escolha uma foto do dispositivo");
    expect(document.querySelector('input[type="file"]')).toBeNull();
  });

  it("captura pela câmera existente e declara apenas o caminho de envio", async () => {
    const stop = vi.fn();
    vi.stubGlobal("navigator", { mediaDevices: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }) } });
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage: vi.fn() } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => callback(new Blob(["synthetic-jpeg"], { type: "image/jpeg" })));
    const fetchMock = vi.fn((path: string, init?: RequestInit) => path.endsWith("/facial-search")
      ? response({ ...available, facial_library_enabled: false }) : init?.method === "POST" ? response(queued, 202) : response({}, 404));
    vi.stubGlobal("fetch", fetchMock);
    render(<FacialSearchPanel galleryId="gallery" result={null} onResult={vi.fn()} />);
    fireEvent.click(await screen.findByRole("button", { name: "Enviar foto para procurar" }));
    fireEvent.click(screen.getByRole("button", { name: "Usar câmera" }));
    const capture = await screen.findByRole("button", { name: "Capturar rosto" });
    const video = screen.getByLabelText("Enquadramento ao vivo da câmera");
    Object.defineProperty(video, "videoWidth", { value: 640 });
    Object.defineProperty(video, "videoHeight", { value: 480 });
    fireEvent.click(capture);
    await screen.findByText("Foto selecionada e pronta para envio.");
    fireEvent.click(screen.getByRole("button", { name: "Autorizar e procurar fotos" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true));
    const headers = fetchMock.mock.calls.find(([, init]) => init?.method === "POST")![1]!.headers;
    expect(headers).toEqual(expect.objectContaining({ "x-facial-photo-source": "camera", "x-facial-consent-accepted": "true" }));
    expect(stop).toHaveBeenCalledOnce();
  });

  it("descarta arquivo do caminho desabilitado com o diálogo aberto", async () => {
    let library = true;
    vi.stubGlobal("fetch", vi.fn((path: string) => path.endsWith("/facial-search")
      ? response({ ...available, facial_library_enabled: library }) : response({}, 404)));
    render(<FacialSearchPanel galleryId="gallery" result={null} onResult={vi.fn()} />);
    fireEvent.click(await screen.findByRole("button", { name: "Enviar foto para procurar" }));
    fireEvent.change(screen.getByLabelText("Escolher foto JPEG da galeria do celular"), { target: { files: [file()] } });
    expect(screen.getByText("Foto selecionada e pronta para envio.")).toBeTruthy();
    library = false;
    fireEvent.focus(window);
    await waitFor(() => expect(screen.queryByText("Foto selecionada e pronta para envio.")).toBeNull());
    expect(screen.queryByLabelText("Escolher foto JPEG da galeria do celular")).toBeNull();
    expect((screen.getByRole("button", { name: "Autorizar e procurar fotos" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("atualiza preferência recusada sem tratar como sessão inválida nem limpar resultado", async () => {
    let library = true;
    const onResult = vi.fn();
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/facial-search")) return response({ ...available, facial_library_enabled: library });
      if (init?.method === "POST") {
        library = false;
        return response({ detail: "Opção desabilitada." }, 409, { "X-Facial-Error-Code": "photo_source_disabled" });
      }
      return response({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<FacialSearchPanel galleryId="gallery" result={null} onResult={onResult} />);
    fireEvent.click(await screen.findByRole("button", { name: "Enviar foto para procurar" }));
    fireEvent.change(screen.getByLabelText("Escolher foto JPEG da galeria do celular"), { target: { files: [file()] } });
    fireEvent.click(screen.getByRole("button", { name: "Autorizar e procurar fotos" }));
    await screen.findByText("Opção desabilitada.");
    expect(screen.queryByLabelText("Escolher foto JPEG da galeria do celular")).toBeNull();
    expect(onResult).not.toHaveBeenCalled();
    expect(fetchMock.mock.calls.find(([, init]) => init?.method === "POST")![1]!.headers).toEqual(expect.objectContaining({ "x-facial-photo-source": "library" }));
  });

  it("respeita troca de contexto autenticado ao atualizar uma preferência recusada", async () => {
    let changed = false;
    const onResult = vi.fn();
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/facial-search")) return response({ ...available, storage_context: changed ? "e".repeat(64) : context });
      if (init?.method === "POST") {
        changed = true;
        return response({ detail: "Opção desabilitada." }, 409, { "X-Facial-Error-Code": "photo_source_disabled" });
      }
      return response({}, 404);
    }));
    render(<FacialSearchPanel galleryId="gallery" result={null} onResult={onResult} />);
    fireEvent.click(await screen.findByRole("button", { name: "Enviar foto para procurar" }));
    fireEvent.change(screen.getByLabelText("Escolher foto JPEG da galeria do celular"), { target: { files: [file()] } });
    fireEvent.click(screen.getByRole("button", { name: "Autorizar e procurar fotos" }));
    await waitFor(() => expect(onResult).toHaveBeenCalledWith(null));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it.each(["queued", "ready"] as const)("preserva consulta %s e sua retomada ao desligar as duas opções", async (status) => {
    let enabled = true;
    const result = { ...queued, status };
    const onResult = vi.fn();
    const fetchMock = vi.fn((path: string) => path.endsWith("/facial-search")
      ? response({ ...available, facial_library_enabled: enabled, facial_camera_enabled: enabled }) : response(result));
    vi.stubGlobal("fetch", fetchMock);
    render(<FacialSearchPanel galleryId="gallery" result={result} onResult={onResult} />);
    await screen.findByText(status === "queued" ? "Busca na fila" : "Resultados prontos");
    enabled = false;
    await act(async () => { fireEvent.focus(window); });
    await screen.findByText(guidance);
    expect(screen.getByText(status === "queued" ? "Busca na fila" : "Resultados prontos")).toBeTruthy();
    expect(onResult).not.toHaveBeenCalledWith(null);
    expect(screen.queryByRole("button", { name: "Nova busca" })).toBeNull();
    expect(sessionStorage.getItem(`markina:facial-search:v2:${context}:gallery`)).toBe(result.id);
  });
});
