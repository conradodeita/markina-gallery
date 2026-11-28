import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/link", () => ({ default: ({ children, href, ...props }: { children: React.ReactNode; href: string }) => <a href={href} {...props}>{children}</a> }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), useParams: () => ({ sourceId: "source-1" }) }));

import * as sourceUpload from "../../../../../upload-jpeg";
import GalleryEditor from "./gallery-editor";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  push.mockReset();
});

const editor = {
  gallery: {
    id: "source-1", name: "Festa escolar", event_name: "Festa 2026", description: "", active: true,
    access_mode: "invite_only", unlisted_link: null,
    public_link: { status: "active", capability_id: "capability-1", expires_at: null, secret_available: false },
    cover_photo_id: null, cover_preview_url: null, folder_display_mode: "individual", cover_title_font: "system-sans",
    cover_title_color: "#FFFFFF", cover_title_size: 32, cover_title_position: "bottom-left",
  },
  steps: [
    { id: "ajustes", label: "Ajustes", status: "complete", available: true },
    { id: "vendas", label: "Vendas", status: "unavailable", available: false },
    { id: "detalhes", label: "Detalhes", status: "pending", available: true },
    { id: "imagens", label: "Imagens", status: "pending", available: true },
    { id: "clientes", label: "Clientes", status: "pending", available: true },
  ],
  counts: { folders: 1, registrations: 0, derived_galleries: 0 },
  capabilities: { sales_configuration: false, visual_customization: true, folder_management: true, client_links: true },
  actions: { can_create_folder: true, can_upload: true },
};

const folder = {
  id: "folder-a", name: "Festa", status: "released", position: 0, photo_count: 0, preview_url: null,
  audience_scope: "all", released_at: "2026-11-01T00:00:00Z", access_duration_days: 30,
};
const terms = {
  version: "terms-2026-11-01",
  text: "Termos publicados\nDocumento integral de teste.",
  test_only: false,
};
const wallet = { mode: "unmetered", available_credits: null, reserved_credits: 0, pending_operations: 0 };
const processing = {
  revision: 0, facial_mode: "off", preview_strength: 50, preview_exposure_tenths: 0,
  effective_preview: { enabled: false }, facial_available: false, facial_allowed: false, total_photos: 0,
  preview_counts: { queued: 0, processing: 0, ready: 0, failed: 0, cancelled: 0 },
  facial_counts: { completed: 0, queued: 0, processing: 0, failed: 0 }, comparison_photo_id: null,
  facial_progress: { state: "waiting", total: 0, waiting_previews: 0, unindexed: 0, detected_faces: 0 },
};

function response(value: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(value), {
    status,
    headers: { "content-type": "application/json" },
  }));
}

function makeFetchMock(handler: (path: string, init?: RequestInit) => Promise<Response>) {
  return vi.fn((input: RequestInfo | URL, init?: RequestInit) => handler(String(input), init));
}

function setupPage(fetchMock: ReturnType<typeof makeFetchMock>) {
  vi.stubGlobal("fetch", fetchMock);
  return render(<GalleryEditor sourceId="source-1" step="imagens" />);
}

async function selectFiles(container: HTMLElement, names = ["foto.jpg"]) {
  await screen.findByRole("button", { name: "Abrir pasta Festa" });
  fireEvent.click(screen.getByRole("button", { name: "Abrir pasta Festa" }));
  const input = container.querySelector('input[name="jpeg"]') as HTMLInputElement;
  const form = input.closest("form")!;
  vi.spyOn(form, "requestSubmit").mockImplementation(() => { fireEvent.submit(form); });
  fireEvent.change(input, { target: { files: names.map((name) => new File(["jpeg"], name, { type: "image/jpeg" })) } });
  return input;
}

function baseFetch(path: string, init?: RequestInit) {
  if (path.endsWith("/editor")) return response(editor);
  if (path.split("?")[0].endsWith("/folders")) return response({ folders: [folder] });
  if (path.endsWith("/photos")) return response(init?.method === "POST" ? { id: "photo-1" } : { photos: [] }, init?.method === "POST" ? 201 : 200);
  if (path.endsWith("/credits/wallet")) return response({ wallet });
  if (path.endsWith("/credit-operation")) return response({ wallet, operation: null });
  if (path.endsWith("/processing")) return response(processing);
  return response({});
}

