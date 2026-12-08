import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({ default: ({ children, href, ...props }: React.AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => <a href={href} {...props}>{children}</a> }));
const navigation = vi.hoisted(() => ({ galleryId: "public-1" }));
vi.mock("next/navigation", () => ({ useParams: () => navigation }));
vi.mock("../client-header", () => ({ ClientHeader: () => null }));

import PublicGalleryPage from "./[galleryId]/page";

beforeEach(() => {
  HTMLElement.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  vi.unstubAllGlobals();
  navigation.galleryId = "public-1";
  vi.restoreAllMocks();
  window.sessionStorage.clear();
});

const facialContext = "a".repeat(64);

function response(value: object, status = 200) {
  if ("state" in value) value = { storage_context: facialContext, ...value };
  return Promise.resolve(new Response(JSON.stringify(value), { status })); }

describe("Galeria pública da cliente", () => {
  it("orienta a contatar o fotógrafo quando não há contato público publicado", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/facial-search")) return response({ state: "unavailable", manual_selection_available: true });
      if (path.endsWith("/comments")) return response({ comments: [] });
      if (path.endsWith("/reopening-requests")) return response({ request: null });
      if (path.endsWith("/photos")) return response({ photos: [], cart: { quantity: 0, items: [] } });
      return response({ id: "public-1", name: "Galeria", favorites_enabled: false, comments_enabled: false, folder_display_mode: "individual", support_contact_email: null });
    }));
    render(<PublicGalleryPage />);
    expect(await screen.findByRole("heading", { name: "Privacidade das suas fotos" })).toBeTruthy();
    expect(screen.getByText(/Fale com o fotógrafo pelo canal em que recebeu o convite/)).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Fale com o suporte" })).toBeNull();
  });

  it("mantém um título de galeria e repete a consulta de fotos após falha", async () => {
    let attempts = 0;
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/facial-search")) return response({ state: "unavailable", manual_selection_available: true });
      if (path.endsWith("/comments")) return response({ comments: [] });
      if (path.endsWith("/photos")) {
        return ++attempts === 1
          ? response({}, 503)
          : response({ photos: [{ id: "portrait", name: "Retrato", preview_url: "/portrait", width: 360, height: 240 }] });
      }
      return response({ id: "public-1", name: "Ensaio de outono", event_name: "Retratos", folder_display_mode: "individual" });
    }));
    render(<PublicGalleryPage />);
    expect(await screen.findByText("Não foi possível carregar as fotos")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Ensaio de outono" })).toBeTruthy();
    expect(screen.queryByRole("img", { name: "Prévia protegida de Retrato" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Tentar novamente" }));
    expect(await screen.findByRole("img", { name: "Prévia protegida de Retrato" })).toBeTruthy();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(attempts).toBe(2);
  });

  it("navega pelas pastas comuns e exclusivas de cada cliente sem mostrar as da outra", async () => {
    let recipient = "ana";
    const fetchMock = vi.fn((path: string) => {
      if (path.endsWith("/facial-search")) return response({ state: "unavailable", manual_selection_available: true });
      if (path.endsWith("/comments")) return response({ comments: [] });
      if (path.endsWith("/reopening-requests")) return response({ request: null });
      if (path.endsWith("/photos")) return response({ photos: [
        { id: "common", name: "Comum", folder_id: "folder-1", folder_name: "Fotos comuns", folder_position: 0, folder_created_at: "2026-11-01T10:00:00Z", preview_url: "/common" },
        { id: recipient, name: "Retrato", folder_id: `folder-${recipient}`, folder_name: `Fotos de ${recipient}`, folder_position: 1, folder_created_at: "2026-12-01T10:00:00Z", preview_url: "/restricted" },
      ], cart: { quantity: 0, items: [] } });
      return response({ id: "public-1", name: "Galeria", favorites_enabled: false, comments_enabled: false, folder_display_mode: "individual", support_contact_email: "privacy@example.test" });
    });
    vi.stubGlobal("fetch", fetchMock);
    const first = render(<PublicGalleryPage />);
    const common = await screen.findByRole("button", { name: "Fotos comuns (1 fotos)" });
    expect(screen.getByRole("heading", { name: "Privacidade das suas fotos" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Fale com o suporte" }).getAttribute("href")).toBe("mailto:privacy@example.test");
    const ana = screen.getByRole("button", { name: "Fotos de ana (1 fotos)" });
    expect(ana.getAttribute("aria-pressed")).toBe("true");
    expect(within(screen.getByRole("navigation", { name: "Pastas da galeria" })).getAllByRole("button")).toEqual([ana, common]);
    expect(screen.getByRole("img", { name: "Prévia protegida de Retrato" })).toBeTruthy();
    fireEvent.click(common);
    expect(common.getAttribute("aria-pressed")).toBe("true");
    const commonPreview = screen.getByRole("img", { name: "Prévia protegida de Comum" });
    expect(commonPreview.getAttribute("loading")).toBe("lazy");
    expect(commonPreview.getAttribute("decoding")).toBe("async");
    fireEvent.click(ana);
    expect(ana.getAttribute("aria-pressed")).toBe("true");
    const folderPreview = screen.getByRole("img", { name: "Prévia protegida de Retrato" });
    expect(folderPreview.getAttribute("loading")).toBe("lazy");
    expect(folderPreview.getAttribute("decoding")).toBe("async");
    expect(screen.queryByText("Fotos de bia")).toBeNull();
    first.unmount();
    recipient = "bia";
    render(<PublicGalleryPage />);
    expect(await screen.findByRole("button", { name: "Fotos de bia (1 fotos)" })).toBeTruthy();
    expect(screen.queryByText("Fotos de ana")).toBeNull();
  });

  it("registra visualização somente ao ampliar a foto", async () => {
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    const fetchMock = vi.fn((path: string) => {
      if (path.endsWith("/facial-search")) return response({ state: "unavailable", manual_selection_available: true });
      if (path.endsWith("/face-regions")) return response({ auto_threshold: 4, regions: [] });
      if (path.endsWith("/photos")) return response({ photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview", width: 360, height: 240 }] });
      if (path.endsWith("/view")) return response({ status: "viewed" });
      return response({ id: "public-1", name: "Galeria", favorites_enabled: false, comments_enabled: false });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PublicGalleryPage />);
    const expand = await screen.findByRole("button", { name: "Ampliar prévia protegida de Foto 1" });
    expect(fetchMock.mock.calls.filter(([path]) => path.endsWith("/view"))).toHaveLength(0);
    fireEvent.click(expand);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/public-galleries/public-1/photos/photo-1/view",
      expect.objectContaining({ method: "POST", credentials: "same-origin" }),
    ));
    expect(fetchMock.mock.calls.filter(([path]) => path.endsWith("/view"))).toHaveLength(1);
  });

  function mockRegionJourney(admit: () => Promise<Response>) {
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(360);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(240);
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/facial-search")) return response({ state: "consent_required", minor_search_available: true, consent_version: "v1" });
      if (path.endsWith("/latest")) return response({}, 404);
      if (path.endsWith("/face-regions")) return response({ auto_threshold: 4, regions: [{ id: "region-1", x: .2, y: .2, width: .2, height: .2 }] });
      if (path.endsWith("/face-region-searches")) return admit();
      if (path.endsWith("/photos")) return response({ photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview", width: 360, height: 240 }] });
      return response({ id: navigation.galleryId, name: "Galeria", favorites_enabled: false });
    }));
  }

  const completedProgress = { index: { ready: 1, total: 1 }, comparison: { done: 1, total: 1 } };
  const readyUpload = { id: "upload-1", status: "ready", progress: completedProgress, reference_deleted: true,
    candidates: [{ photo_id: "photo-1", rank: 1, match_class: "ambiguous" }] };

  function mockUploadJourney(admit: () => Promise<Response>, read = () => response({}, 404), photos?: Promise<Response>) {
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/facial-search")) return response({ state: "consent_required", consent_version: "v1", minor_search_available: true });
      if (path.endsWith("/latest")) return response({}, 404);
      if (path.endsWith("/facial-searches") && init?.method === "POST") return admit();
      if (path.includes("/facial-searches/")) return read();
      if (path.endsWith("/face-regions")) return response({ auto_threshold: 4, regions: [] });
      if (path.endsWith("/comments")) return response({ comments: [] });
      if (path.endsWith("/reopening-requests")) return response({ request: null });
      if (path.endsWith("/photos")) return photos ?? response({ photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview", width: 360, height: 240 }] });
      return response({ id: "public-1", name: "Galeria", favorites_enabled: false });
    });
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  async function chooseUpload(source: "library" | "camera" = "library") {
    fireEvent.click(await screen.findByRole("button", { name: "Enviar foto para procurar" }));
    if (source === "camera") {
      vi.stubGlobal("navigator", Object.create(navigator, { mediaDevices: { configurable: true, value: {
        getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop: vi.fn() }] }),
      } } }));
      vi.spyOn(HTMLVideoElement.prototype, "videoWidth", "get").mockReturnValue(1280);
      vi.spyOn(HTMLVideoElement.prototype, "videoHeight", "get").mockReturnValue(720);
      vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage: vi.fn() } as unknown as CanvasRenderingContext2D);
      vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => callback(new Blob(["jpeg"], { type: "image/jpeg" })));
      fireEvent.click(screen.getByRole("button", { name: "Usar câmera" }));
      fireEvent.click(await screen.findByRole("button", { name: "Capturar rosto" }));
      await screen.findByText("Foto selecionada e pronta para envio.");
    } else {
      fireEvent.change(screen.getByLabelText("Escolher foto JPEG da galeria do celular"), {
        target: { files: [new File(["jpeg"], "referencia.jpg", { type: "image/jpeg" })] },
      });
    }
    fireEvent.submit(screen.getByRole("button", { name: "Autorizar e procurar fotos" }).closest("form")!);
  }

  it.each(["library", "camera"] as const)("aguarda ready mesmo com barra completa e revela o resultado de %s", async (source) => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    let finish!: (value: Response) => void;
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    const fetchMock = mockUploadJourney(
      () => response({ ...readyUpload, status: "ranking", candidates: [], poll_after_ms: 1 }),
      () => pending,
    );
    render(<PublicGalleryPage />);
    await chooseUpload(source);
    await waitFor(() => expect(screen.getByRole("progressbar", { name: "Progresso da busca facial" }).getAttribute("value")).toBe("100"));
    expect(scroll).not.toHaveBeenCalled();
    expect(screen.queryByRole("region", { name: "Possibilidades encontradas" })).toBeNull();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Ampliar prévia protegida de Foto 1" })));
    expect(screen.getByRole("dialog")).toBeTruthy();
    await waitFor(() => expect(fetchMock.mock.calls.some(([path]) => path.endsWith("/facial-searches/upload-1"))).toBe(true));
    await act(async () => finish(new Response(JSON.stringify(readyUpload))));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const heading = screen.getByRole("heading", { name: "Possibilidades encontradas" });
    expect(document.activeElement).toBe(heading);
    expect(scroll).toHaveBeenCalledExactlyOnceWith({ behavior: "instant", block: "start" });
    expect(scroll.mock.instances[0]).toBe(heading);
    const body = fetchMock.mock.calls.find(([, init]) => init?.method === "POST" && init.body instanceof File)?.[1]?.body as File;
    expect(body.name).toBe(source === "camera" ? "captura-facial.jpg" : "referencia.jpg");
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Ampliar prévia protegida de Foto 1" })));
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(scroll).toHaveBeenCalledTimes(1);
  });

  it("espera as fotos carregarem antes de revelar candidatas prontas", async () => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    let finishPhotos!: (value: Response) => void;
    mockUploadJourney(() => response(readyUpload), undefined, new Promise<Response>((resolve) => { finishPhotos = resolve; }));
    render(<PublicGalleryPage />);
    await chooseUpload();
    await screen.findByText("Resultados prontos");
    expect(scroll).not.toHaveBeenCalled();
    await act(async () => finishPhotos(new Response(JSON.stringify({ photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview" }] }))));
    const heading = await screen.findByRole("heading", { name: "Possibilidades encontradas" });
    expect(document.activeElement).toBe(heading);
    expect(scroll).toHaveBeenCalledTimes(1);
  });

  it("revela o resultado de envio incerto confirmado nesta página sem reenviar", async () => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    const id = "a047be80-2163-4f80-a39e-73bb54190a42";
    vi.spyOn(crypto, "randomUUID").mockReturnValue(id);
    let reads = 0;
    const fetchMock = mockUploadJourney(
      () => Promise.reject(new TypeError("Failed to fetch")),
      () => ++reads === 1 ? response({}, 404) : response({ ...readyUpload, id }),
    );
    render(<PublicGalleryPage />);
    await chooseUpload();
    fireEvent.click(await screen.findByRole("button", { name: "Conferir envio" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const heading = await screen.findByRole("heading", { name: "Possibilidades encontradas" });
    await waitFor(() => expect(document.activeElement).toBe(heading));
    expect(scroll).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
  });

  it.each(["no_candidates", "failed", "cancelled", "expired", "no_face", "multiple_faces", "low_quality", "index_incomplete"])("não navega para resultados inexistentes no terminal %s", async (status) => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    mockUploadJourney(() => response({ ...readyUpload, status, candidates: [] }));
    render(<PublicGalleryPage />);
    await chooseUpload();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.queryByRole("region", { name: "Possibilidades encontradas" })).toBeNull();
    expect(screen.getByRole("button", { name: "Ampliar prévia protegida de Foto 1" })).toBeTruthy();
    expect(scroll).not.toHaveBeenCalled();
  });

  it("não navega se nenhuma candidata tem foto autorizada carregada", async () => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    mockUploadJourney(() => response({ ...readyUpload, candidates: [{ photo_id: "unavailable", rank: 1 }] }));
    render(<PublicGalleryPage />);
    await chooseUpload();
    await screen.findByText("Resultados prontos");
    expect(scroll).not.toHaveBeenCalled();
    expect(screen.queryByRole("region", { name: "Possibilidades encontradas" })).toBeNull();
  });

  it("preserva a posição quando consulta restaurada termina pelo polling", async () => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    window.sessionStorage.setItem(`markina:facial-search:v2:${facialContext}:public-1`, readyUpload.id);
    let reads = 0;
    mockUploadJourney(
      () => response({}, 400),
      () => response(++reads === 1 ? { ...readyUpload, status: "searching", candidates: [], poll_after_ms: 1 } : readyUpload),
    );
    render(<PublicGalleryPage />);
    await screen.findByRole("heading", { name: "Possibilidades encontradas" });
    expect(reads).toBe(2);
    expect(scroll).not.toHaveBeenCalled();
  });

  it.each(["failed", "no_candidates"])("mantém a foto e seleção manual sem salto quando a busca termina em %s", async (status) => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView").mockImplementation(() => {});
    mockRegionJourney(() => response({ id: "direct-empty", status, progress: { index: { ready: 1, total: 1 }, comparison: { done: 1, total: 1 } }, candidates: [] }));
    render(<PublicGalleryPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Ampliar prévia protegida de Foto 1" }));
    fireEvent.click(await screen.findByRole("button", { name: "Procurar pessoa no rosto 1" }));
    await waitFor(() => expect(screen.getAllByText(status === "failed" ? "A busca não foi concluída. Toque no rosto para tentar novamente." : "Nenhuma possibilidade foi encontrada.").length).toBeGreaterThan(0));
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(within(screen.getByRole("dialog")).getByRole("button", { name: "Selecionar foto" })).toBeTruthy();
    expect(scroll).not.toHaveBeenCalled();
  });

  it("respeita Retry-After e permite nova tentativa consciente", async () => {
    const clock = vi.spyOn(Date, "now").mockReturnValue(1000);
    const admit = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ detail: "Busca temporariamente ocupada." }), { status: 503, headers: { "Retry-After": "3" } })));
    mockRegionJourney(admit);
    render(<PublicGalleryPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Ampliar prévia protegida de Foto 1" }));
    fireEvent.click(await screen.findByRole("button", { name: "Procurar pessoa no rosto 1" }));
    await screen.findAllByText(/Tente novamente em 3 segundos/);
    fireEvent.click(screen.getByRole("button", { name: "Procurar pessoa no rosto 1" }));
    expect(admit).toHaveBeenCalledTimes(1);
    clock.mockReturnValue(4001);
    fireEvent.click(screen.getByRole("button", { name: "Procurar pessoa no rosto 1" }));
    await waitFor(() => expect(admit).toHaveBeenCalledTimes(2));
  });

  it("ignora resposta pendente ao trocar de galeria", async () => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView").mockImplementation(() => {});
    let complete!: (value: Response) => void;
    mockRegionJourney(() => new Promise<Response>((resolve) => { complete = resolve; }));
    const { rerender } = render(<PublicGalleryPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Ampliar prévia protegida de Foto 1" }));
    fireEvent.click(await screen.findByRole("button", { name: "Procurar pessoa no rosto 1" }));
    navigation.galleryId = "public-2";
    rerender(<PublicGalleryPage />);
    await screen.findByRole("button", { name: "Ampliar prévia protegida de Foto 1" });
    await act(async () => complete(new Response(JSON.stringify({ id: "stale-direct", status: "ready" }))));
    expect(window.sessionStorage.getItem(`markina:facial-search:v2:${facialContext}:public-1`)).toBeNull();
    expect(window.sessionStorage.getItem("markina:facial-search:public-2")).toBeNull();
    expect(scroll).not.toHaveBeenCalled();
  });

  it("busca por toque sem consentimento, evita duplicação e conduz ao resultado uma vez", async () => {
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(360);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(240);
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView").mockImplementation(() => {});
    let complete!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => { complete = resolve; });
    const fetchMock = vi.fn((path: string, _init?: RequestInit) => {
      void _init;
      if (path.endsWith("/facial-search")) return response({ state: "consent_required", minor_search_available: true, consent_version: "v1" });
      if (path.endsWith("/latest")) return response({}, 404);
      if (path.endsWith("/face-regions")) return response({ auto_threshold: 4, regions: [{ id: "region-1", x: .2, y: .2, width: .2, height: .2 }] });
      if (path.endsWith("/face-region-searches")) return pending;
      if (path.endsWith("/selection")) return response({ private_gallery_id: "private-1", cart: { quantity: 1 } });
      if (path.endsWith("/photos")) return response({ photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview", width: 360, height: 240 }], cart: { quantity: 0 } });
      return response({ id: "public-1", name: "Galeria", favorites_enabled: false });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PublicGalleryPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Ampliar prévia protegida de Foto 1" }));
    const face = await screen.findByRole("button", { name: "Procurar pessoa no rosto 1" });
    fireEvent.click(face);
    fireEvent.click(face);
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.getAllByText("Aguarde, procurando fotos…").length).toBeGreaterThan(0);
    const popup = within(screen.getByRole("dialog")).getByRole("status", { name: "Andamento da busca por rosto" });
    expect(within(popup).getByRole("progressbar").hasAttribute("value")).toBe(false);
    expect(fetchMock.mock.calls.filter(([path]) => path.endsWith("/face-region-searches"))).toHaveLength(1);
    expect(fetchMock).toHaveBeenCalledWith("/api/public-galleries/public-1/face-region-searches", expect.objectContaining({ body: JSON.stringify({ face_region_id: "region-1" }) }));
    await act(async () => complete(new Response(JSON.stringify({ id: "direct-1", status: "ready", reference_deleted: true, progress: { index: { total: 1, ready: 1 }, comparison: { total: 1, done: 1 } }, candidates: [{ photo_id: "photo-1", rank: 1, match_class: "matched" }] }), { status: 202 })));
    expect(await screen.findByRole("region", { name: "Possibilidades encontradas" })).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(scroll).toHaveBeenCalledTimes(1);
    expect(scroll).toHaveBeenCalledWith({ behavior: "instant", block: "start" });
    const heading = screen.getByRole("heading", { name: "Possibilidades encontradas" });
    expect(scroll.mock.instances[0]).toBe(heading);
    expect(document.activeElement).toBe(heading);
    fireEvent.click(screen.getByRole("button", { name: "Selecionar foto" }));
    await waitFor(() => expect(screen.getByLabelText("Resumo da seleção")).toBeTruthy());
    expect(scroll).toHaveBeenCalledTimes(1);
  });

  it.each([false, true])("atualiza progresso por polling e mantém busca após fechar a foto: %s", async (closeEarly) => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView").mockImplementation(() => {});
    const searching = { id: "direct-progress", status: "searching", reference_deleted: true, poll_after_ms: 1,
      progress: { index: { ready: 4, total: 4 }, comparison: { done: 1, total: 4 } } };
    mockRegionJourney(() => response(searching));
    const originalFetch = fetch;
    let complete!: (value: Response) => void;
    const polled = new Promise<Response>((resolve) => { complete = resolve; });
    vi.stubGlobal("fetch", vi.fn((path: string) => path.endsWith("/facial-searches/direct-progress") ? polled : originalFetch(path)));
    render(<PublicGalleryPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Ampliar prévia protegida de Foto 1" }));
    fireEvent.click(await screen.findByRole("button", { name: "Procurar pessoa no rosto 1" }));
    await waitFor(() => expect(screen.getByRole("progressbar", { name: "Progresso da busca na foto ampliada" }).getAttribute("value")).toBe("25"));
    expect((screen.getByRole("button", { name: "Procurar pessoa no rosto 1" }) as HTMLButtonElement).disabled).toBe(true);
    if (closeEarly) {
      fireEvent.click(screen.getByRole("button", { name: "Fechar" }));
      expect(screen.queryByRole("progressbar", { name: "Progresso da busca na foto ampliada" })).toBeNull();
      expect(screen.getByRole("progressbar", { name: "Progresso da busca facial" })).toBeTruthy();
    }
    await act(async () => complete(new Response(JSON.stringify({ ...searching, status: "ready", candidates: [{ photo_id: "photo-1", rank: 1, match_class: "matched" }] }))));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await screen.findByRole("region", { name: "Possibilidades encontradas" })).toBeTruthy();
    expect(scroll).toHaveBeenCalledTimes(1);
  });

  it("usa a largura útil do desktop e amplia a foto sem limitar as demais páginas", () => {
    const css = readFileSync(join(process.cwd(), "app", "globals.css"), "utf8");
    expect(css).toContain(".public-gallery-shell { display:grid;");
    expect(css).not.toContain("width:min(calc(100% - 32px),1760px)");
    expect(css).toContain(".gallery-presentation { width:100%;");
    expect(css).toContain(".gallery-presentation-dialog { width:min(100%,1600px);");
    expect(css).toContain(".gallery-presentation-grid { grid-template-columns:repeat(4,minmax(0,1fr));");
    expect(css).toContain("@media (max-width: 560px)");
  });

  it("carrega somente após autorização e mantém a primeira seleção na jornada pública", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/photos/photo-1/selection") && init?.method === "POST") return response({ status: "selected", private_gallery_id: "private-1", gallery_created: true, reference_created: true, selection_created: true, selection_expires_at: "2026-09-30T23:59:59Z", cart: { quantity: 1, total_cents: 700, savings_cents: 0 } }, 201);
      if (path.endsWith("/photos")) return response({ photos: [{ id: "photo-1", name: "Foto 1", folder_id: "folder-1", folder_name: "Retratos", preview_url: "/public-galleries/public-1/photos/photo-1/preview", selected: false }], folders: [{ id: "folder-1", name: "Retratos", position: 0, access_expires_at: "2027-09-30T23:59:59Z", access_open: true, media_state: "available", can_request_reopening: false, reopening_request: null }], private_gallery_id: null, cart: { quantity: 0, items: [] } });
      return response({ id: "public-1", name: "Festa escolar", event_name: "Formatura", description: "Escolha suas fotos", access_mode: "standard", photos_url: "/public-galleries/public-1/photos", selection_expires_at: null });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PublicGalleryPage />);
    expect(screen.getByText("Abrindo Galeria pública")).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: "Selecionar foto" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/public-galleries/public-1/photos/photo-1/selection",
      expect.objectContaining({ method: "POST", credentials: "same-origin" }),
    ));
    expect(await screen.findByText("Sua seleção foi iniciada e ficará salva nesta galeria.")).toBeTruthy();
    expect(screen.getByLabelText("Prazo para novas seleções").textContent).toContain("30/09/2027");
    expect(fetchMock.mock.calls.filter(([path]) => path.endsWith("/public-galleries/public-1/photos"))).toHaveLength(1);
    expect((screen.getByRole("button", { name: /Desmarcar/ }) as HTMLButtonElement).disabled).toBe(false);
    expect(screen.getByLabelText("Resumo da seleção").textContent).toContain("1 foto");
    expect(screen.getByLabelText("Resumo da seleção").textContent).toContain("7,00");
    const proceed = within(screen.getByLabelText("Resumo da seleção")).getByRole("link", { name: "Prosseguir" });
    expect(proceed.getAttribute("href")).toBe("/library/cart");
    expect(proceed.className).toContain("selection-summary__proceed");
  });

  it("identifica a pasta expirada e solicita reabertura com o escopo daquela pasta", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/reopening-requests") && init?.method === "POST") {
        return response({ id: "reopen-1", status: "pending" }, 201);
      }
      if (path.endsWith("/photos")) return response({ photos: [], folders: [{
        id: "folder-private-1", name: "Retratos da Ana", position: 0,
        access_expires_at: "2026-09-01T00:00:00Z", access_open: false,
        media_state: "available", can_request_reopening: true, reopening_request: null,
      }], cart: { quantity: 0, items: [] } });
      return response({ id: "public-1", name: "Formatura", event_name: null, description: null,
        access_mode: "standard", photos_url: "/photos" });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PublicGalleryPage />);

    expect(await screen.findByText("O prazo desta pasta terminou e as fotos não estão disponíveis no momento.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Solicitar reabertura desta pasta" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/public-galleries/public-1/reopening-requests",
      expect.objectContaining({
        method: "POST",
        body: expect.stringContaining('"folder_id":"folder-private-1"'),
      }),
    ));
    expect(await screen.findByText("Reabertura solicitada. Aguarde a resposta do fotógrafo.")).toBeTruthy();
    expect(screen.queryByRole("img", { name: /Prévia protegida/ })).toBeNull();
  });

  it("mantém o aviso de recuperação sem expor fotos enquanto a pasta está no arquivo frio", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/photos")) return response({ photos: [], folders: [{
        id: "folder-cold", name: "Retratos", position: 0,
        access_expires_at: "2026-09-01T00:00:00Z", access_open: false,
        media_state: "archived", can_request_reopening: false, reopening_request: null,
      }], cart: { quantity: 0, items: [] } });
      return response({ id: "public-1", name: "Formatura", event_name: null, description: null,
        access_mode: "standard", photos_url: "/photos" });
    }));
    render(<PublicGalleryPage />);

    expect(await screen.findByText("Esta pasta está no arquivo frio. Sua seleção continua salva; fale com o fotógrafo para solicitar a recuperação.")).toBeTruthy();
    expect(screen.queryByRole("img", { name: /Prévia protegida/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Selecionar foto" })).toBeNull();
  });

  it("mantém a coleção visível quando o carrinho está vazio, sem atalho privado", async () => {
    let finishPhotos!: (value: Response) => void;
    const photosResponse = new Promise<Response>((resolve) => { finishPhotos = resolve; });
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/photos")) return photosResponse;
      if (path.endsWith("/facial-search")) return response({ state: "unavailable", manual_selection_available: true });
      if (path.endsWith("/facial-searches/latest")) return response({ detail: "Consulta indisponível" }, 404);
      return response({ id: "public-1", name: "Festa", event_name: null, description: null, access_mode: "standard", photos_url: "/photos", private_gallery_id: "private-1" });
    }));

    render(<PublicGalleryPage />);

    expect(screen.queryByRole("link", { name: "Minha galeria" })).toBeNull();
    expect(await screen.findByText("Carregando fotos")).toBeTruthy();

    await act(async () => {
      finishPhotos(new Response(JSON.stringify({
          photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview", selected: false, commercial_state: "payment_reported" }],
          private_gallery_id: "private-1",
          cart: { quantity: 0, items: [] },
        }), { status: 200 }));
    });
    expect(await screen.findByRole("img", { name: "Prévia protegida de Foto 1" })).toBeTruthy();
    expect(screen.queryByLabelText("Resumo da seleção")).toBeNull();
  });

  it("não mostra grade coletiva ou não autorizada quando o backend nega", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Acesso não autorizado." }), { status: 403 })));
    render(<PublicGalleryPage />);
    expect(await screen.findByText("Galeria indisponível")).toBeTruthy();
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.queryByRole("button", { name: "Selecionar foto" })).toBeNull();
  });

  it("mantém a grade e informa erro sem simular seleção", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => {
      if (init?.method === "POST") return response({ detail: "Prazo de seleção expirado." }, 409);
      if (path.endsWith("/photos")) return response({ photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview" }] });
      return response({ id: "public-1", name: "Festa", event_name: null, description: null, access_mode: "invite_only", photos_url: "/photos" });
    }));
    render(<PublicGalleryPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Selecionar foto" }));
    expect(await screen.findByText("Prazo de seleção expirado.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Selecionar foto" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("restaura seleção persistida e permite desmarcar pelo backend", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/photos/photo-1/selection") && init?.method === "DELETE") return response({ status: "unselected", private_gallery_id: null, gallery_closed: true, cart: { quantity: 0, items: [] } });
      if (path.endsWith("/photos")) return response({ photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview", selected: true }], private_gallery_id: "private-1", cart: { quantity: 1, total_cents: 700, items: [{ id: "photo-1", name: "Foto 1" }] } });
      return response({ id: "public-1", name: "Festa", event_name: null, description: null, access_mode: "standard", photos_url: "/photos" });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PublicGalleryPage />);

    fireEvent.click(await screen.findByRole("button", { name: /Desmarcar/ }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/public-galleries/public-1/photos/photo-1/selection",
      expect.objectContaining({ method: "DELETE", credentials: "same-origin" }),
    ));
    expect(await screen.findByText("A foto foi removida da sua seleção.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Selecionar foto" })).toBeTruthy();
    expect(screen.queryByLabelText("Resumo da seleção")).toBeNull();
  });

  it("consente, conduz ao resultado e seleciona candidata sem repetir a rolagem", async () => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/facial-search") && !init?.method) return response({ state: "consent_required", manual_selection_available: true, minor_search_available: true, minor_representation_reference: "representation-opaque-1", consent_version: "consent-v1", legal_notice_version: "notice-v1", reference_retention_seconds: 900, candidate_retention_seconds: 86400 });
      if (path.endsWith("/facial-searches") && init?.method === "POST") return response({ id: "request-1", gallery_id: "public-1", status: "ready", progress: { index: { ready: 3, total: 3 }, comparison: { done: 3, total: 3 } }, reference_deleted: true, expires_at: new Date(Date.now() + 60_000).toISOString(), candidates: [{ photo_id: "photo-1", rank: 3, quality_band: "other", match_class: "ambiguous" }, { photo_id: "photo-2", rank: 1, quality_band: "best", match_class: "matched" }, { photo_id: "photo-3", rank: 2, quality_band: "best", match_class: "matched" }, { photo_id: "photo-2", rank: 8, quality_band: "other", match_class: "ambiguous" }] }, 202);
      if (path.includes("/candidates/photo-2/selection") && init?.method === "POST") return response({ status: "selected", private_gallery_id: "private-1", gallery_created: true, reference_created: true, selection_created: true, cart: { quantity: 1, total_cents: 700 } }, 201);
      if (path.endsWith("/public-galleries/public-1/photos/photo-2/favorite") && init?.method === "POST") return response({ status: "favorited" }, 201);
      if (path.includes("/candidates/photo-1") && init?.method === "DELETE") return response({ rejected: true });
      if (path.endsWith("/photos")) return response({ photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview-1", selected: false, favorited: false }, { id: "photo-2", name: "Foto 2", preview_url: "/preview-2", selected: false, favorited: false }, { id: "photo-3", name: "Foto 3", preview_url: "/preview-3", selected: false, favorited: false }], cart: { quantity: 0, items: [] } });
      return response({ id: "public-1", name: "Festa", event_name: null, description: null, access_mode: "standard", photos_url: "/photos", favorites_enabled: true });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PublicGalleryPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Enviar foto para procurar" }));
    expect(screen.getByText(/Autorizo, de forma livre, informada e específica/)).toBeTruthy();
    expect(screen.getByText(/Não há cadastro biométrico permanente/)).toBeTruthy();
    const file = new File(["jpeg"], "referencia.jpg", { type: "image/jpeg" });
    fireEvent.change(screen.getByLabelText("Escolher foto JPEG da galeria do celular"), { target: { files: [file] } });
    expect((screen.getByRole("checkbox", { name: /Autorizo a busca facial/ }) as HTMLInputElement).checked).toBe(true);
    fireEvent.submit(screen.getByRole("button", { name: "Autorizar e procurar fotos" }).closest("form")!);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/public-galleries/public-1/facial-searches",
      expect.objectContaining({
        headers: expect.objectContaining({
          "x-facial-subject-declaration": "conditional",
          "x-facial-consent-accepted": "true",
        }),
      }),
    ));

    expect(await screen.findByText("Correspondências")).toBeTruthy();
    expect(screen.getByText("Possíveis correspondências")).toBeTruthy();
    expect(screen.getByText("Sem imagem temporária nesta busca")).toBeTruthy();
    const featured = screen.getByRole("region", { name: "Possibilidades encontradas" });
    const heading = within(featured).getByRole("heading", { name: "Possibilidades encontradas" });
    expect(document.activeElement).toBe(heading);
    expect(scroll).toHaveBeenCalledExactlyOnceWith({ behavior: "instant", block: "start" });
    expect(scroll.mock.instances[0]).toBe(heading);
    const fullCollection = screen.getByRole("heading", { name: "Fotos disponíveis" });
    expect(featured.compareDocumentPosition(fullCollection) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect([...featured.querySelectorAll("img")].map((image) => image.getAttribute("alt"))).toEqual([
      "Prévia protegida de Foto 2",
      "Prévia protegida de Foto 3",
      "Prévia protegida de Foto 1",
    ]);
    fireEvent.click(featured.querySelectorAll<HTMLButtonElement>("button[aria-pressed='false']")[0]);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/public-galleries/public-1/facial-searches/request-1/candidates/photo-2/selection",
      expect.objectContaining({ method: "POST" }),
    ));
    expect(screen.getByLabelText("Resumo da seleção").textContent).toContain("1 foto");
    expect(within(screen.getByLabelText("Resumo da seleção")).getByRole("link", { name: "Prosseguir" })).toBeTruthy();
    fireEvent.click(screen.getAllByRole("button", { name: "Favoritar" })[0]);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/public-galleries/public-1/photos/photo-2/favorite",
      expect.objectContaining({ method: "POST", credentials: "same-origin" }),
    ));
    expect(screen.getAllByRole("button", { name: "Remover dos favoritos" }).length).toBeGreaterThan(0);
    expect(screen.queryByText("Favoritar")).toBeNull();
    expect(screen.queryByRole("button", { name: /Não é (esta|essa) pessoa/ })).toBeNull();
    expect(fetchMock.mock.calls.some(([path, options]) => path.includes("/candidates/") && options?.method === "DELETE")).toBe(false);
    expect(scroll).toHaveBeenCalledTimes(1);
  });

  it("retoma pelo request opaco após refresh sem guardar a imagem", async () => {
    window.sessionStorage.setItem(`markina:facial-search:v2:${facialContext}:public-1`, "request-restored");
    const fetchMock = vi.fn((path: string) => {
      if (path.endsWith("/facial-search")) return response({ state: "consent_required", manual_selection_available: true, minor_search_available: false, consent_version: "consent-v1" });
      if (path.endsWith("/facial-searches/request-restored")) return response({ id: "request-restored", gallery_id: "public-1", status: "searching", progress: { index: { ready: 1, total: 1 }, comparison: { done: 0, total: 1 } }, reference_deleted: false, expires_at: new Date(Date.now() + 60_000).toISOString(), candidates: [] });
      if (path.endsWith("/photos")) return response({ photos: [] });
      return response({ id: "public-1", name: "Festa", event_name: null, description: null, access_mode: "standard", photos_url: "/photos" });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PublicGalleryPage />);
    expect(await screen.findByText("Procurando possibilidades")).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/public-galleries/public-1/facial-searches/request-restored",
      expect.objectContaining({ credentials: "same-origin" }),
    );
    expect(window.sessionStorage.getItem(`markina:facial-search:v2:${facialContext}:public-1`)).toBe("request-restored");
    expect(document.querySelector("img[src*='referencia']")).toBeNull();
  });

  it("recupera a consulta mais recente após fechar a aba e mantém melhores resultados no topo", async () => {
    const scroll = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    const fetchMock = vi.fn((path: string) => {
      if (path.endsWith("/facial-search")) return response({ state: "unavailable", manual_selection_available: true, minor_search_available: false });
      if (path.endsWith("/facial-searches/latest")) return response({ id: "latest-request", gallery_id: "public-1", status: "ready", progress: { index: { ready: 2, total: 2 }, comparison: { done: 2, total: 2 } }, reference_deleted: true, expires_at: new Date(Date.now() + 60_000).toISOString(), candidates: [{ photo_id: "photo-2", rank: 1, quality_band: "best", match_class: "matched" }, { photo_id: "photo-1", rank: 2, quality_band: "other", match_class: "ambiguous" }] });
      if (path.endsWith("/photos")) return response({ photos: [{ id: "photo-1", name: "Foto 1", preview_url: "/preview-1" }, { id: "photo-2", name: "Foto 2", preview_url: "/preview-2" }] });
      return response({ id: "public-1", name: "Festa", event_name: null, description: null, access_mode: "standard", photos_url: "/photos" });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PublicGalleryPage />);

    expect(await screen.findByText("Correspondências")).toBeTruthy();
    expect(screen.getByText("Possíveis correspondências")).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/public-galleries/public-1/facial-searches/latest",
      { credentials: "same-origin", cache: "no-store" },
    );
    expect(window.sessionStorage.getItem(`markina:facial-search:v2:${facialContext}:public-1`)).toBe("latest-request");
    expect(scroll).not.toHaveBeenCalled();
  });

  it("leva o foco ao consentimento e permite cancelar por teclado", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/facial-search")) return response({ state: "consent_required", manual_selection_available: true, minor_search_available: false, consent_version: "consent-v1", legal_notice_version: "notice-v1" });
      if (path.endsWith("/photos")) return response({ photos: [] });
      return response({ id: "public-1", name: "Festa", event_name: null, description: null, access_mode: "standard", photos_url: "/photos" });
    }));
    render(<PublicGalleryPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Enviar foto para procurar" }));
    const dialog = screen.getByRole("dialog", { name: "Busca facial nesta galeria" });
    expect(document.activeElement).toBe(dialog);
    expect(dialog.getAttribute("aria-describedby")).toContain("facial-consent-purpose");
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Busca facial nesta galeria" })).toBeNull();
  });
});