describe("Terms no upload do editor", () => {
  it("faz preflight antes de registrar arquivos, exige aceite e nunca reenvia automaticamente", async () => {
    const fetchMock = makeFetchMock(async (path, init) => {
      if (path === "/api/admin/onboarding") return response({ profile_complete: true, terms_available: true, terms_accepted: false });
      if (path === "/api/admin/onboarding/terms") return response(terms);
      if (path === "/api/admin/onboarding/terms/accept" && init?.method === "POST") {
        return response({ terms_accepted: true, version: terms.version });
      }
      return baseFetch(path, init);
    });
    const duplicateCheck = vi.spyOn(sourceUpload, "confirmDuplicateJpegs").mockImplementation(async (items) => ({
      items, duplicateCount: 0, duplicateIndexes: [], skippedCount: 0, confirmed: false,
    }));
    const transfer = vi.spyOn(sourceUpload, "uploadJpeg").mockResolvedValue();
    const { container } = setupPage(fetchMock);
    const input = await selectFiles(container);

    expect(await screen.findByRole("dialog", { name: "Termos de uso necessários para enviar fotos" })).toBeTruthy();
    expect(screen.getByRole("region", { name: "Texto integral dos Termos de uso, versão " + terms.version }).textContent)
      .toContain("Documento integral de teste.");
    expect(input.files).toHaveLength(1);
    expect(duplicateCheck).not.toHaveBeenCalled();
    expect(transfer).not.toHaveBeenCalled();
    expect(fetchMock.mock.calls.some(([path, init]) => String(path).endsWith("/photos") && init?.method === "POST")).toBe(false);

    const checkbox = screen.getByRole("checkbox", { name: "Li e aceito os Termos de uso, versão " + terms.version });
    expect((checkbox as HTMLInputElement).checked).toBe(false);
    expect((screen.getByRole("button", { name: "Aceitar Termos" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(checkbox);
    fireEvent.click(screen.getByRole("button", { name: "Aceitar Termos" }));

    expect(await screen.findByText(/Aceite registrado para a versão exibida/)).toBeTruthy();
    expect(transfer).not.toHaveBeenCalled();
    expect(fetchMock.mock.calls.some(([path, init]) => String(path).endsWith("/photos") && init?.method === "POST")).toBe(false);
  });

  it("bloqueia quando status/API não prova os pré-requisitos e oferece Configurações", async () => {
    const fetchMock = makeFetchMock(async (path, init) => {
      if (path === "/api/admin/onboarding") return response({ detail: "Indisponível" }, 503);
      return baseFetch(path, init);
    });
    const transfer = vi.spyOn(sourceUpload, "uploadJpeg").mockResolvedValue();
    const { container } = setupPage(fetchMock);
    await selectFiles(container);

    expect((await screen.findByRole("alert")).textContent).toContain("O upload continua bloqueado");
    expect(screen.getByRole("link", { name: "Abrir Configurações" }).getAttribute("href")).toContain("/admin/settings");
    expect(transfer).not.toHaveBeenCalled();
    expect(fetchMock.mock.calls.some(([path, init]) => String(path).endsWith("/photos") && init?.method === "POST")).toBe(false);
  });

  it("bloqueia perfil incompleto antes de carregar Termos ou processar fotos", async () => {
    let termsRead = false;
    const fetchMock = makeFetchMock(async (path, init) => {
      if (path === "/api/admin/onboarding") {
        return response({ profile_complete: false, terms_available: true, terms_accepted: false });
      }
      if (path === "/api/admin/onboarding/terms") termsRead = true;
      return baseFetch(path, init);
    });
    const duplicateCheck = vi.spyOn(sourceUpload, "confirmDuplicateJpegs");
    const transfer = vi.spyOn(sourceUpload, "uploadJpeg").mockResolvedValue();
    const { container } = setupPage(fetchMock);
    await selectFiles(container);

    expect((await screen.findByRole("alert")).textContent).toContain("Complete o perfil do fotógrafo");
    expect(screen.getByRole("link", { name: "Abrir Configurações" }).getAttribute("href")).toContain("/admin/settings");
    expect(termsRead).toBe(false);
    expect(duplicateCheck).not.toHaveBeenCalled();
    expect(transfer).not.toHaveBeenCalled();
    expect(fetchMock.mock.calls.some(([path, init]) => String(path).endsWith("/photos") && init?.method === "POST")).toBe(false);
  });

  it("mantém upload legado sem onboarding ativo sob o gate do servidor existente", async () => {
    const fetchMock = makeFetchMock(async (path, init) => {
      if (path === "/api/admin/onboarding") return response({ detail: "Acesso negado." }, 403);
      return baseFetch(path, init);
    });
    vi.spyOn(sourceUpload, "confirmDuplicateJpegs").mockImplementation(async (items) => ({
      items, duplicateCount: 0, duplicateIndexes: [], skippedCount: 0, confirmed: false,
    }));
    const transfer = vi.spyOn(sourceUpload, "uploadJpeg").mockResolvedValue();
    vi.spyOn(sourceUpload, "jpegStorageKey").mockImplementation(async (_sourceId, _folderId, file) => file.name);
    const { container } = setupPage(fetchMock);
    await selectFiles(container);

    await waitFor(() => expect(transfer).toHaveBeenCalledOnce());
    expect(screen.queryByRole("dialog", { name: "Termos de uso necessários para enviar fotos" })).toBeNull();
  });

  it("recarrega a versão após 409 de aceite e exige nova confirmação desmarcada", async () => {
    let currentTerms: { version: string; text: string; test_only: boolean } = { ...terms };
    const fetchMock = makeFetchMock(async (path, init) => {
      if (path === "/api/admin/onboarding") return response({ profile_complete: true, terms_available: true, terms_accepted: false });
      if (path === "/api/admin/onboarding/terms") return response(currentTerms);
      if (path === "/api/admin/onboarding/terms/accept" && init?.method === "POST") {
        currentTerms = { version: "terms-2026-11-02", text: "Termos atualizados.", test_only: false };
        return response({ detail: "Os termos mudaram." }, 409);
      }
      return baseFetch(path, init);
    });
    const { container } = setupPage(fetchMock);
    await selectFiles(container);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Li e aceito os Termos de uso, versão " + terms.version }));
    fireEvent.click(screen.getByRole("button", { name: "Aceitar Termos" }));

    expect(await screen.findByText("Versão terms-2026-11-02")).toBeTruthy();
    expect(screen.getByText("Os Termos ou o perfil mudaram durante a leitura. Confira a informação atualizada antes de confirmar novamente.")).toBeTruthy();
    expect((screen.getByRole("checkbox", { name: "Li e aceito os Termos de uso, versão terms-2026-11-02" }) as HTMLInputElement).checked).toBe(false);
    expect(fetchMock.mock.calls.some(([path, init]) => String(path).endsWith("/photos") && init?.method === "POST")).toBe(false);
  });

  it("para o lote no primeiro 409 de onboarding e não inicia a próxima foto", async () => {
    let statusTermsAccepted = true;
    let registrationCount = 0;
    const fetchMock = makeFetchMock(async (path, init) => {
      if (path === "/api/admin/onboarding") return response({ profile_complete: true, terms_available: true, terms_accepted: statusTermsAccepted });
      if (path === "/api/admin/onboarding/terms") return response(terms);
      if (path.endsWith("/photos") && init?.method === "POST") {
        registrationCount += 1;
        statusTermsAccepted = false;
        return response({ detail: {
          code: "photographer_onboarding_required", settings_url: "/admin/settings",
          profile_complete: true, terms_accepted: false,
        } }, 409);
      }
      return baseFetch(path, init);
    });
    vi.spyOn(sourceUpload, "confirmDuplicateJpegs").mockImplementation(async (items) => ({
      items, duplicateCount: 0, duplicateIndexes: [], skippedCount: 0, confirmed: false,
    }));
    const transfer = vi.spyOn(sourceUpload, "uploadJpeg").mockResolvedValue();
    vi.spyOn(sourceUpload, "jpegStorageKey").mockImplementation(async (_sourceId, _folderId, file) => file.name);
    const { container } = setupPage(fetchMock);
    await selectFiles(container, ["primeira.jpg", "segunda.jpg"]);

    expect(await screen.findByRole("dialog", { name: "Termos de uso necessários para enviar fotos" })).toBeTruthy();
    expect(registrationCount).toBe(1);
    expect(transfer).not.toHaveBeenCalled();
  });

  it("para também quando o 409 de onboarding aparece na transferência da primeira foto", async () => {
    let statusTermsAccepted = true;
    let registrationCount = 0;
    const fetchMock = makeFetchMock(async (path, init) => {
      if (path === "/api/admin/onboarding") return response({ profile_complete: true, terms_available: true, terms_accepted: statusTermsAccepted });
      if (path === "/api/admin/onboarding/terms") return response(terms);
      if (path.endsWith("/photos") && init?.method === "POST") {
        registrationCount += 1;
        return response({ id: "photo-1" }, 201);
      }
      return baseFetch(path, init);
    });
    vi.spyOn(sourceUpload, "confirmDuplicateJpegs").mockImplementation(async (items) => ({
      items, duplicateCount: 0, duplicateIndexes: [], skippedCount: 0, confirmed: false,
    }));
    const transfer = vi.spyOn(sourceUpload, "uploadJpeg").mockImplementation(async () => {
      statusTermsAccepted = false;
      throw new sourceUpload.UploadJpegError("Gate de onboarding", 409, true);
    });
    vi.spyOn(sourceUpload, "jpegStorageKey").mockImplementation(async (_sourceId, _folderId, file) => file.name);
    const { container } = setupPage(fetchMock);
    await selectFiles(container, ["primeira.jpg", "segunda.jpg"]);

    expect(await screen.findByRole("dialog", { name: "Termos de uso necessários para enviar fotos" })).toBeTruthy();
    expect(registrationCount).toBe(1);
    expect(transfer).toHaveBeenCalledOnce();
  });
});
