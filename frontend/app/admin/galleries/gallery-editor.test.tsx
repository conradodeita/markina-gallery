import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/link", () => ({ default: ({ children, href, ...props }: { children: React.ReactNode; href: string }) => <a href={href} {...props}>{children}</a> }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), useParams: () => ({ sourceId: "source-1" }) }));

import * as sourceUpload from "../../upload-jpeg";

import NewGalleryPage from "./new/page";
import GalleryEditor, { photoBulkDeleteBatches } from "./sources/[sourceId]/edit/gallery-editor";
import SourceGalleryDetailPage from "./sources/[sourceId]/page";
import { ClientGalleryCard, type ClientGalleryRow } from "./client-gallery-card";

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  push.mockReset();
});

const editor = {
  gallery: { id: "source-1", name: "Festa escolar", event_name: "Festa 2026", description: "", active: true, access_mode: "invite_only", unlisted_link: null, public_link: { status: "active", capability_id: "capability-1", expires_at: null, secret_available: false }, cover_photo_id: null, cover_preview_url: null, folder_display_mode: "individual", cover_title_font: "system-sans", cover_title_color: "#FFFFFF", cover_title_size: 32, cover_title_position: "bottom-left" },
  steps: [
    { id: "ajustes", label: "Ajustes", status: "complete", available: true },
    { id: "vendas", label: "Vendas", status: "unavailable", available: false },
    { id: "detalhes", label: "Detalhes", status: "pending", available: true },
    { id: "imagens", label: "Imagens", status: "pending", available: true },
    { id: "clientes", label: "Clientes", status: "pending", available: true },
  ],
  counts: { folders: 0, registrations: 0, derived_galleries: 0 },
  capabilities: { sales_configuration: false, visual_customization: true, folder_management: true, client_links: true },
  actions: { can_create_folder: true, can_upload: true },
};

it("preserva modo protegido legado ao salvar outro campo", async () => {
  const fetcher = vi.fn((path: string, init?: RequestInit) => init?.method === "PATCH"
    ? response({}) : response(path.endsWith("/editor")
      ? { ...editor, gallery: { ...editor.gallery, access_mode: "collective_protected" } } : {}));
  vi.stubGlobal("fetch", fetcher);
  render(<GalleryEditor sourceId="source-1" step="ajustes" />);
  expect(await screen.findByText(/Modo protegido legado:/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
  await waitFor(() => expect(fetcher.mock.calls.some(([_path, init]) => init?.method === "PATCH")).toBe(true));
  const payload = JSON.parse(fetcher.mock.calls.find(([_path, init]) => init?.method === "PATCH")![1]!.body as string);
  expect(payload).not.toHaveProperty("access_mode");
});

it("identifica clientes atribuídas no título da própria pasta restrita", async () => {
  const fetcher = vi.fn((path: string) => {
    if (path.endsWith("/editor")) return response(editor);
    if (path.includes("/folders?")) return response({ total: 3, folders: [
      { id: "public-folder-1", name: "Pasta pública", audience_scope: "all", status: "released", photo_count: 1 },
      { id: "private-folder-1", name: "Retratos", audience_scope: "selected", client_names: ["Ana Cliente", "Bia Cliente"], status: "released", photo_count: 6 },
      { id: "unassigned-folder", name: "Sem responsável", audience_scope: "selected", client_names: [], status: "preparing", photo_count: 0 },
    ] });
    return response({});
  });
  vi.stubGlobal("fetch", fetcher);
  render(<GalleryEditor sourceId="source-1" step="imagens" />);
  expect(await screen.findByRole("heading", { name: "Imagens e pastas" })).toBeTruthy();
  expect(await screen.findByRole("button", { name: "Abrir pasta Retratos — Ana Cliente, Bia Cliente" })).toBeTruthy();
  expect(screen.getByText("Retratos — Ana Cliente, Bia Cliente")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Abrir pasta Sem responsável" })).toBeTruthy();
  expect(screen.getByText("Sem responsável", { selector: "strong" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Abrir pasta Pasta pública" })).toBeTruthy();
  expect(screen.queryByRole("region", { name: "Pastas de galerias privadas" })).toBeNull();
  expect(fetcher.mock.calls.some(([path]) => String(path).endsWith("/private-folders"))).toBe(false);
});

it("renomeia pastas comuns e restritas já liberadas no editor e permite cancelar", async () => {
  let folders = [
    { id: "public-folder", name: "Pasta pública", audience_scope: "all", status: "released", photo_count: 1 },
    { id: "private-folder", name: "Pasta privada", audience_scope: "selected", client_names: ["Ana"], status: "released", photo_count: 1 },
  ];
  const fetcher = vi.fn((path: string, init?: RequestInit) => {
    if (path.endsWith("/editor")) return response(editor);
    if (path.includes("/folders?")) return response({ total: folders.length, folders });
    if (init?.method === "PATCH" && path.startsWith("/api/admin/photo-folders/")) {
      const id = path.split("/").at(-1)!;
      const name = JSON.parse(String(init.body)).name as string;
      folders = folders.map((folder) => folder.id === id ? { ...folder, name } : folder);
      return response({ id, name });
    }
    return response({});
  });
  vi.stubGlobal("fetch", fetcher);
  vi.spyOn(window, "prompt")
    .mockReturnValueOnce(null)
    .mockReturnValueOnce("  Pública corrigida  ")
    .mockReturnValueOnce("  Privada corrigida  ");
  render(<GalleryEditor sourceId="source-1" step="imagens" />);

  const publicCard = (await screen.findByRole("button", { name: "Abrir pasta Pasta pública" })).closest("article")!;
  const privateCard = screen.getByRole("button", { name: "Abrir pasta Pasta privada — Ana" }).closest("article")!;
  fireEvent.click(within(publicCard).getByRole("button", { name: "Renomear" }));
  expect(fetcher.mock.calls.some(([, init]) => init?.method === "PATCH")).toBe(false);
  fireEvent.click(within(publicCard).getByRole("button", { name: "Renomear" }));
  await screen.findByRole("button", { name: "Abrir pasta Pública corrigida" });
  fireEvent.click(within(privateCard).getByRole("button", { name: "Renomear" }));
  await screen.findByRole("button", { name: "Abrir pasta Privada corrigida — Ana" });

  const patches = fetcher.mock.calls.filter(([, init]) => init?.method === "PATCH");
  expect(patches.map(([path]) => path)).toEqual([
    "/api/admin/photo-folders/public-folder",
    "/api/admin/photo-folders/private-folder",
  ]);
  expect(patches.map(([, init]) => JSON.parse(String(init?.body)).name)).toEqual([
    "Pública corrigida", "Privada corrigida",
  ]);
});

function response(value: object, status = 200) {
  return Promise.resolve(new Response(status === 204 ? null : JSON.stringify(value), { status, headers: { "content-type": "application/json" } }));
}

it("renova somente a pasta pública elegível e atualiza o prazo exibido", async () => {
  let folders = [
    { id: "public-expired", name: "Pública vencida", audience_scope: "all", status: "released",
      released_at: "2026-01-01T00:00:00Z", access_expires_at: "2026-01-08T00:00:00Z",
      access_duration_days: 7, photo_count: 1, can_renew_deadline: true },
    { id: "private-expired", name: "Privada vencida", audience_scope: "selected", status: "released",
      released_at: "2026-01-01T00:00:00Z", access_expires_at: "2026-01-08T00:00:00Z",
      access_duration_days: 7, photo_count: 1, can_renew_deadline: true },
  ];
  const fetcher = vi.fn((path: string, init?: RequestInit) => {
    if (path.endsWith("/editor")) return response(editor);
    if (path.includes("/folders?")) return response({ folders });
    if (path.endsWith("/public-expired/renew-deadline") && init?.method === "PATCH") {
      folders = folders.map((folder) => folder.id === "public-expired" ? {
        ...folder, can_renew_deadline: false,
        access_expires_at: new Date(Date.now() + 7 * 86400000).toISOString(),
      } : folder);
      return response({ can_renew_deadline: false });
    }
    return response({});
  });
  vi.stubGlobal("fetch", fetcher);
  render(<GalleryEditor sourceId="source-1" step="imagens" />);
  const card = (await screen.findByRole("button", { name: "Abrir pasta Pública vencida" })).closest("article")!;
  const privateCard = screen.getByRole("button", { name: "Abrir pasta Privada vencida" }).closest("article")!;
  expect(within(privateCard).queryByText("Renovar prazo")).toBeNull();
  fireEvent.click(within(card).getByText("Renovar prazo"));
  expect(within(card).getByText("O novo prazo começa agora e vale para todos os clientes autorizados desta pasta.")).toBeTruthy();
  fireEvent.change(within(card).getByLabelText("Dias de acesso da pasta"), { target: { value: "7" } });
  fireEvent.click(within(card).getByRole("button", { name: "Salvar novo prazo" }));
  expect(await screen.findByText("Prazo renovado para todos os clientes autorizados da pasta. A contagem começa agora.")).toBeTruthy();
  expect(fetcher).toHaveBeenCalledWith("/api/admin/photo-folders/public-expired/renew-deadline",
    expect.objectContaining({ method: "PATCH", body: JSON.stringify({ access_duration_days: 7 }) }));
  await waitFor(() => expect(within(card).queryByText("Renovar prazo")).toBeNull());
});

it("preserva os dias digitados quando a renovação é recusada pelo servidor", async () => {
  const fetcher = vi.fn((path: string, init?: RequestInit) => {
    if (path.endsWith("/editor")) return response(editor);
    if (path.includes("/folders?")) return response({ folders: [{
      id: "expired-folder", name: "Pública expirada", audience_scope: "all", status: "released",
      released_at: "2026-01-01T00:00:00Z", access_expires_at: "2026-01-08T00:00:00Z",
      access_duration_days: 7, photo_count: 1, can_renew_deadline: true,
    }] });
    if (init?.method === "PATCH") return response({ detail: "A pasta não pode mais ser renovada." }, 409);
    return response({});
  });
  vi.stubGlobal("fetch", fetcher);
  render(<GalleryEditor sourceId="source-1" step="imagens" />);
  const card = (await screen.findByRole("button", { name: "Abrir pasta Pública expirada" })).closest("article")!;
  fireEvent.click(within(card).getByText("Renovar prazo"));
  fireEvent.change(within(card).getByLabelText("Dias de acesso da pasta"), { target: { value: "14" } });
  fireEvent.click(within(card).getByRole("button", { name: "Salvar novo prazo" }));
  expect(await screen.findByText("A pasta não pode mais ser renovada.")).toBeTruthy();
  expect(within(card).getByLabelText("Dias de acesso da pasta")).toHaveProperty("value", "14");
  expect((within(card).getByRole("button", { name: "Salvar novo prazo" }) as HTMLButtonElement).disabled).toBe(false);
});

it("exige preço positivo com cobrança e permite salvar seleção externa", async () => {
  const sales = { available: true, capabilities: [], payment_required: true, pricing_mode: "fixed",
    fixed_unit_price_cents: 0, progressive_pricing_preset_id: null, pricing_snapshot: null,
    pricing_review_required: false, tiers: [], pix: { status: "unconfigured", checkout_available: false },
    sales_message: "", favorites_enabled: false, comments_enabled: false };
  const fetcher = vi.fn((path: string, init?: RequestInit) => response(path.endsWith("/editor") ? editor
    : init?.method === "PUT" ? { ...sales, ...JSON.parse(String(init.body)) } : sales));
  vi.stubGlobal("fetch", fetcher);
  render(<GalleryEditor sourceId="source-1" step="vendas" />);
  const checkbox = await screen.findByRole("checkbox", { name: "Pagamento obrigatório?" });
  expect((checkbox as HTMLInputElement).checked).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
  expect(fetcher.mock.calls.some(([_path, init]) => init?.method === "PUT")).toBe(false);
  fireEvent.click(checkbox);
  expect(screen.getByLabelText("Valor unitário da foto")).toHaveProperty("required", false);
  fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
  await waitFor(() => expect(fetcher.mock.calls.some(([_path, init]) => init?.method === "PUT")).toBe(true));
  const saved = JSON.parse(String(fetcher.mock.calls.find(([_path, init]) => init?.method === "PUT")![1]!.body));
  expect(saved.payment_required).toBe(false);
  expect(saved.pricing_mode).toBeNull();
});

it("mantém o Acervo da cliente independente e inicialmente fechado em dois cards", async () => {
  const people: ClientGalleryRow[] = ["Ana", "Bia"].map((name, index) => ({
    client_id: `client-${index + 1}`, name, phone: "+5511999999999",
    registration_status: "active", derived_gallery_id: null,
    available_count: 0, selected_count: index === 0 ? 1 : 0, purchased_count: 0,
    gallery_status: "active", commercial_status: "no_order",
  }));
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    if (path.endsWith("/media-archive/recovery-pricing")) return response({ recovery_fee_credits: 10, configured: true, owner_exempt: false });
    if (!path.split("?")[0].endsWith("/folders") || init?.method) throw new Error("Chamada inesperada");
    return response({ folders: [] });
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<>{people.map((person) => <ClientGalleryCard
    key={person.client_id} person={person} parentGalleryId="source-1" linkedClients={people}
  />)}</>);
  const cards = people.map((person) => screen.getByRole("article", { name: `Cliente ${person.name}` }));
  const toggles = cards.map((card) => within(card).getByRole("button", { name: "Acervo da cliente" }));
  expect(toggles.map((toggle) => toggle.getAttribute("aria-expanded"))).toEqual(["false", "false"]);
  expect(fetchMock).not.toHaveBeenCalled();
  fireEvent.click(toggles[0]);
  await waitFor(() => expect(toggles[0].getAttribute("aria-expanded")).toBe("true"));
  expect(within(cards[0]).getByRole("link", { name: "Baixar seleção atual (CSV)" }).getAttribute("href")).toBe(
    "/api/admin/parent-galleries/source-1/clients/client-1/selection/export.csv",
  );
  expect(toggles[1].getAttribute("aria-expanded")).toBe("false");
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/admin/parent-galleries/source-1/clients/client-1/folders",
    expect.objectContaining({ credentials: "same-origin" }),
  );
  expect(fetchMock.mock.calls.every(([, init]) => !init || init.method === undefined)).toBe(true);
  fireEvent.click(toggles[0]);
  expect(toggles[0].getAttribute("aria-expanded")).toBe("false");
});

it("bloqueia apenas a cliente do card aberto", async () => {
  const people: ClientGalleryRow[] = ["Ana", "Bia"].map((name, index) => ({
    client_id: `client-${index + 1}`, name, phone: "+5511999999999",
    registration_status: "active", derived_gallery_id: null,
    available_count: 0, selected_count: 0, purchased_count: 0,
    gallery_status: "active", access_status: "active",
  }));
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    if (path.endsWith("/media-archive/recovery-pricing")) return response({ recovery_fee_credits: 10, configured: true, owner_exempt: false });
    if (path.split("?")[0].endsWith("/folders")) return response({ folders: [] });
    if (path.endsWith("/access") && init?.method === "PATCH") return response({ status: "blocked" });
    throw new Error("Chamada inesperada");
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<>{people.map((person) => <ClientGalleryCard key={person.client_id}
    person={person} parentGalleryId="source-1" linkedClients={people} />)}</>);
  const ana = screen.getByRole("article", { name: "Cliente Ana" });
  const bia = screen.getByRole("article", { name: "Cliente Bia" });
  fireEvent.click(within(ana).getByRole("button", { name: "Acervo da cliente" }));
  fireEvent.click(await within(ana).findByRole("button", { name: "Bloquear acesso" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
    "/api/admin/parent-galleries/source-1/clients/client-1/access",
    expect.objectContaining({ method: "PATCH", body: JSON.stringify({ status: "blocked" }) }),
  ));
  expect(within(ana).getByText("Acesso individual bloqueado.")).toBeTruthy();
  expect(within(bia).getByRole("button", { name: "Acervo da cliente" }).getAttribute("aria-expanded")).toBe("false");
});

it("oferece exclusão protegida de foto e pasta no Acervo da cliente", async () => {
  const person: ClientGalleryRow = {
    client_id: "client-1", name: "Ana", phone: "+5511999999999",
    registration_status: "active", derived_gallery_id: null,
    available_count: 1, selected_count: 0, purchased_count: 0,
    gallery_status: "active",
  };
  let deletedPhoto = false;
  let deletedFolder = false;
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    if (path.endsWith("/media-archive/recovery-pricing")) return response({ recovery_fee_credits: 10, configured: true, owner_exempt: false });
    if (path.endsWith("/clients/client-1/folders")) return response({ folders: deletedFolder ? [] : [{ id: "folder-1", name: "Retratos", status: "released", photo_count: deletedPhoto ? 0 : 1, assigned_client_ids: ["client-1"] }] });
    if (path.endsWith("/photo-folders/folder-1/photos/photo-1") && init?.method === "DELETE") { deletedPhoto = true; return response({}, 204); }
    if (path.endsWith("/photo-folders/folder-1") && init?.method === "DELETE") { deletedFolder = true; return response({}, 204); }
    if (path.endsWith("/photo-folders/folder-1/photos")) return response({ photos: deletedPhoto ? [] : [{ id: "photo-1", name: "Retrato", preview_url: "/preview", publication_state: "available", can_delete: true }] });
    throw new Error("Chamada inesperada");
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<ClientGalleryCard person={person} parentGalleryId="source-1" linkedClients={[person]} />);
  const card = screen.getByRole("article", { name: "Cliente Ana" });
  fireEvent.click(within(card).getByRole("button", { name: "Acervo da cliente" }));
  fireEvent.click(await within(card).findByRole("button", { name: /Retratos/ }));
  fireEvent.click(await within(card).findByRole("button", { name: "Excluir foto" }));
  await waitFor(() => expect(deletedPhoto).toBe(true));
  fireEvent.click(within(card).getByRole("button", { name: "Excluir pasta" }));
  await waitFor(() => expect(deletedFolder).toBe(true));
  expect(within(card).queryByRole("button", { name: /Retratos/ })).toBeNull();
});

describe("editor administrativo de galeria", () => {
  it("decide no card do editor e revalida a mesma compra após refoco", async () => {
    let confirmed = false;
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.endsWith("/decision") && init?.method === "POST") { confirmed = true; return response({ status: "confirmed" }); }
      if (path.endsWith("/clients/client-1/folders")) return response({ folders: [] });
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: [{ client_id: "client-1", name: "Ana Cliente", phone: "+5511999999999", registration_status: "active", derived_gallery_id: "derived-1", available_count: 1, selected_count: confirmed ? 0 : 1, purchased_count: confirmed ? 1 : 0, gallery_status: "active", commercial_status: confirmed ? "paid" : "pending_review", financial_orders: [{ id: "communication-1", order_id: "order-1", gallery_name: "Festa escolar", quantity: 1, total_cents: 700, created_at: "2026-09-19T12:00:00Z", status: confirmed ? "confirmed" : "pending_review", can_decide: !confirmed, can_correct: confirmed }] }] });
      return response({ clients: [], members: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);
    fireEvent.click(await screen.findByRole("button", { name: "Acervo da cliente" }));
    fireEvent.click(await screen.findByRole("button", { name: "Confirmar pagamento" }));
    expect(await screen.findByRole("button", { name: "Corrigir confirmação" })).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/payment-communications/communication-1/decision", expect.objectContaining({ body: JSON.stringify({ decision: "confirmed" }) }));
    confirmed = false;
    fireEvent.focus(window);
    expect(await screen.findByRole("button", { name: "Confirmar pagamento" })).toBeTruthy();
  });
  it("mantém a sequência de cinco etapas e cria pasta somente na galeria atual", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (init?.method === "POST") return response({ id: "folder-1", status: "preparing", position: 0 }, 201);
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [] });
      return response({ clients: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="imagens" />);
    expect(await screen.findByRole("heading", { name: "Imagens e pastas" })).toBeTruthy();
    expect(screen.queryByTestId("gallery-preview-adjustment")).toBeNull();
    expect(screen.getAllByRole("link", { name: /Ajustes|Vendas|Detalhes|Imagens|Clientes/ })).toHaveLength(5);
    expect(screen.getByRole("link", { name: /Imagens/ }).getAttribute("aria-current")).toBe("step");
    fireEvent.change(screen.getByLabelText("Nome da nova pasta"), { target: { value: "Apresentação" } });
    fireEvent.change(screen.getByLabelText("Dias de acesso da pasta"), { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: "Criar pasta" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/parent-galleries/source-1/folders",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ name: "Apresentação", access_duration_days: 30 }) }),
    ));
    expect(fetchMock).not.toHaveBeenCalledWith("/api/admin/photo-folders", expect.anything());
  });

  it("oferece retorno e avanço sem exigir publicação manual", async () => {
    const fetchMock = vi.fn((path: string) => path.endsWith("/editor") ? response(editor) : response({ folders: [], clients: [] }));
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="imagens" />);
    await screen.findByRole("heading", { name: "Imagens e pastas" });
    expect(screen.getByRole("link", { name: "← Voltar" }).getAttribute("href")).toBe("/admin/galleries/sources/source-1/edit/detalhes");
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/admin/galleries/sources/source-1/edit/clientes"));
    expect(fetchMock.mock.calls.some(([path]) => String(path).endsWith("/publish-ready"))).toBe(false);
  });

  it("salva o modo de acesso explicitamente sem inferência do frontend", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (init?.method === "PATCH") return response({});
      return path.endsWith("/editor") ? response(editor) : response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="ajustes" />);
    const accessMode = await screen.findByRole("combobox", { name: /Modo de acesso/ });
    fireEvent.change(accessMode, { target: { value: "standard" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/parent-galleries/source-1/settings",
      expect.objectContaining({ method: "PATCH", body: expect.stringContaining('"access_mode":"standard"') }),
    ));
    expect(screen.queryByRole("option", { name: /Coletivo protegido/ })).toBeNull();
    const accessHints = screen.getByRole("region", { name: "Como funcionam os modos de acesso" });
    expect(within(accessHints).getByText("Padrão")).toBeTruthy();
    expect(within(accessHints).getByText("Somente convite individual")).toBeTruthy();
    expect(within(accessHints).getByText(/pastas comuns e somente as exclusivas/)).toBeTruthy();
    expect(push).toHaveBeenCalledWith("/admin/galleries/sources/source-1/edit/vendas");
  });

  it("protege troca direta e retorno quando há alterações não salvas", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string) => path.endsWith("/editor") ? response(editor) : response({})));
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<GalleryEditor sourceId="source-1" step="ajustes" />);

    fireEvent.change(await screen.findByLabelText("Título da galeria"), { target: { value: "Título alterado" } });
    expect(fireEvent.click(screen.getByRole("link", { name: /Detalhes/ }))).toBe(false);
    expect(confirm).toHaveBeenCalledWith("Descartar as alterações ainda não salvas desta etapa?");
    confirm.mockReturnValue(true);
    expect(fireEvent.click(screen.getByRole("link", { name: "← Galerias" }))).toBe(true);
  });

  it("ignora clique repetido enquanto Salvar e avançar está pendente", async () => {
    let finishSave!: (value: Response) => void;
    const pendingSave = new Promise<Response>((resolve) => { finishSave = resolve; });
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (init?.method === "PATCH") return pendingSave;
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="ajustes" />);

    const save = await screen.findByRole("button", { name: "Salvar e avançar →" });
    fireEvent.click(save);
    const pendingButton = screen.getByRole("button", { name: "Salvando…" });
    fireEvent.click(pendingButton);
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "PATCH")).toHaveLength(1);
    finishSave(new Response(JSON.stringify({ id: "source-1" }), { status: 200 }));
    await waitFor(() => expect(push).toHaveBeenCalledTimes(1));
  });

  it("informa indisponibilidade quando o contrato do editor falha", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Sessão expirada" }), { status: 401, headers: { "content-type": "application/json" } })));
    render(<GalleryEditor sourceId="source-1" step="ajustes" />);
    expect((await screen.findByRole("alert")).textContent).toContain("Galeria indisponível");
  });

  it("mantém cliente vinculada no cadastro existente sem oferecer vínculo duplicado", async () => {
    const linkedClient = { client_id: "client-1", name: "Ana Cliente", phone: "+5511999999999", registration_status: "active", derived_gallery_id: "derived-1", available_count: 1, selected_count: 0, purchased_count: 3, gallery_status: "no_selection", commercial_status: "paid" };
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.endsWith("/clients/client-1/folders")) return response({ folders: [] });
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: [linkedClient] });
      return response({ clients: [{ id: "client-1", name: "Ana Cliente", phone: "+5511999999999" }] });
    }));
    render(<GalleryEditor sourceId="source-1" step="clientes" />);
    expect((await screen.findAllByText("Ana Cliente")).length).toBeGreaterThan(1);
    expect(screen.queryByRole("button", { name: /Vincular/ })).toBeNull();
    expect(screen.getByText("Já vinculada")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Editar cadastro de Ana Cliente" })).toBeTruthy();
    const card = screen.getByRole("article", { name: "Cliente Ana Cliente" });
    expect(within(card).getByText("Sem seleção")).toBeTruthy();
    expect(within(card).getByRole("button", { name: "Acervo da cliente" }).getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(within(card).getByRole("button", { name: "Acervo da cliente" }));
    expect(within(card).getByText("Fotos disponíveis")).toBeTruthy();
    expect(within(card).getByText("Fotos selecionadas")).toBeTruthy();
    expect(within(card).getByText("Fotos compradas")).toBeTruthy();
    expect(within(card).getByRole("link", { name: "Baixar fotos compradas" }).getAttribute("href")).toBe(
      "/api/admin/parent-galleries/source-1/clients/client-1/selection/export.html",
    );
    expect(within(card).getByText("Pago")).toBeTruthy();
    expect(within(card).getByText("Sem seleção")).toBeTruthy();
    expect(within(card).queryByRole("link", { name: "Ana Cliente" })).toBeNull();
  });

  it("renderiza os cards na ordem recente recebida pela projeção", async () => {
    const linkedClients = [
      { client_id: "recent", name: "Acesso recente", phone: "+5511999999901", registration_status: "active", derived_gallery_id: "derived-recent", available_count: 1, selected_count: 0, purchased_count: 0, gallery_status: "no_selection", last_access_at: "2026-10-02T00:00:00Z" },
      { client_id: "older", name: "Acesso anterior", phone: "+5511999999902", registration_status: "active", derived_gallery_id: "derived-older", available_count: 1, selected_count: 0, purchased_count: 0, gallery_status: "no_selection", last_access_at: "2026-10-01T00:00:00Z" },
    ];
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: linkedClients });
      if (path.endsWith("/clients/recent/folders") || path.endsWith("/clients/older/folders")) return response({ folders: [] });
      return response({ clients: [] });
    }));
    render(<GalleryEditor sourceId="source-1" step="clientes" />);
    const recentCard = await screen.findByRole("article", { name: "Cliente Acesso recente" });
    const previousCard = screen.getByRole("article", { name: "Cliente Acesso anterior" });
    expect(recentCard.parentElement?.className).toContain("gallery-linked-clients");
    expect(recentCard.compareDocumentPosition(previousCard) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(recentCard).getByRole("button", { name: "Acervo da cliente" }).getAttribute("aria-expanded")).toBe("false");
  });

  it("edita o nome da mesma cliente e recarrega a lista", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: [] });
      if (path === "/api/admin/clients/client-2" && init?.method === "PATCH") {
        return response({ id: "client-2", name: "Beatriz Corrigida", phone: "+5511888888888" });
      }
      if (path.startsWith("/api/admin/clients")) return response({ clients: [{ id: "client-2", name: "Beatriz Cliente", phone: "+5511888888888" }] });
      return response({ photos: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);

    fireEvent.click(await screen.findByRole("button", { name: "Editar cadastro de Beatriz Cliente" }));
    const dialog = screen.getByRole("dialog", { name: "Editar Beatriz Cliente" });
    fireEvent.change(within(dialog).getByLabelText("Nome completo"), { target: { value: "Beatriz Corrigida" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Salvar cadastro" }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/clients/client-2",
      expect.objectContaining({ method: "PATCH", body: JSON.stringify({ full_name: "Beatriz Corrigida" }) }),
    ));
    expect(await screen.findByText("Cadastro da cliente atualizado sem alterar seus vínculos ou histórico.")).toBeTruthy();
  });

  it("comprova por OTP o novo WhatsApp antes de trocar o telefone", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: [] });
      if (path === "/api/admin/clients/client-2/phone/challenge" && init?.method === "POST") return response({ challenge_id: "challenge-phone", message: "Código enviado." }, 202);
      if (path === "/api/admin/clients/client-2/phone" && init?.method === "POST") return response({ id: "client-2" });
      if (path.startsWith("/api/admin/clients")) return response({ clients: [{ id: "client-2", name: "Beatriz Cliente", phone: "+5511888888888" }] });
      return response({ photos: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);

    fireEvent.click(await screen.findByRole("button", { name: "Editar cadastro de Beatriz Cliente" }));
    const dialog = screen.getByRole("dialog", { name: "Editar Beatriz Cliente" });
    fireEvent.change(within(dialog).getByLabelText("Número do WhatsApp"), { target: { value: "+55 11 97777-6666" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Enviar código" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/clients/client-2/phone/challenge",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ phone_e164: "+55 11 97777-6666" }) }),
    ));
    fireEvent.change(await within(dialog).findByLabelText("Código enviado ao novo WhatsApp"), { target: { value: "123456" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Salvar cadastro" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/clients/client-2/phone",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ phone_e164: "+55 11 97777-6666", challenge_id: "challenge-phone", code: "123456" }) }),
    ));
  });

  it("bloqueia exclusão de cliente com histórico e orienta a edição", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: [] });
      if (path.endsWith("/clients/client-2/deletion-inventory")) return response({ client_id: "client-2", operational_removable: { client: 1, phone_records: 1 }, commercial_protected: { orders: 1 }, can_delete: false });
      if (path.startsWith("/api/admin/clients")) return response({ clients: [{ id: "client-2", name: "Beatriz Cliente", phone: "+5511888888888" }] });
      return response({ photos: [] });
    }));
    render(<GalleryEditor sourceId="source-1" step="clientes" />);

    fireEvent.click(await screen.findByRole("button", { name: "Editar cadastro de Beatriz Cliente" }));
    fireEvent.click(screen.getByRole("button", { name: "Verificar exclusão" }));
    expect(await screen.findByText("Exclusão bloqueada pelo histórico comercial")).toBeTruthy();
    expect(screen.getByText("1 pedido(s)")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Excluir cadastro definitivamente" })).toBeNull();
  });

  it("exclui pela etapa 05 uma cliente com vínculos apenas operacionais", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: [] });
      if (path.endsWith("/clients/client-2/deletion-inventory")) return response({ client_id: "client-2", operational_removable: { client: 1, public_gallery_registrations: 1, private_galleries_exclusive: 1 }, commercial_protected: { orders: 0 }, can_delete: true });
      if (path === "/api/admin/clients/client-2" && init?.method === "DELETE") return response({ receipt_id: "receipt-2", client_id: "client-2", status: "completed", counts: { clients: 1 }, completed_at: "2026-09-07T12:00:00+00:00" });
      if (path.startsWith("/api/admin/clients")) return response({ clients: [{ id: "client-2", name: "Beatriz Cliente", phone: "+5511888888888" }] });
      return response({ photos: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);

    fireEvent.click(await screen.findByRole("button", { name: "Editar cadastro de Beatriz Cliente" }));
    fireEvent.click(screen.getByRole("button", { name: "Verificar exclusão" }));
    expect(await screen.findByText("Consequências desta exclusão")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Excluir cadastro definitivamente" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/clients/client-2",
      expect.objectContaining({ method: "DELETE", headers: expect.objectContaining({ "Idempotency-Key": expect.any(String) }) }),
    ));
    expect(await screen.findByText("Cadastro e estado operacional excluídos.")).toBeTruthy();
  });

  it("apresenta estados por texto, contraste semântico e cartões responsivos", async () => {
    const statuses = [
      ["pending_registration", "Aguardando primeiro acesso", "warning"],
      ["no_selection", "Sem seleção", "warning"],
      ["blocked", "Galeria bloqueada", "dark"],
      ["expired", "Galeria expirada", "warning"],
      ["active", "Galeria ativa", "success"],
    ] as const;
    const linkedClients = statuses.map(([gallery_status], index) => ({
      client_id: `client-${index}`,
      name: `Cliente ${index}`,
      phone: `+551199999990${index}`,
      registration_status: gallery_status === "pending_registration" ? "pending" : "active",
      derived_gallery_id: `derived-${index}`,
      available_count: index + 1,
      selected_count: index,
      purchased_count: Math.max(0, index - 1),
      gallery_status,
    }));
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: linkedClients });
      return response({ clients: [] });
    }));
    render(<GalleryEditor sourceId="source-1" step="clientes" />);
    await screen.findByRole("article", { name: "Cliente Cliente 0" });
    statuses.forEach(([, label, tone], index) => {
      const card = screen.getByRole("article", { name: `Cliente Cliente ${index}` });
      expect(card.className).toContain(`gallery-linked-client--${statuses[index][0]}`);
      expect(within(card).getByText(label).className).toContain(`mk-badge--${tone}`);
    });
  });

  it("desvincula a cliente preservando cadastro e compra informados pelo backend", async () => {
    const linkedClient = { client_id: "client-1", name: "Ana Cliente", phone: "+5511999999999", registration_status: "active", derived_gallery_id: "derived-1", available_count: 2, selected_count: 1, purchased_count: 1, gallery_status: "active" };
    const queued = { operation_id: "unlink-1", status: "queued", status_url: "/admin/gallery-lifecycle-operations/unlink-1", last_error: null, progress: { label: "Na fila", percent: 0, failed_step: null }, actions: { can_cancel: true, can_retry: false, should_poll: true, poll_after_ms: 1 } };
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.includes("/clients/client-1/unlink-inventory")) return response({ operation_type: "unlink_client", target: { parent_gallery_id: "source-1", parent_gallery_name: "Festa escolar", client_id: "client-1", client_name: "Ana Cliente" }, inventory: { remove: { private_galleries: 1, available_references: 2, selections: 1 }, preserve: { clients: 1, orders: 1, order_items: 1 } }, consequences: { gallery_relationship_removed: true, private_gallery_removed: true, client_preserved: true, commercial_history_preserved: true, other_gallery_relationships_preserved: true, restoration_available_after_start: false } });
      if (path === "/api/admin/parent-galleries/source-1/clients/client-1" && init?.method === "DELETE") return response(queued, 202);
      if (path === "/api/admin/gallery-lifecycle-operations/unlink-1") return response({ ...queued, status: "completed", progress: { label: "Concluída", percent: 100, failed_step: null }, actions: { can_cancel: false, can_retry: false, should_poll: false, poll_after_ms: null } });
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: [linkedClient] });
      return response({ clients: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);
    fireEvent.click(await screen.findByRole("button", { name: "Desvincular cliente" }));
    expect(await screen.findByRole("dialog", { name: "Desvincular Ana Cliente?" })).toBeTruthy();
    expect(screen.getByText((_, element) => element?.tagName === "SPAN" && element.textContent?.trim() === "1 pedidos preservados")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Confirmar desvinculação" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/parent-galleries/source-1/clients/client-1",
      expect.objectContaining({ method: "DELETE", headers: { "Idempotency-Key": expect.any(String) } }),
    ));
    const unlinkProgress = await screen.findByRole("region", { name: "Desvinculação de Ana Cliente" });
    await waitFor(() => expect(within(unlinkProgress).getByText(/Cadastro e histórico foram preservados/)).toBeTruthy());
  });

  it("expõe bloqueio financeiro e falha do backend sem remover o cartão", async () => {
    const linkedClient = { client_id: "client-1", name: "Cliente Pendente", phone: "+5511999999999", registration_status: "active", derived_gallery_id: "derived-1", available_count: 1, selected_count: 1, purchased_count: 0, gallery_status: "active" };
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.includes("/clients/client-1/unlink-inventory")) return response({ operation_type: "unlink_client", target: { parent_gallery_id: "source-1", parent_gallery_name: "Festa escolar", client_id: "client-1", client_name: "Cliente Pendente" }, inventory: { remove: { private_galleries: 1, available_references: 1, selections: 1 }, preserve: { clients: 1, orders: 1, orders_by_status: { pending: 1, confirmed: 0, cancelled: 0 } } }, consequences: { gallery_relationship_removed: true, private_gallery_removed: true, client_preserved: true, commercial_history_preserved: true, other_gallery_relationships_preserved: true, restoration_available_after_start: false } });
      if (path === "/api/admin/parent-galleries/source-1/clients/client-1" && init?.method === "DELETE") return response({ detail: "Pagamento comunicado aguarda revisão administrativa." }, 409);
      if (path.includes("/parent-galleries/source-1/clients")) return response({ clients: [linkedClient] });
      return response({ clients: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);
    fireEvent.click(await screen.findByRole("button", { name: "Desvincular cliente" }));
    expect(await screen.findByText(/pagamento informado e ainda em análise impede a desvinculação/i)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Confirmar desvinculação" }));
    const dialog = await screen.findByRole("dialog", { name: "Desvincular Cliente Pendente?" });
    expect(await within(dialog).findByRole("alert")).toHaveProperty("textContent", "Pagamento comunicado aguarda revisão administrativa.");
    expect(screen.getByRole("article", { name: "Cliente Cliente Pendente" })).toBeTruthy();
  });

  it("abre e recolhe o Acervo da cliente sem escrita e cria pasta restrita no card", async () => {
    const linkedClient = { client_id: "client-1", name: "Ana Cliente", phone: "+5511999999999", registration_status: "active", derived_gallery_id: null, available_count: 0, selected_count: 0, purchased_count: 0, gallery_status: "no_selection" };
    let folderCreated = false;
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.endsWith("/clients/client-1/folders") && init?.method === "POST") { folderCreated = true; return response({ id: "folder-1" }, 201); }
      if (path.endsWith("/clients/client-1/folders")) return response({ folders: folderCreated ? [{ id: "folder-1", name: "Retratos", status: "preparing", photo_count: 0, assigned_client_ids: ["client-1"] }] : [] });
      if (path.endsWith("/parent-galleries/source-1/clients")) return response({ clients: [linkedClient] });
      if (path === "/api/admin/clients") return response({ clients: [] });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);
    const card = await screen.findByRole("article", { name: "Cliente Ana Cliente" });
    const toggle = within(card).getByRole("button", { name: "Acervo da cliente" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(within(card).queryByLabelText("Nova pasta restrita")).toBeNull();
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(await within(card).findByLabelText("Nova pasta restrita")).toBeTruthy();
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(0);
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(toggle);
    fireEvent.change(within(card).getByLabelText("Nova pasta restrita"), { target: { value: "Retratos" } });
    fireEvent.change(within(card).getByLabelText("Dias de acesso da pasta"), { target: { value: "21" } });
    fireEvent.click(within(card).getByRole("button", { name: "Criar pasta" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/parent-galleries/source-1/clients/client-1/folders",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ name: "Retratos", access_duration_days: 21 }) }),
    ));
    expect(await within(card).findByRole("button", { name: /Retratos/ })).toBeTruthy();
    expect(fetchMock.mock.calls.some(([path]) => String(path).includes("/derived-galleries"))).toBe(false);
  });

  it("mantém a pasta exclusiva e disponibiliza fotos prontas", async () => {
    const linkedClients = ["Ana", "Beatriz"].map((name, index) => ({ client_id: `client-${index + 1}`, name, phone: `+551199999999${index}`, registration_status: "active", derived_gallery_id: null, available_count: 0, selected_count: 0, purchased_count: 0, gallery_status: "no_selection" }));
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.endsWith("/clients/client-1/folders")) return response({ folders: [{ id: "folder-1", name: "Retratos", status: "preparing", photo_count: 1, assigned_client_ids: ["client-1"] }] });
      if (path.endsWith("/clients/client-2/folders")) return response({ folders: [] });
      if (path.endsWith("/photo-folders/folder-1/processing")) return response({
        folder_id: "folder-1", folder_name: "Retratos", preview_mode: "custom", facial_mode: "on",
        preview_strength: 50, preview_exposure_tenths: 0,
        effective_preview: { mode: "custom", enabled: true, strength: 50, exposure_tenths: 0 },
        facial_available: false, facial_allowed: false, total_photos: 0,
        preview_counts: { queued: 0, processing: 0, ready: 0, failed: 0 },
        facial_counts: { queued: 0, processing: 0, completed: 0, failed: 0 }, comparison_photo_id: null,
      });
      if (path.endsWith("/photo-folders/folder-1/photos")) return response({ photos: [] });
      if (path.endsWith("/photo-folders/folder-1/publish") && init?.method === "POST") return response({ published_count: 1, pending_count: 0, failed_count: 0 });
      if (path.endsWith("/parent-galleries/source-1/clients")) return response({ clients: linkedClients });
      if (path === "/api/admin/clients") return response({ clients: [] });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);
    const card = await screen.findByRole("article", { name: "Cliente Ana" });
    fireEvent.click(within(card).getByRole("button", { name: "Acervo da cliente" }));
    fireEvent.click(await within(card).findByRole("button", { name: /Retratos/ }));
    expect(within(card).queryByLabelText("Adicionar cliente")).toBeNull();
    expect(within(card).getByRole("link", { name: "Processamento da pasta" }).getAttribute("href")).toBe("/admin/galleries/sources/source-1/edit/imagens?folder=folder-1");
    expect(fetchMock.mock.calls.some(([path, init]) => String(path).includes("/folders/folder-1/clients/") && init?.method === "POST")).toBe(false);
    fireEvent.click(within(card).getByRole("button", { name: "Disponibilizar fotos prontas" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/photo-folders/folder-1/publish",
      expect.objectContaining({ method: "POST" }),
    ));
    expect(await within(card).findByText(/1 foto\(s\) disponibilizada\(s\)/)).toBeTruthy();
  });

  it("mantém apenas o link da galeria pública, sem criar ou buscar link privado", async () => {
    const linkedClient = { client_id: "client-1", name: "Ana Cliente", phone: "+5511999999999", registration_status: "active", derived_gallery_id: null, available_count: 0, selected_count: 0, purchased_count: 0, gallery_status: "no_selection" };
    const clipboardWrite = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: clipboardWrite } });
    const fetchMock = vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.endsWith("/parent-galleries/source-1/clients")) return response({ clients: [linkedClient] });
      if (path.endsWith("/public-link")) return response({ status: "active", capability_id: "public-1", expires_at: null, secret_available: true, link: "https://example.test/a/public" });
      if (path === "/api/admin/clients") return response({ clients: [] });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);
    const publicInput = await screen.findByLabelText("Link da Galeria pública") as HTMLInputElement;
    expect(publicInput.value).toBe("https://example.test/a/public");
    fireEvent.click(screen.getByRole("button", { name: "Copiar link" }));
    await waitFor(() => expect(clipboardWrite).toHaveBeenCalledWith("https://example.test/a/public"));
    expect(screen.queryByText(/galeria privada/i)).toBeNull();
    expect(screen.queryByRole("region", { name: "Incorporar login no meu site" })).toBeNull();
    expect(fetchMock.mock.calls.some(([path]) => String(path).includes("/derived-galleries"))).toBe(false);
    expect(fetchMock.mock.calls.some(([path]) => String(path).endsWith("/embedded-auth"))).toBe(false);
  });

  it("ativa e desativa a incorporação sem substituir o link direto da galeria", async () => {
    const direct = "https://example.test/a/public";
    const embed = "https://example.test/embed/gallery/code";
    const endpoint = "/api/admin/parent-galleries/source-1/embedded-auth";
    const disabled = { origin: null, embed_url: null, direct_url: null, republish_required: false };
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response({ ...editor, gallery: { ...editor.gallery, access_mode: "standard" } });
      if (path.endsWith("/public-link")) return response({ status: "active", capability_id: "public-1", expires_at: null, secret_available: true, link: direct });
      if (path === endpoint && init?.method === "PUT") {
        const { origin } = JSON.parse(String(init.body));
        return response(origin ? { origin, embed_url: embed, direct_url: direct, republish_required: false } : disabled);
      }
      if (path === endpoint) return response(disabled);
      return response({ clients: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="clientes" />);

    const panel = within(await screen.findByRole("region", { name: "Incorporar login no meu site" }));
    const origin = await panel.findByLabelText("Origem HTTPS autorizada");
    expect(panel.getByText("Desativado")).toBeTruthy();
    fireEvent.change(origin, { target: { value: "https://eventos.example.test" } });
    fireEvent.click(panel.getByRole("button", { name: "Ativar incorporação" }));

    const snippet = await panel.findByLabelText<HTMLTextAreaElement>("Trecho de incorporação");
    const embedDocument = new DOMParser().parseFromString(snippet.value, "text/html");
    const iframe = embedDocument.querySelector("iframe");
    const anchor = embedDocument.querySelector("a");
    expect(iframe?.getAttribute("src")).toBe(embed);
    expect(iframe?.getAttribute("title")).toBe("Entrar na galeria do Pick-your-Pic");
    expect(anchor?.getAttribute("href")).toBe(direct);
    expect(anchor?.closest("iframe")).toBeNull();
    expect(fetchMock).toHaveBeenCalledWith(endpoint, expect.objectContaining({
      method: "PUT", body: JSON.stringify({ origin: "https://eventos.example.test" }),
    }));

    fireEvent.click(panel.getByRole("button", { name: "Desativar incorporação" }));
    await waitFor(() => expect(panel.queryByLabelText("Trecho de incorporação")).toBeNull());
    expect(fetchMock).toHaveBeenCalledWith(endpoint, expect.objectContaining({ method: "PUT", body: '{"origin":null}' }));
    expect(screen.getByLabelText<HTMLInputElement>("Link da Galeria pública").value).toBe(direct);
  });

  it("exibe o aviso de republicação ao reabrir a galeria e copia o trecho atualizado", async () => {
    const direct = "https://example.test/a/new?from=embed&source=site";
    const embed = "https://example.test/embed/gallery/new";
    const clipboardWrite = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: clipboardWrite } });
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response({ ...editor, gallery: { ...editor.gallery, access_mode: "standard" } });
      if (path.endsWith("/public-link")) return response({ status: "active", capability_id: "public-new", expires_at: null, secret_available: true, link: direct });
      if (path.endsWith("/embedded-auth")) return response({
        origin: "https://eventos.example.test", embed_url: embed, direct_url: direct, republish_required: true,
      });
      return response({ clients: [] });
    }));
    render(<GalleryEditor sourceId="source-1" step="clientes" />);

    const panel = within(await screen.findByRole("region", { name: "Incorporar login no meu site" }));
    expect(await panel.findByText("Atualize o trecho no seu site.")).toBeTruthy();
    expect(panel.getByText(/Se o link da galeria for substituído em um incidente/)).toBeTruthy();
    fireEvent.click(panel.getByRole("button", { name: "Copiar novo trecho" }));
    await waitFor(() => expect(clipboardWrite).toHaveBeenCalledOnce());
    const copied = clipboardWrite.mock.calls[0][0];
    expect(copied).toContain("&amp;source=site");
    const embedDocument = new DOMParser().parseFromString(copied, "text/html");
    expect(embedDocument.querySelector("iframe")?.getAttribute("src")).toBe(embed);
    expect(embedDocument.querySelector("a")?.getAttribute("href")).toBe(direct);
    expect(panel.getByText("Atualize o trecho no seu site.")).toBeTruthy();
  });

  it("mostra capacidade comercial indisponível sem inventar configuração", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string) => path.endsWith("/editor") ? response(editor) : response({ available: false, reason: "Configuração comercial será liberada em uma mudança própria.", capabilities: [] })));
    render(<GalleryEditor sourceId="source-1" step="vendas" />);
    expect(await screen.findByText("Configuração comercial indisponível")).toBeTruthy();
    expect(screen.getByText(/liberada em uma mudança própria/i)).toBeTruthy();
    expect(screen.queryByLabelText(/preço/i)).toBeNull();
  });

  it("edita e persiste todos os controles da etapa Vendas na Galeria pública", async () => {
    const sales = {
      available: true,
      capabilities: ["pricing_tiers", "pix", "sales_message", "interactions"],
      pricing_mode: "fixed",
      fixed_unit_price_cents: 700,
      progressive_pricing_preset_id: null,
      pricing_snapshot: { mode: "fixed", unit_price_cents: 700 },
      pricing_review_required: false,
      tiers: [{ minimum_quantity: 1, maximum_quantity: null, unit_price_cents: 700 }],
      pix: { status: "active", version: 1, checkout_available: true, receiver_name: "MARKINA", receiver_city: "SAO PAULO", qr_png_data_url: "data:image/png;base64,cXI=", instructions: null },
      sales_message: "Escolha suas fotos",
      favorites_enabled: true,
      comments_enabled: false,
    };
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.endsWith("/sales") && init?.method === "PUT") return response({ ...sales, ...JSON.parse(String(init.body)) });
      return response(sales);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="vendas" />);

    await screen.findByRole("heading", { name: "Vendas" });
    expect(screen.getByLabelText("Valor unitário da foto")).toHaveProperty("value", expect.stringMatching(/7,00/));
    fireEvent.change(screen.getByLabelText("Valor unitário da foto"), { target: { value: "700000" } });
    expect(screen.getByLabelText("Valor unitário da foto")).toHaveProperty("value", expect.stringMatching(/7\.000,00/));
    expect(screen.queryByLabelText("Payload do QR Code")).toBeNull();
    expect(screen.getByAltText("QR Code PIX da sua conta")).toBeTruthy();
    expect(screen.queryByLabelText("Chave PIX ou copia e cola")).toBeNull();
    fireEvent.change(screen.getByLabelText("Mensagem comercial"), { target: { value: "Mensagem atualizada" } });
    expect(screen.queryByLabelText("Prazo padrão de seleção (dias)")).toBeNull();
    expect(screen.getByText(/prazo de acesso é definido individualmente em cada pasta/i)).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Permitir comentários"));
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/parent-galleries/source-1/sales",
      expect.objectContaining({
        method: "PUT",
      }),
    ));
    const saveCall = fetchMock.mock.calls.find(([path, init]) => path.endsWith("/sales") && init?.method === "PUT");
    expect(JSON.parse(String(saveCall?.[1]?.body))).toMatchObject({
      pricing_mode: "fixed",
      fixed_unit_price_cents: 700000,
      sales_message: "Mensagem atualizada",
      comments_enabled: true,
    });
    expect(JSON.parse(String(saveCall?.[1]?.body))).not.toHaveProperty("selection_duration_days");
    expect(JSON.parse(String(saveCall?.[1]?.body)).pix).toBeUndefined();
  });

  it("bloqueia cobrança sem meio e permite avançar no modo somente seleção", async () => {
    const sales = { available: true, capabilities: [], pricing_mode: "fixed", fixed_unit_price_cents: 700, progressive_pricing_preset_id: null, pricing_snapshot: { mode: "fixed" }, pricing_review_required: false, tiers: [{ minimum_quantity: 1, maximum_quantity: null, unit_price_cents: 700 }], pix: { status: "unconfigured", version: 0, checkout_available: false }, sales_message: "", favorites_enabled: true, comments_enabled: false };
    const fetchMock = vi.fn((path: string) => path.endsWith("/editor") ? response(editor) : response(sales));
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="vendas" />);
    expect(await screen.findByText("PIX não configurado")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Configurar PIX em Configurações" })).toHaveProperty("href", expect.stringContaining("/admin/settings#pix"));
    expect(screen.queryByLabelText("Chave PIX ou copia e cola")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
    expect(await screen.findByText(/Pagamento obrigatório exige ao menos uma forma/)).toBeTruthy();
    expect(push).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ method: "PUT" }));
    fireEvent.click(screen.getByLabelText("Pagamento obrigatório?"));
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/admin/galleries/sources/source-1/edit/detalhes"));
  });

  it("permite salvar cobrança obrigatória com somente cartão utilizável da conta", async () => {
    const sales = { available: true, capabilities: [], payment_required: true,
      payment_methods: { available: true, pix_available: false, card_available: true },
      pricing_mode: "fixed", fixed_unit_price_cents: 700, progressive_pricing_preset_id: null,
      pricing_snapshot: { mode: "fixed" }, pricing_review_required: false, tiers: [],
      pix: { status: "unconfigured", version: 0, checkout_available: false },
      sales_message: "", favorites_enabled: true, comments_enabled: false };
    const fetchMock = vi.fn((path: string) => path.endsWith("/editor") ? response(editor) : response(sales));
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="vendas" />);
    expect(await screen.findByText("Recebimento disponível: Cartão de crédito.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/admin/galleries/sources/source-1/edit/detalhes"));
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/parent-galleries/source-1/sales",
      expect.objectContaining({ method: "PUT" }));
  });

  it("preserva os dados editados e mostra o erro retornado ao falhar Vendas", async () => {
    const sales = { available: true, capabilities: [], pricing_mode: "fixed", fixed_unit_price_cents: 700, progressive_pricing_preset_id: null, pricing_snapshot: { mode: "fixed" }, pricing_review_required: false, tiers: [{ minimum_quantity: 1, maximum_quantity: null, unit_price_cents: 700 }], pix: { copy_paste: null, qr_code_payload: null, qr_png_data_url: null, review_required: false, instructions: null }, payment_methods: { available: true, pix_available: false, card_available: true }, sales_message: "Original", favorites_enabled: true, comments_enabled: false };
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => path.endsWith("/editor") ? response(editor) : init?.method === "PUT" ? response({ detail: "As faixas devem ser contíguas." }, 422) : response(sales)));
    render(<GalleryEditor sourceId="source-1" step="vendas" />);
    const message = await screen.findByLabelText("Mensagem comercial") as HTMLTextAreaElement;
    fireEvent.change(message, { target: { value: "Não perder" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
    expect(await screen.findByText("As faixas devem ser contíguas.")).toBeTruthy();
    expect(message.value).toBe("Não perder");
    expect(push).not.toHaveBeenCalled();
  });

  it("exige escolha e confirmação explícitas para converter preço legado", async () => {
    const sales = { available: true, capabilities: [], payment_methods: { available: true, pix_available: false, card_available: true }, pricing_mode: "legacy_volume", fixed_unit_price_cents: null, progressive_pricing_preset_id: null, pricing_snapshot: { mode: "legacy_volume" }, pricing_review_required: true, tiers: [{ minimum_quantity: 1, maximum_quantity: 10, unit_price_cents: 700 }, { minimum_quantity: 11, maximum_quantity: null, unit_price_cents: 500 }], pix: { copy_paste: null, qr_code_payload: null, qr_png_data_url: null, review_required: false, instructions: null }, sales_message: "", favorites_enabled: true, comments_enabled: false };
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.endsWith("/pricing-presets")) return response({ presets: [] });
      if (init?.method === "PUT") return response({ ...sales, ...JSON.parse(String(init.body)), pricing_review_required: false });
      return response(sales);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="vendas" />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/precisa de revisão/i);
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
    expect(await screen.findByText(/Escolha preço fixo ou uma tabela progressiva/)).toBeTruthy();
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "PUT")).toBe(false);
    fireEvent.click(screen.getByLabelText("Preço fixo por foto"));
    fireEvent.change(screen.getByLabelText("Valor unitário da foto"), { target: { value: "R$ 7,00" } });
    fireEvent.click(screen.getByLabelText(/Confirmo a substituição/));
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([, init]) => init?.method === "PUT")).toBe(true));
    const saveCall = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(JSON.parse(String(saveCall?.[1]?.body))).toMatchObject({ pricing_mode: "fixed", fixed_unit_price_cents: 700, confirm_legacy_conversion: true });
  });

  it("seleciona tabela global e simula parcelas e economia no backend", async () => {
    const sales = { available: true, capabilities: [], pricing_mode: "progressive", fixed_unit_price_cents: null, progressive_pricing_preset_id: "preset-1", pricing_snapshot: { mode: "progressive" }, pricing_review_required: false, tiers: [{ minimum_quantity: 1, maximum_quantity: 30, unit_price_cents: 700 }, { minimum_quantity: 31, maximum_quantity: null, unit_price_cents: 600 }], pix: { copy_paste: null, qr_code_payload: null, qr_png_data_url: null, review_required: false, instructions: null }, sales_message: "", favorites_enabled: true, comments_enabled: false };
    const fetchMock = vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.endsWith("/pricing-presets")) return response({ presets: [{ id: "preset-1", code: "01", name: "Escolar", label: "01 — Escolar", version: 1, active: true, tiers: sales.tiers }] });
      if (path.includes("/pricing-presets/preset-1/quote")) return response({ quantity: 60, parcels: [{ minimum_quantity: 1, maximum_quantity: 30, quantity: 30, unit_price_cents: 700, subtotal_cents: 21000 }, { minimum_quantity: 31, maximum_quantity: null, quantity: 30, unit_price_cents: 600, subtotal_cents: 18000 }], base_total_cents: 42000, savings_cents: 3000, total_cents: 39000 });
      return response(sales);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="vendas" />);

    expect(await screen.findByRole("option", { name: "01 — Escolar" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Simular valor" }));
    expect(await screen.findByText(/60 fotos.*R\$\s*390,00/)).toBeTruthy();
    expect(screen.getByText(/Economia de R\$\s*30,00/)).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/pricing-presets/preset-1/quote?quantity=60", expect.anything());
  });

  it("cria a galeria antes de navegar para o editor", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: "source-new" }), { status: 201 })));
    render(<NewGalleryPage />);
    fireEvent.change(screen.getByLabelText("Título da galeria"), { target: { value: "Nova galeria" } });
    fireEvent.click(screen.getByRole("button", { name: "Criar e continuar" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/admin/galleries/sources/source-new/edit/ajustes"));
  });

  it("abre a prévia protegida sem oferecer a foto de conteúdo como capa", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [{ id: "folder-1", name: "Apresentação", status: "preparing", position: 0, photo_count: 1, preview_url: "/admin/photo-assets/photo-1/watermarked-preview", released_at: null }] });
      if (path.endsWith("/clients")) return response({ clients: [] });
      if (path.endsWith("/photos")) return response({ photos: [{ id: "photo-1", name: "FOTO_001.jpg", preview_url: "/admin/photo-assets/photo-1/watermarked-preview", status: "completed", error: null, can_delete: true, is_cover: false }] });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="imagens" />);
    fireEvent.click(await screen.findByRole("button", { name: "Abrir pasta Apresentação" }));
    const expand = await screen.findByRole("button", { name: "Ampliar FOTO_001.jpg" });
    fireEvent.click(expand);
    const dialog = await screen.findByRole("dialog", { name: "Prévia ampliada de FOTO_001.jpg" });
    expect(dialog).toBeTruthy();
    fireEvent.keyDown(dialog, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.queryByRole("button", { name: "Usar como capa" })).toBeNull();
    expect(screen.queryByText("Capa atual")).toBeNull();
    expect(fetchMock.mock.calls.some(([path, init]) => String(path).endsWith("/cover") && init?.method === "PUT")).toBe(false);
  });

  it("confirma a exclusão no contexto da pasta, sem criar dados no navegador", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [{ id: "folder-1", name: "Apresentação", status: "preparing", position: 0, photo_count: 1, preview_url: null, released_at: null }] });
      if (path.endsWith("/clients")) return response({ clients: [] });
      if (path.endsWith("/photos") && !init?.method) return response({ photos: [{ id: "photo-1", name: "FOTO_001.jpg", preview_url: "/admin/photo-assets/photo-1/watermarked-preview", status: "completed", error: null, can_delete: true, is_cover: false }] });
      if (path.endsWith("/photos/photo-1") && init?.method === "DELETE") return response({}, 204);
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("confirm", vi.fn(() => true));
    render(<GalleryEditor sourceId="source-1" step="imagens" />);
    fireEvent.click(await screen.findByRole("button", { name: "Abrir pasta Apresentação" }));
    fireEvent.click(await screen.findByRole("button", { name: "Excluir" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/photo-folders/folder-1/photos/photo-1",
      expect.objectContaining({ method: "DELETE" }),
    ));
  });

  it("particiona 2.001 fotos em 21 lotes dentro do limite defensivo", () => {
    const photoIds = Array.from({ length: 2_001 }, (_, index) => `photo-${index + 1}`);
    const batches = photoBulkDeleteBatches([...photoIds, photoIds[0]]);

    expect(batches).toHaveLength(21);
    expect(batches.every((batch) => batch.length <= 100)).toBe(true);
    expect(batches.flat()).toEqual(photoIds);
  });

  it("exclui vários lotes sequenciais com uma única confirmação e resultado consolidado", async () => {
    const photos = Array.from({ length: 201 }, (_, index) => ({
      id: `photo-${index + 1}`,
      name: `FOTO_${String(index + 1).padStart(4, "0")}.jpg`,
      preview_url: null,
      status: "completed",
      error: null,
      can_delete: true,
      is_cover: false,
    }));
    let remainingPhotos = photos;
    const deletedBatches: string[][] = [];
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [{ id: "folder-1", name: "Lote grande", status: "preparing", position: 0, photo_count: remainingPhotos.length, preview_url: null, released_at: null }] });
      if (path.endsWith("/photos") && init?.method === "DELETE") {
        const ids = JSON.parse(String(init.body)).photo_ids as string[];
        deletedBatches.push(ids);
        const blockedIds = deletedBatches.length === 1 ? [ids.at(-2)!] : [];
        const missingIds = deletedBatches.length === 1 ? [ids.at(-1)!] : [];
        const deletedIds = ids.filter((id) => !blockedIds.includes(id) && !missingIds.includes(id));
        remainingPhotos = remainingPhotos.filter((photo) => !deletedIds.includes(photo.id));
        return response({ deleted_ids: deletedIds, blocked_ids: blockedIds, missing_ids: missingIds });
      }
      if (path.endsWith("/photos")) return response({ photos: remainingPhotos });
      return response({ clients: [] });
    });
    const confirm = vi.fn(() => true);
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("confirm", confirm);

    render(<GalleryEditor sourceId="source-1" step="imagens" />);
    fireEvent.click(await screen.findByRole("button", { name: "Abrir pasta Lote grande" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: "Selecionar todas" }));
    fireEvent.click(screen.getByRole("button", { name: "Excluir selecionadas" }));

    expect(await screen.findByText("199 foto(s) excluída(s); 1 protegida(s) por regra comercial; 1 já ausente(s).", {}, { timeout: 5_000 })).toBeTruthy();
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(deletedBatches).toHaveLength(3);
    expect(deletedBatches.every((batch) => batch.length <= 100)).toBe(true);
    expect(deletedBatches.flat()).toEqual(photos.map((photo) => photo.id));
  }, 15_000);

  it("informa o resultado parcial, atualiza a pasta e permite repetir após falha", async () => {
    const photos = Array.from({ length: 201 }, (_, index) => ({
      id: `partial-${index + 1}`,
      name: `PARCIAL_${String(index + 1).padStart(4, "0")}.jpg`,
      preview_url: null,
      status: "completed",
      error: null,
      can_delete: true,
      is_cover: false,
    }));
    let remainingPhotos = photos;
    let deleteRequests = 0;
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [{ id: "folder-1", name: "Lote parcial", status: "preparing", position: 0, photo_count: remainingPhotos.length, preview_url: null, released_at: null }] });
      if (path.endsWith("/photos") && init?.method === "DELETE") {
        deleteRequests += 1;
        if (deleteRequests === 3) return response({ detail: "Falha simulada no terceiro lote." }, 503);
        const ids = JSON.parse(String(init.body)).photo_ids as string[];
        remainingPhotos = remainingPhotos.filter((photo) => !ids.includes(photo.id));
        return response({ deleted_ids: ids, blocked_ids: [], missing_ids: [] });
      }
      if (path.endsWith("/photos")) return response({ photos: remainingPhotos });
      return response({ clients: [] });
    });
    const confirm = vi.fn(() => true);
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("confirm", confirm);

    render(<GalleryEditor sourceId="source-1" step="imagens" />);
    fireEvent.click(await screen.findByRole("button", { name: "Abrir pasta Lote parcial" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: "Selecionar todas" }));
    fireEvent.click(screen.getByRole("button", { name: "Excluir selecionadas" }));

    expect(await screen.findByText("Resultado parcial: 200 foto(s) excluída(s). A exclusão não foi concluída: Falha simulada no terceiro lote.")).toBeTruthy();
    expect(screen.queryByText("PARCIAL_0001.jpg")).toBeNull();
    expect(screen.getByText("PARCIAL_0201.jpg")).toBeTruthy();
    fireEvent.click(screen.getByRole("checkbox", { name: "Selecionar todas" }));
    fireEvent.click(screen.getByRole("button", { name: "Excluir selecionadas" }));
    expect(await screen.findByText("1 foto(s) excluída(s).")).toBeTruthy();
    expect(deleteRequests).toBe(4);
    expect(confirm).toHaveBeenCalledTimes(2);
  }, 15_000);

  it("mantém controles de apresentação próprios e direciona a proteção global", async () => {
    const details = { cover_readiness: { status: "ready", message: "Capa pronta." }, available: true, capabilities: ["cover", "title"], font_options: [{ token: "system-sans", label: "Sistema", category: "sans", css_family: "var(--font-system-sans)" }], cover_options: [{ id: "cover-1", name: "CAPA.jpg", status: "ready", preview_url: "/admin/photo-assets/cover-1/preview" }], settings: { cover_photo_id: "cover-1", cover_preview_url: "/admin/photo-assets/cover-1/preview", cover_title_font: "system-sans", cover_title_color: "#FFFFFF", cover_title_size: 32, cover_title_position: "bottom-left" } };
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (init?.method === "PATCH") return response({});
      return path.endsWith("/editor") ? response(editor) : response(details);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="detalhes" />);
    expect(await screen.findByRole("heading", { name: "Detalhes e apresentação" })).toBeTruthy();
    expect(screen.getByLabelText("Tipografia do título")).toBeInstanceOf(HTMLSelectElement);
    expect(screen.queryByLabelText("Tipografia da marca-d’água")).toBeNull();
    expect(screen.getByText(/marca-d’água vale para as galerias da sua conta/i)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Tamanho do título"), { target: { value: "40" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar e avançar →" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/parent-galleries/source-1/settings",
      expect.objectContaining({ method: "PATCH", body: expect.stringContaining('"cover_title_size":40') }),
    ));
    expect(screen.getByRole("link", { name: /Ajustes/ }).getAttribute("href")).toBe("/admin/galleries/sources/source-1/edit/ajustes");
    expect(screen.getByRole("link", { name: /Clientes/ }).getAttribute("href")).toBe("/admin/galleries/sources/source-1/edit/clientes");
  });

  it("mantém a etapa Detalhes focada em capa e título, sem Organização ou proteção local", async () => {
    const details = { available: true, capabilities: ["cover", "title"], font_options: [{ token: "handwritten-caveat", label: "Caveat", category: "handwritten", css_family: "var(--font-handwritten-caveat)" }], cover_options: [], settings: { cover_photo_id: null, cover_preview_url: null, cover_title_font: "handwritten-caveat", cover_title_color: "#FFFFFF", cover_title_size: 32, cover_title_position: "bottom-left" } };
    vi.stubGlobal("fetch", vi.fn((path: string) => path.endsWith("/editor") ? response(editor) : response(details)));
    render(<GalleryEditor sourceId="source-1" step="detalhes" />);
    await screen.findByRole("heading", { name: "Detalhes e apresentação" });
    expect(screen.getByRole("group", { name: "Capa e título" })).toBeTruthy();
    expect(screen.queryByRole("group", { name: "Organização" })).toBeNull();
    expect(screen.queryByRole("group", { name: "Marca-d’água" })).toBeNull();
    expect(screen.getByText(/Envie uma capa para visualizar o título/)).toBeTruthy();
    expect(screen.getByRole("option", { name: /Caveat.*Manuscrita/ })).toBeTruthy();
    expect(screen.queryByLabelText(/css/i)).toBeNull();
  });

  it("mostra somente a capa vigente e atualiza a prévia de título de forma reativa", async () => {
    const details = { available: true, capabilities: ["cover", "title"], font_options: [{ token: "system-sans", label: "Sistema", category: "sans", css_family: "var(--font-system-sans)" }, { token: "handwritten-caveat", label: "Caveat", category: "handwritten", css_family: "var(--font-handwritten-caveat)" }], cover_options: [{ id: "cover-1", name: "CAPA.jpg", source: "cover_assets", status: "ready", preview_url: "/admin/photo-assets/cover-1/watermarked-preview", width: 1600, height: 1067, error: null }, { id: "content-1", name: "NÃO LISTAR.jpg", source: "content", status: "ready", preview_url: "/admin/photo-assets/content-1/watermarked-preview", width: 1600, height: 1067, error: null }], settings: { cover_photo_id: "cover-1", cover_preview_url: "/admin/photo-assets/cover-1/watermarked-preview", cover_title_font: "system-sans", cover_title_color: "#FFFFFF", cover_title_size: 32, cover_title_position: "bottom-left" } };
    const fetchMock = vi.fn((path: string, _init?: RequestInit) => path.endsWith("/editor") ? response(editor) : response(details));
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="detalhes" />);

    expect(await screen.findByText("CAPA.jpg")).toBeTruthy();
    expect(screen.getByText("Capa pronta para apresentação")).toBeTruthy();
    expect(screen.queryByText("NÃO LISTAR.jpg")).toBeNull();
    expect(screen.queryByRole("group", { name: "Opções de capa" })).toBeNull();
    expect(fetchMock.mock.calls.some(([path, init]) => String(path).endsWith("/cover") && init?.method === "PUT")).toBe(false);
    fireEvent.change(screen.getByLabelText("Tipografia do título"), { target: { value: "handwritten-caveat" } });
    fireEvent.change(screen.getByLabelText("Cor do título"), { target: { value: "#112233" } });
    const previewTitle = screen.getByText("Festa escolar", { selector: ".gallery-customization-preview-image strong" });
    expect(previewTitle.getAttribute("style")).toContain("--font-handwritten-caveat");
    expect(previewTitle.getAttribute("style")).toContain("rgb(17, 34, 51)");
    expect(screen.getByAltText("Prévia da capa da galeria")).toBeTruthy();
  });

  it("atualiza a capa em segundo plano sem remontar nem apagar a edição da Etapa 03", async () => {
    vi.useFakeTimers();
    const processingDetails = { available: true, capabilities: ["cover", "title"], font_options: [{ token: "system-sans", label: "Sistema", category: "sans", css_family: "var(--font-system-sans)" }], cover_options: [{ id: "cover-1", name: "CAPA.jpg", source: "cover_assets", status: "processing", preview_url: null, width: null, height: null, error: null }], settings: { cover_photo_id: "cover-1", cover_preview_url: null, cover_title_font: "system-sans", cover_title_color: "#FFFFFF", cover_title_size: 32, cover_title_position: "bottom-left" } };
    const readyDetails = { ...processingDetails, cover_options: [{ ...processingDetails.cover_options[0], status: "ready", preview_url: "/admin/photo-assets/cover-1/watermarked-preview", width: 1600, height: 1067 }], settings: { ...processingDetails.settings, cover_preview_url: "/admin/photo-assets/cover-1/watermarked-preview" } };
    let detailsCalls = 0;
    const fetchMock = vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      detailsCalls += 1;
      return response(detailsCalls < 3 ? processingDetails : readyDetails);
    });
    vi.stubGlobal("fetch", fetchMock);
    const { unmount } = render(<GalleryEditor sourceId="source-1" step="detalhes" />);

    await act(async () => { await Promise.resolve(); await Promise.resolve(); await Promise.resolve(); });
    expect(screen.getByRole("heading", { name: "Detalhes e apresentação" })).toBeTruthy();
    expect(screen.getByText("Processando a capa")).toBeTruthy();
    const sizeInput = screen.getByLabelText("Tamanho do título") as HTMLInputElement;
    fireEvent.change(sizeInput, { target: { value: "74" } });
    sizeInput.focus();

    await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
    expect(screen.queryByText("Abrindo a galeria")).toBeNull();
    expect(screen.getByLabelText("Tamanho do título")).toBe(sizeInput);
    expect(sizeInput.value).toBe("74");
    expect(document.activeElement).toBe(sizeInput);

    await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
    expect(screen.getByText("Capa pronta para apresentação")).toBeTruthy();
    expect(screen.getByAltText("Prévia da capa da galeria")).toBeTruthy();
    expect(sizeInput.value).toBe("74");
    const callsAfterReady = detailsCalls;

    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(detailsCalls).toBe(callsAfterReady);
    unmount();
    await act(async () => { await vi.runOnlyPendingTimersAsync(); });
    expect(detailsCalls).toBe(callsAfterReady);
  });

  it("mantém o editor após falha transitória e permite retomar a atualização da capa", async () => {
    vi.useFakeTimers();
    const processingDetails = { available: true, capabilities: ["cover", "title"], font_options: [], cover_options: [{ id: "cover-1", name: "CAPA.jpg", source: "cover_assets", status: "processing", preview_url: null, width: null, height: null, error: null }], settings: { cover_photo_id: "cover-1", cover_preview_url: null, cover_title_font: "system-sans", cover_title_color: "#FFFFFF", cover_title_size: 32, cover_title_position: "bottom-left" } };
    const readyDetails = { ...processingDetails, cover_options: [{ ...processingDetails.cover_options[0], status: "ready", preview_url: "/admin/photo-assets/cover-1/watermarked-preview" }], settings: { ...processingDetails.settings, cover_preview_url: "/admin/photo-assets/cover-1/watermarked-preview" } };
    let detailsCalls = 0;
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      detailsCalls += 1;
      if (detailsCalls === 2) return Promise.reject(new Error("Conexão temporariamente indisponível."));
      return response(detailsCalls === 1 ? processingDetails : readyDetails);
    }));
    render(<GalleryEditor sourceId="source-1" step="detalhes" />);

    await act(async () => { await Promise.resolve(); await Promise.resolve(); await Promise.resolve(); });
    await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
    expect(screen.queryByText("Abrindo a galeria")).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain("Conexão temporariamente indisponível.");

    fireEvent.click(screen.getByRole("button", { name: "Atualizar estado da capa" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
    expect(screen.getByText("Capa pronta para apresentação")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("envia uma capa dedicada pelo pipeline e mantém o editor utilizável em falha", async () => {
    let uploadFails = true;
    const details = { available: true, capabilities: ["cover", "title"], font_options: [], cover_options: [], settings: { cover_photo_id: null, cover_preview_url: null, cover_title_font: "system-sans", cover_title_color: "#FFFFFF", cover_title_size: 32, cover_title_position: "bottom-left" } };
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.endsWith("/cover-photos") && init?.method === "POST") return uploadFails ? response({ detail: "JPEG excede o limite permitido." }, 413) : response({ upload_url: "/admin/photo-assets/cover-2/source" }, 201);
      if (path.endsWith("/source") && init?.method === "PUT") return response({ status: "processing" }, 202);
      return response(details);
    });
    vi.stubGlobal("fetch", fetchMock);
    const { container } = render(<GalleryEditor sourceId="source-1" step="detalhes" />);
    await screen.findByRole("heading", { name: "Detalhes e apresentação" });
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["jpeg"], "capa.jpg", { type: "image/jpeg" });

    fireEvent.change(input, { target: { files: [file] } });
    expect(await screen.findByText("JPEG excede o limite permitido.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Enviar imagem de capa" })).toBeTruthy();

    uploadFails = false;
    fireEvent.change(input, { target: { files: [file] } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/photo-assets/cover-2/source",
      expect.objectContaining({ method: "PUT", body: file }),
    ));
    expect(await screen.findByText(/Capa definida e enviada para processamento/)).toBeTruthy();
    expect(fetchMock.mock.calls.some(([path, init]) => String(path).endsWith("/cover") && init?.method === "PUT")).toBe(false);
  });

  it("explica a rejeição de capa vertical sem trocar a prévia atual", async () => {
    const details = { available:true, capabilities:["cover","title"], font_options:[], cover_options:[{id:"cover-old",name:"Anterior.jpg",status:"ready",preview_url:"/cover-old/preview"}], settings:{cover_photo_id:"cover-old",cover_preview_url:"/cover-old/preview"} };
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => {
      if(path.endsWith("/editor")) return response(editor);
      if(path.endsWith("/cover-photos")) return response({upload_url:"/admin/photo-assets/attempt/source"},201);
      if(init?.method === "PUT") return response({detail:"Envie uma capa horizontal, com largura maior que a altura."},422);
      return response(details);
    }));
    const {container} = render(<GalleryEditor sourceId="source-1" step="detalhes" />);
    const preview = await screen.findByAltText("Prévia da capa da galeria");
    fireEvent.change(container.querySelector('input[type="file"]')!,{target:{files:[new File(["portrait"],"Vertical.jpg",{type:"image/jpeg"})]}});
    expect(await screen.findByText("Envie uma capa horizontal, com largura maior que a altura.")).toBeTruthy();
    expect(preview.getAttribute("src")).toBe("/api/cover-old/preview");
    expect(screen.getByRole("button",{name:"Substituir imagem de capa"})).toBeTruthy();
  });

  it("mantém Imagens focada em pastas e upload", async () => {
    const fetchMock = vi.fn((path: string) => path.endsWith("/editor") ? response(editor) : path.split("?")[0].endsWith("/folders") ? response({ folders: [] }) : response({ clients: [] }));
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="imagens" />);
    await screen.findByRole("heading", { name: "Imagens e pastas" });
    expect(screen.queryByRole("group", { name: "Capa e título" })).toBeNull();
    expect(screen.getByRole("group", { name: "Organização das pastas" })).toBeTruthy();
    expect(screen.getByLabelText("Nome da nova pasta")).toBeTruthy();
    expect(fetchMock.mock.calls.some(([path]) => String(path).includes("/clients"))).toBe(false);
  });

  it("salva Organização na etapa Imagens e representa os dois modos na prévia", async () => {
    let mode = "individual";
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response({ ...editor, gallery: { ...editor.gallery, folder_display_mode: mode } });
      if (path.endsWith("/settings") && init?.method === "PATCH") {
        mode = JSON.parse(String(init.body)).folder_display_mode;
        return response({ folder_display_mode: mode });
      }
      return response({ folders: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="imagens" />);

    expect(await screen.findByLabelText("Prévia com pastas lado a lado")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Exibição das pastas"), { target: { value: "sequential" } });
    expect(await screen.findByLabelText("Prévia em sequência cronológica")).toBeTruthy();
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/parent-galleries/source-1/settings",
      expect.objectContaining({ method: "PATCH", body: JSON.stringify({ folder_display_mode: "sequential" }) }),
    ));
  });

  it("distingue estados e publica somente a rodada pronta sem consultar clientes", async () => {
    const folder = { id: "folder-1", name: "Rodada incremental", status: "released", position: 0, photo_count: 4, preview_url: "/admin/photo-assets/photo-ready/watermarked-preview", released_at: "2026-09-01T00:00:00Z", publication_counts: { published: 1, ready_to_publish: 1, processing: 1, failed: 1 } };
    const photos = [
      { id: "photo-published", name: "PUBLICADA.jpg", preview_url: "/p1", status: "completed", publication_state: "published", error: null, can_delete: true, is_cover: false },
      { id: "photo-ready", name: "PRONTA.jpg", preview_url: "/p2", status: "completed", publication_state: "ready_to_publish", error: null, can_delete: true, is_cover: false },
      { id: "photo-processing", name: "PROCESSANDO.jpg", preview_url: null, status: "processing", publication_state: "processing", error: null, can_delete: true, is_cover: false },
      { id: "photo-failed", name: "FALHA.jpg", preview_url: null, status: "failed", publication_state: "failed", error: "Falha sanitizada", can_delete: true, is_cover: false },
    ];
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [folder] });
      if (path.endsWith("/photos")) return response({ photos });
      if (path.endsWith("/publish") && init?.method === "POST") return response({ published_count: 1, pending_count: 1, failed_count: 1 });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="imagens" />);

    const folderCard = (await screen.findByText("Rodada incremental")).closest("article") as HTMLElement;
    expect(folderCard.className).toContain("has-failures");
    expect(within(folderCard).getByText("1 disponíveis")).toBeTruthy();
    expect(within(folderCard).getByText("1 aguardando liberação automática")).toBeTruthy();
    expect(within(folderCard).getByText("1 preparando prévia")).toBeTruthy();
    expect(within(folderCard).getByText("1 falhas")).toBeTruthy();
    fireEvent.click(within(folderCard).getByRole("button", { name: "Abrir pasta Rodada incremental" }));
    expect(await screen.findByText("Aguardando liberação automática")).toBeTruthy();
    expect(screen.getByText("Falha sanitizada")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Publicar/ })).toBeNull();
    expect(fetchMock.mock.calls.some(([path]) => String(path).includes("/clients"))).toBe(false);
  });

  it("avança enquanto o worker conclui fotos pendentes e informa o estado transitório", async () => {
    const folder = { id: "folder-1", name: "Rodada", status: "preparing", position: 0, photo_count: 3, preview_url: null, released_at: null, publication_counts: { published: 0, ready_to_publish: 1, processing: 1, failed: 1 } };
    const fetchMock = vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [folder] });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="imagens" />);

    fireEvent.click(await screen.findByRole("button", { name: "Salvar e avançar →" }));
    expect(await screen.findByText(/1 foto\(s\) ainda preparando prévia e 1 com falha/)).toBeTruthy();
    expect(push).toHaveBeenCalledWith("/admin/galleries/sources/source-1/edit/clientes");
    expect(fetchMock.mock.calls.some(([path]) => String(path).endsWith("/publish-ready"))).toBe(false);
  });

  it("abre somente uma pasta válida recebida pelo resumo", async () => {
    const folder = { id: "folder-valid", name: "Pasta válida", status: "released", position: 0, photo_count: 0, preview_url: null, released_at: null, publication_counts: { published: 0, ready_to_publish: 0, processing: 0, failed: 0 } };
    const fetchMock = vi.fn((path: string) => path.endsWith("/editor") ? response(editor) : path.split("?")[0].endsWith("/folders") ? response({ folders: [folder] }) : path.includes("folder-valid/photos") ? response({ photos: [] }) : response({ detail: "não deveria consultar" }, 500));
    vi.stubGlobal("fetch", fetchMock);
    const { unmount } = render(<GalleryEditor sourceId="source-1" step="imagens" initialFolderId="folder-manipulated" />);
    await screen.findByText("Pasta válida");
    expect(fetchMock.mock.calls.some(([path]) => String(path).includes("folder-manipulated/photos"))).toBe(false);
    unmount();

    render(<GalleryEditor sourceId="source-1" step="imagens" initialFolderId="folder-valid" />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/admin/photo-folders/folder-valid/photos", expect.anything()));
    expect(await screen.findByRole("heading", { name: "Pasta válida" })).toBeTruthy();
  });

  it("renderiza o resumo com capa clicável, estado do link e exclusão contextual", async () => {
    const fetchMock = vi.fn((path: string) => path.split("?")[0].endsWith("/folders")
      ? response({ folders: [{ id: "folder-1", name: "Lote inicial", status: "preparing", photo_count: 2, preview_url: "/admin/photo-assets/photo-1/watermarked-preview" }] })
      : response({ name: "Evento completo", event_name: "Festa 2026", active: true, unlisted_link: null, public_link_status: "active", cover_preview_url: "/admin/photo-assets/photo-1/watermarked-preview", counts: { folders: 1, photos: 2, clients: 1 }, clients: [{ client_id: "client-1", name: "Ana Resumo", phone: "+5511999990000", registration_status: "active", derived_gallery_id: "private-1", available_count: 4, selected_count: 2, purchased_count: 1, gallery_status: "active", commercial_status: "awaiting_payment" }] }));
    vi.stubGlobal("fetch", fetchMock);
    render(<SourceGalleryDetailPage />);
    expect(await screen.findByRole("heading", { name: "Evento completo" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Pastas Públicas" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Abrir prévia da capa" }).getAttribute("href")).toBe("/admin/galleries/sources/source-1/preview");
    expect(screen.getByText("Link seguro ativo")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Abrir pasta Lote inicial" }).getAttribute("href")).toBe("/admin/galleries/sources/source-1/edit/imagens?folder=folder-1");
    expect(screen.getByRole("article", { name: "Cliente Ana Resumo" })).toBeTruthy();
    expect(screen.getByText("Aguardando pagamento")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Excluir Galeria pública" })).toBeTruthy();
  });

  it("filtra clientes da galeria aberta por nome ou telefone sem nova consulta", async () => {
    const clients = [
      { client_id: "ana", name: "Ana Lívia", phone: "+5511999990001", registration_status: "active",
        derived_gallery_id: null, available_count: 1, selected_count: 0, purchased_count: 0, gallery_status: "active" },
      { client_id: "bia", name: "Bia Costa", phone: "+5511888880002", registration_status: "active",
        derived_gallery_id: null, available_count: 0, selected_count: 0, purchased_count: 0, gallery_status: "active" },
    ];
    const fetchMock = vi.fn((path: string) => path.split("?")[0].endsWith("/folders")
      ? response({ folders: [] })
      : response({ name: "Evento", event_name: "Festa", active: true, public_link_status: "active",
        cover_preview_url: null, counts: { folders: 0, photos: 1, clients: 2 }, clients }));
    vi.stubGlobal("fetch", fetchMock);
    render(<SourceGalleryDetailPage />);
    const search = await screen.findByRole("searchbox", { name: "Buscar cliente nesta galeria por nome ou telefone" });
    expect(screen.getAllByRole("article", { name: /^Cliente / })).toHaveLength(2);
    fireEvent.change(search, { target: { value: "livia" } });
    expect(screen.getByRole("article", { name: "Cliente Ana Lívia" })).toBeTruthy();
    expect(screen.queryByRole("article", { name: "Cliente Bia Costa" })).toBeNull();
    fireEvent.change(search, { target: { value: "88 88" } });
    expect(screen.getByRole("article", { name: "Cliente Bia Costa" })).toBeTruthy();
    fireEvent.change(search, { target: { value: "sem resultado" } });
    expect(screen.getByText("Nenhuma cliente encontrada nesta galeria")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Limpar busca" }));
    expect(screen.getAllByRole("article", { name: /^Cliente / })).toHaveLength(2);
    expect(within(screen.getByRole("region", { name: "Resumo da galeria" })).getByText("Clientes vinculadas").nextElementSibling?.textContent).toBe("2");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("confirma uma vez com inventário e acompanha a exclusão até o sucesso", async () => {
    const queuedOperation = {
      operation_id: "operation-1",
      status: "queued",
      status_url: "/admin/gallery-lifecycle-operations/operation-1",
      last_error: null,
      progress: { label: "Na fila", percent: 0, failed_step: null },
      actions: { can_cancel: true, can_retry: false, should_poll: true, poll_after_ms: 1 },
    };
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [] });
      if (path.endsWith("/summary")) return response({ name: "Evento completo", event_name: "Festa", active: true, unlisted_link: null, public_link_status: "active", cover_preview_url: null, counts: { folders: 1, photos: 2, clients: 1 }, clients: [] });
      if (path.endsWith("/deletion-inventory")) return response({ operation_type: "delete_parent_gallery", target: { id: "source-1", name: "Evento completo" }, inventory: { remove: { folders: 1, photos: 1 }, preserve: { clients: 1, private_galleries: 1 } }, consequences: { private_galleries_preserved: true, private_referenced_photos_preserved: true, clients_preserved: true, commercial_history_preserved: true, restoration_available_after_start: false } });
      if (path === "/api/admin/parent-galleries/source-1" && init?.method === "DELETE") return response(queuedOperation, 202);
      if (path === "/api/admin/gallery-lifecycle-operations/operation-1") return response({ ...queuedOperation, status: "completed", progress: { label: "Concluída", percent: 100, failed_step: null }, actions: { can_cancel: false, can_retry: false, should_poll: false, poll_after_ms: null } });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<SourceGalleryDetailPage />);
    const deleteButton = await screen.findByRole("button", { name: "Excluir Galeria pública" });
    fireEvent.click(deleteButton);
    fireEvent.click(deleteButton);
    expect(await screen.findByRole("dialog", { name: "Excluir “Evento completo”?" })).toBeTruthy();
    expect(fetchMock.mock.calls.filter(([path]) => String(path).endsWith("/deletion-inventory"))).toHaveLength(1);
    expect(screen.getByText("Será removido")).toBeTruthy();
    expect(screen.getByText("Será preservado")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Excluir Evento completo" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/parent-galleries/source-1",
      expect.objectContaining({ method: "DELETE", headers: { "Idempotency-Key": expect.any(String) } }),
    ));
    expect(await screen.findByRole("heading", { name: "Concluída" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Voltar para galerias" })).toBeTruthy();
  });

  it("mostra dentro da confirmação quando o backend impede excluir a Galeria pública", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [] });
      if (path.endsWith("/summary")) return response({ name: "Evento protegido", event_name: "Festa", active: true, unlisted_link: null, public_link_status: "active", cover_preview_url: null, counts: { folders: 0, photos: 0, clients: 0 }, clients: [] });
      if (path.endsWith("/deletion-inventory")) return response({ operation_type: "delete_parent_gallery", target: { id: "source-1", name: "Evento protegido" }, inventory: { remove: {}, preserve: { orders: 1 } }, consequences: { private_galleries_preserved: true, private_referenced_photos_preserved: true, clients_preserved: true, commercial_history_preserved: true, restoration_available_after_start: false } });
      if (path === "/api/admin/parent-galleries/source-1" && init?.method === "DELETE") return response({ detail: "Pagamento comunicado aguarda revisão administrativa." }, 409);
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<SourceGalleryDetailPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Excluir Galeria pública" }));
    fireEvent.click(await screen.findByRole("button", { name: "Excluir Evento protegido" }));
    const dialog = await screen.findByRole("dialog", { name: "Excluir “Evento protegido”?" });
    expect(await within(dialog).findByRole("alert")).toHaveProperty("textContent", "Pagamento comunicado aguarda revisão administrativa.");
  });

  it("permite cancelar antes da remoção física e expõe retomada após falha", async () => {
    const failedOperation = {
      operation_id: "operation-2",
      status: "failed",
      status_url: "/admin/gallery-lifecycle-operations/operation-2",
      last_error: "Falha interna na etapa removing_storage.",
      progress: { label: "Falhou", percent: 25, failed_step: "removing_storage" },
      actions: { can_cancel: false, can_retry: true, should_poll: false, poll_after_ms: null },
    };
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [] });
      if (path.endsWith("/summary")) return response({ name: "Evento falho", event_name: "Festa", active: true, unlisted_link: null, public_link_status: "active", cover_preview_url: null, counts: { folders: 0, photos: 0, clients: 0 }, clients: [] });
      if (path.endsWith("/deletion-inventory")) return response({ operation_type: "delete_parent_gallery", target: { id: "source-1", name: "Evento falho" }, inventory: { remove: {}, preserve: {} }, consequences: { private_galleries_preserved: true, private_referenced_photos_preserved: true, clients_preserved: true, commercial_history_preserved: true, restoration_available_after_start: false } });
      if (path === "/api/admin/parent-galleries/source-1" && init?.method === "DELETE") return response(failedOperation, 202);
      if (path.endsWith("/operation-2/retry") && init?.method === "POST") return response({ ...failedOperation, status: "queued", last_error: null, progress: { label: "Na fila", percent: 25, failed_step: null }, actions: { can_cancel: true, can_retry: false, should_poll: false, poll_after_ms: null } });
      if (path.endsWith("/operation-2/cancel") && init?.method === "POST") return response({ ...failedOperation, status: "cancelled", last_error: null, progress: { label: "Cancelada", percent: 100, failed_step: null }, actions: { can_cancel: false, can_retry: false, should_poll: false, poll_after_ms: null } });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<SourceGalleryDetailPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Excluir Galeria pública" }));
    fireEvent.click(await screen.findByRole("button", { name: "Excluir Evento falho" }));
    expect(await screen.findByRole("button", { name: "Retomar operação" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retomar operação" }));
    fireEvent.click(await screen.findByRole("button", { name: "Retomar exclusão de Evento falho" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/gallery-lifecycle-operations/operation-2/retry",
      expect.objectContaining({ method: "POST" }),
    ));
    expect(await screen.findByRole("heading", { name: "Na fila" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancelar antes da remoção física" }));
    expect(await screen.findByRole("heading", { name: "Cancelada" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Fechar acompanhamento" })).toBeTruthy();
  });
});


it("exclui pasta liberada com conteúdo após confirmação e preserva a tela em caso de bloqueio", async () => {
  let deleted = false;
  let blocked = true;
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    if (path.endsWith("/editor")) return response(editor);
    if (path.endsWith("/folder-full") && init?.method === "DELETE") {
      if (blocked) return response({ detail: "Há pagamento comunicado aguardando decisão administrativa." }, 409);
      deleted = true; return response({}, 204);
    }
    if (path.split("?")[0].endsWith("/folders")) return response({ folders: deleted ? [] : [{ id: "folder-full", name: "Festa completa", status: "released", photo_count: 12, position: 0 }] });
    return response({ clients: [] });
  });
  vi.stubGlobal("fetch", fetchMock);
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  render(<GalleryEditor sourceId="source-1" step="imagens" />);
  fireEvent.click(await screen.findByRole("button", { name: "Excluir pasta Festa completa" }));
  expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "DELETE")).toHaveLength(0);
  confirm.mockReturnValue(true);
  fireEvent.click(screen.getByRole("button", { name: "Excluir pasta Festa completa" }));
  expect(await screen.findByText("Há pagamento comunicado aguardando decisão administrativa.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Excluir pasta Festa completa" })).toBeTruthy();
  blocked = false;
  fireEvent.click(screen.getByRole("button", { name: "Excluir pasta Festa completa" }));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Excluir pasta Festa completa" })).toBeNull());
  expect(confirm).toHaveBeenCalledWith(expect.stringContaining("12 foto(s)"));
});


it("recupera exclusão falha ao reabrir e só retoma após confirmar o inventário", async () => {
  const operation = {
    operation_id: "old-operation", status: "failed",
    status_url: "/admin/gallery-lifecycle-operations/old-operation",
    last_error: "Falha interna na etapa removing_records.",
    progress: { label: "Falhou", percent: 50, failed_step: "removing_records" },
    actions: { can_cancel: false, can_retry: true, should_poll: false, poll_after_ms: null },
  };
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    if (path.split("?")[0].endsWith("/folders")) return response({ folders: [] });
    if (path.endsWith("/summary")) return response({ name: "Galeria 01", event_name: "", active: true, public_link_status: "unavailable", cover_preview_url: null, counts: { folders: 2, photos: 58, clients: 1 }, clients: [], deletion_operation: operation });
    if (path.endsWith("/deletion-inventory")) return response({ target: { id: "source-1", name: "Galeria 01" }, inventory: { remove: { photos: 58, folders: 2, private_galleries: 1 }, preserve: { orders: 3 } } });
    if (path.endsWith("/old-operation/retry") && init?.method === "POST") return response({ ...operation, status: "queued", last_error: null, progress: { label: "Na fila", percent: 0, failed_step: null }, actions: { can_cancel: false, can_retry: false, should_poll: true, poll_after_ms: 1 } });
    if (path.endsWith("/old-operation")) return response({ ...operation, status: "completed", last_error: null, progress: { label: "Concluída", percent: 100, failed_step: null }, actions: { can_cancel: false, can_retry: false, should_poll: false, poll_after_ms: null } });
    return response({}, 500);
  });
  vi.stubGlobal("fetch", fetchMock);
  const page = render(<SourceGalleryDetailPage />);
  await screen.findByRole("heading", { name: "Falhou" });
  page.unmount();
  render(<SourceGalleryDetailPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Retomar operação" }));
  const dialog = await screen.findByRole("dialog", { name: "Excluir “Galeria 01”?" });
  expect(dialog.textContent).toContain("58");
  expect(dialog.textContent).not.toContain("sem uso privado");
  expect(fetchMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
  fireEvent.click(within(dialog).getByRole("button", { name: "Retomar exclusão de Galeria 01" }));
  await screen.findByRole("heading", { name: "Concluída" });
  expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
  expect(fetchMock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(false);
});

  it("mantém as fotos renderizadas enquanto o progresso da pasta é atualizado", async () => {
    const folder = { id: "folder-stable", name: "Pasta estável", status: "released", position: 0, photo_count: 1, preview_url: null, publication_counts: { published: 0, ready_to_publish: 0, processing: 1, failed: 0 } };
    let photoReads = 0;
    let releasePhotos: ((response: Response) => void) | undefined;
    const fetchMock = vi.fn((path: string) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [folder] });
      if (path.endsWith("/photos")) {
        photoReads += 1;
        if (photoReads >= 3) return new Promise<Response>((resolve) => { releasePhotos = resolve; });
        return response({ photos: [{ id: "stable-photo", name: "estável.jpg", preview_url: "/protected/stable", can_delete: true, publication_state: "published" }] });
      }
      return response({ clients: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<GalleryEditor sourceId="source-1" step="imagens" initialFolderId="folder-stable" />);
    const photo = await screen.findByRole("button", { name: "Ampliar estável.jpg" });
    await waitFor(() => expect(releasePhotos).toBeDefined(), { timeout: 5000 });
    expect(screen.queryByRole("button", { name: "Ampliar estável.jpg" })).toBe(photo);
    await act(async () => releasePhotos?.(await response({ photos: [] })));
  });

  it("mantém o lote identificado pela pasta de destino ao selecionar outra pasta", async () => {
    let finishUpload: (() => void) | undefined;
    vi.spyOn(sourceUpload, "jpegStorageKey").mockResolvedValue("folder-a/file.jpg");
    vi.spyOn(sourceUpload, "uploadJpeg").mockImplementation((_path, _file, _waiting, progress) => {
      progress?.(50, 100);
      return new Promise<void>((resolve) => { finishUpload = resolve; });
    });
    const folders = ["A", "B"].map((name, position) => ({ id: `folder-${name}`, name, status: "released", position, photo_count: 0, preview_url: null }));
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders });
      if (path.endsWith("/photos")) return response(init?.method === "POST" ? { id: "upload-photo" } : { photos: [] });
      return response({ clients: [] });
    }));
    const { container } = render(<GalleryEditor sourceId="source-1" step="imagens" />);
    fireEvent.click(await screen.findByRole("button", { name: "Abrir pasta A" }));
    const input = container.querySelector('input[name="jpeg"]') as HTMLInputElement;
    const form = input.closest("form")!;
    vi.spyOn(form, "requestSubmit").mockImplementation(() => { fireEvent.submit(form); });
    fireEvent.change(input, { target: { files: [new File(["jpeg"], "foto.jpg", { type: "image/jpeg" })] } });
    await waitFor(() => expect(finishUpload).toBeDefined());
    const progress = screen.getByRole("progressbar", { name: "Progresso do upload em A" });
    expect(progress.getAttribute("value")).toBe("0.5");
    fireEvent.click(screen.getByRole("button", { name: "Abrir pasta B" }));
    expect(screen.getByRole("progressbar", { name: "Progresso do upload em A" })).toBe(progress);
    expect(screen.getByText("Enviando foto 1 de 1")).toBeTruthy();
    await act(async () => finishUpload?.());
    expect(await screen.findByText("Upload concluído · 1 de 1 fotos")).toBeTruthy();
  });

  it("mostra a reserva por arquivo e atualiza o saldo ao confirmar o envio", async () => {
    let finishUpload: (() => void) | undefined;
    let transferFinished = false;
    vi.spyOn(sourceUpload, "jpegStorageKey").mockResolvedValue("folder-credit/file.jpg");
    vi.spyOn(sourceUpload, "uploadJpeg").mockImplementation(() => new Promise<void>((resolve) => {
      finishUpload = resolve;
    }));
    const finiteWallet = (available: number, reserved: number) => ({ mode: "finite", available_credits: available,
      reserved_credits: reserved, pending_operations: reserved, recent_consumed_credits: 0,
      recent_period_days: 30, can_upload_content: available > 0, as_of: "2026-11-01T12:00:00Z" });
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [{
        id: "folder-credit", name: "Envio", status: "released", position: 0, photo_count: 0, preview_url: null,
      }] });
      if (path === "/api/admin/credits/wallet") return response({ wallet: finiteWallet(3, 0), entries: [] });
      if (path.endsWith("/credit-operation")) return response({
        wallet: transferFinished ? finiteWallet(2, 0) : finiteWallet(2, 1), applicable: true,
        operation: { status: transferFinished ? "consumed" : "reserved", quantity: 1 },
      });
      if (path.endsWith("/photos") && init?.method === "POST") return response({ id: "photo-credit" }, 201);
      if (path.endsWith("/photos")) return response({ photos: [] });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    const { container } = render(<GalleryEditor sourceId="source-1" step="imagens" initialFolderId="folder-credit" />);
    const input = await waitFor(() => {
      const found = container.querySelector('input[name="jpeg"]') as HTMLInputElement | null;
      if (!found) throw new Error("Upload ainda não foi montado");
      return found;
    });
    const form = input.closest("form")!;
    vi.spyOn(form, "requestSubmit").mockImplementation(() => { fireEvent.submit(form); });
    fireEvent.change(input, { target: { files: [new File(["jpeg"], "retrato.jpg", { type: "image/jpeg" })] } });
    expect(await screen.findByText("1 crédito reservado enquanto o arquivo é recebido.")).toBeTruthy();
    const wallet = screen.getByLabelText("Saldo de créditos durante o envio");
    expect(within(wallet).getByText("Disponíveis").parentElement?.textContent).toContain("2");
    expect(within(wallet).getByText("Reservados").parentElement?.textContent).toContain("1");

    await act(async () => { transferFinished = true; finishUpload?.(); });
    expect(await screen.findByText("Upload concluído · 1 de 1 fotos")).toBeTruthy();
    expect(within(wallet).getByText("Disponíveis").parentElement?.textContent).toBe("Disponíveis2");
    expect(within(wallet).getByText("Reservados").parentElement?.textContent).toBe("Reservados0");
    expect(within(wallet).queryByRole("list", { name: "Estado de créditos por arquivo" })).toBeNull();
  });

  it("mantém timeout ambíguo pendente até consultar a confirmação do servidor", async () => {
    let operationStatus = "reconciliation_required";
    vi.spyOn(sourceUpload, "jpegStorageKey").mockResolvedValue("folder-unknown/file.jpg");
    vi.spyOn(sourceUpload, "uploadJpeg").mockRejectedValue(new sourceUpload.UploadJpegError("Conexão interrompida", null));
    const finiteWallet = (reserved: number) => ({ mode: "finite", available_credits: 1, reserved_credits: reserved,
      pending_operations: reserved, recent_consumed_credits: 0, recent_period_days: 30, can_upload_content: true,
      as_of: "2026-11-01T12:00:00Z" });
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [{
        id: "folder-unknown", name: "Pendência", status: "released", position: 0, photo_count: 0, preview_url: null,
      }] });
      if (path === "/api/admin/credits/wallet") return response({ wallet: finiteWallet(0), entries: [] });
      if (path.endsWith("/credit-operation")) return response({ wallet: finiteWallet(operationStatus === "reconciliation_required" ? 1 : 0),
        applicable: true, operation: { status: operationStatus, quantity: 1 } });
      if (path.endsWith("/photos") && init?.method === "POST") return response({ id: "photo-unknown" }, 201);
      if (path.endsWith("/photos")) return response({ photos: [] });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    const { container } = render(<GalleryEditor sourceId="source-1" step="imagens" initialFolderId="folder-unknown" />);
    const input = await waitFor(() => {
      const found = container.querySelector('input[name="jpeg"]') as HTMLInputElement | null;
      if (!found) throw new Error("Upload ainda não foi montado");
      return found;
    });
    const form = input.closest("form")!;
    vi.spyOn(form, "requestSubmit").mockImplementation(() => { fireEvent.submit(form); });
    fireEvent.change(input, { target: { files: [new File(["jpeg"], "incerta.jpg", { type: "image/jpeg" })] } });
    expect(await screen.findByText(/Confirmação pendente; o estado do arquivo está em reconciliação/)).toBeTruthy();
    expect(screen.queryByText(/crédito consumido, confirmado/)).toBeNull();
    expect(screen.queryByText(/Reserva liberada/)).toBeNull();

    operationStatus = "consumed";
    fireEvent.click(screen.getByRole("button", { name: "Verificar estado dos créditos" }));
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Verificar estado dos créditos" })).toBeNull();
    });
    expect(screen.getByText("Reservados").parentElement?.textContent).toBe("Reservados0");
    expect(screen.queryByRole("list", { name: "Estado de créditos por arquivo" })).toBeNull();
  });

  it.each(["source", "registration", "close"])("conta envios confirmados e fecha o lote com falha em %s", async (failure) => {
    vi.spyOn(sourceUpload, "jpegStorageKey").mockImplementation(async (_sourceId, _folderId, file) => `private/${file.name}`);
    vi.spyOn(sourceUpload, "uploadJpeg").mockImplementation(async (_path, file) => {
      if (failure === "source" && file.name === "falha.jpg") throw new Error("Transferência interrompida");
    });
    const batchCalls: Array<{ path: string; init?: RequestInit }> = [];
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      batchCalls.push({ path, init });
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [{
        id: "private-folder", name: "Retratos", audience_scope: "selected", client_names: ["Ana"],
        status: "released", position: 0, photo_count: 0, preview_url: null,
      }] });
      if (path.endsWith("/upload-batches") && init?.method === "POST") return response({ id: "batch-private" }, 201);
      if (path.endsWith("/upload-batches/batch-private/close")) return failure === "close"
        ? response({ detail: "Fechamento pendente" }, 503) : response({ status: "closed" });
      if (path.endsWith("/photos") && init?.method === "POST") {
        const name = JSON.parse(String(init.body)).filename;
        if (failure === "registration" && name === "falha.jpg") return response({ detail: "Cadastro indisponível" }, 503);
        return response({ id: `photo-${name}` }, 201);
      }
      if (path.endsWith("/photos")) return response({ photos: [] });
      if (path.endsWith("/processing")) return response({
        revision: 1, preview_strength: 50, preview_exposure_tenths: 0, facial_mode: "on",
        effective_preview: { enabled: true }, facial_available: true, facial_allowed: true, total_photos: 0,
        preview_counts: { queued: 0, processing: 0, ready: 0, failed: 0, cancelled: 0 },
        facial_counts: { completed: 0, queued: 0, processing: 0, failed: 0 }, comparison_photo_id: null,
        facial_progress: { state: "completed", total: 0, waiting_previews: 0, unindexed: 0, detected_faces: 0 },
      });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    const { container } = render(<GalleryEditor sourceId="source-1" step="imagens" initialFolderId="private-folder" />);
    const input = await waitFor(() => {
      const found = container.querySelector('input[name="jpeg"]') as HTMLInputElement | null;
      if (!found) throw new Error("Upload ainda não foi montado");
      return found;
    });
    const form = input.closest("form")!;
    vi.spyOn(form, "requestSubmit").mockImplementation(() => { fireEvent.submit(form); });
    fireEvent.change(input, { target: { files: [
      new File(["before"], "antes.jpg", { type: "image/jpeg" }),
      new File(["failed"], "falha.jpg", { type: "image/jpeg" }),
      new File(["after"], "depois.jpg", { type: "image/jpeg" }),
    ] } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/photo-folders/private-folder/upload-batches/batch-private/close",
      expect.objectContaining({ method: "POST" }),
    ));
    const registrations = batchCalls.filter(({ path, init }) => path.endsWith("/photos") && init?.method === "POST");
    expect(registrations).toHaveLength(3);
    expect(registrations.map(({ init }) => JSON.parse(String(init?.body)).upload_batch_id)).toEqual([
      "batch-private", "batch-private", "batch-private",
    ]);
    if (failure === "close") {
      expect(await screen.findByText("Envio confirmado · 3 de 3 fotos. Fechamento do lote pendente.")).toBeTruthy();
      expect(screen.getByText("Fechamento pendente")).toBeTruthy();
    } else {
      expect(await screen.findByText("Envio encerrado com pendências · 2 de 3 fotos com envio confirmado")).toBeTruthy();
      expect(screen.getByText("1 foto(s) sem confirmação de envio.")).toBeTruthy();
      expect(sourceUpload.uploadJpeg).toHaveBeenCalledWith(
        "/api/admin/photo-assets/photo-depois.jpg/source", expect.any(File), expect.any(Function), expect.any(Function),
      );
    }
  });

  async function setupPublicFolder(existingFingerprints: string[] = []) {
    const transfers = vi.spyOn(sourceUpload, "uploadJpeg").mockResolvedValue();
    const registrations: Array<{ filename: string; storage_key: string; allow_duplicate_content: boolean }> = [];
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.endsWith("/editor")) return response(editor);
      if (path.split("?")[0].endsWith("/folders")) return response({ folders: [{
        id: "public-folder", name: "Pública", audience_scope: "all", status: "preparing", position: 0,
        photo_count: existingFingerprints.length, preview_url: null,
      }] });
      if (path.endsWith("/photos") && init?.method === "POST") {
        const registration = JSON.parse(String(init.body));
        registrations.push(registration);
        return response({ id: `photo-${registration.filename}` }, 201);
      }
      if (path.endsWith("/photos")) return response({
        photos: existingFingerprints.map((content_fingerprint, index) => ({
          id: `stored-${index}`, name: `Existente ${index + 1}`, status: "ready", content_fingerprint,
        })),
      });
      const wallet = { mode: "finite", available_credits: 10000 - registrations.length, reserved_credits: 0, pending_operations: 0 };
      if (path.endsWith("/credit-operation")) return response({ wallet, operation: { status: "consumed" } });
      if (path.endsWith("/credits/wallet")) return response({ wallet });
      return response({});
    });
    vi.stubGlobal("fetch", fetchMock);
    const { container } = render(<GalleryEditor sourceId="source-1" step="imagens" initialFolderId="public-folder" />);
    const input = await waitFor(() => {
      const found = container.querySelector('input[name="jpeg"]');
      if (!found) throw new Error("Upload ainda não foi montado");
      return found;
    });
    const form = input.closest("form")!;
    vi.spyOn(form, "requestSubmit").mockImplementation(() => { fireEvent.submit(form); });
    return {
      transfers,
      registrations,
      fetchMock,
      select(files: File[]) {
        fireEvent.change(input, { target: { files } });
      },
    };
  }

  it("começa a enviar 1.019 fotos de pasta pública antes de conferir toda a seleção", async () => {
    const { transfers, registrations, fetchMock, select } = await setupPublicFolder();
    const files = Array.from({ length: 1019 }, (_, index) =>
      new File([`jpeg-${index}`], `foto-${index}.jpg`, { type: "image/jpeg" }));
    const firstRead = vi.spyOn(files[0], "arrayBuffer");
    const secondRead = files[1].arrayBuffer.bind(files[1]);
    const releaseSecondRead = Promise.withResolvers<void>();
    const releaseFirstTransfer = Promise.withResolvers<void>();
    vi.spyOn(files[1], "arrayBuffer").mockImplementation(async () => {
      await releaseSecondRead.promise;
      return secondRead();
    });
    const lastTransfer = Promise.withResolvers<void>();
    transfers.mockImplementation(async (_path, file) => {
      if (file === files.at(-1)) lastTransfer.resolve();
    }).mockImplementationOnce(() => releaseFirstTransfer.promise);

    select(files);
    try {
      await waitFor(() => expect(transfers).toHaveBeenCalledTimes(1));
      expect(screen.getByText("Enviando foto 1 de 1019")).toBeTruthy();
      expect(registrations).toEqual([{
        filename: "foto-0.jpg",
        storage_key: expect.stringMatching(/^source-1\/public-folder\/[a-f0-9]{64}-[a-f0-9-]{36}\.jpg$/),
        allow_duplicate_content: false,
      }]);
      releaseFirstTransfer.resolve();
      expect(await screen.findByText("Conferindo foto 2 de 1019")).toBeTruthy();
      expect(transfers).toHaveBeenCalledTimes(1);
      await act(async () => {
        releaseSecondRead.resolve();
        await lastTransfer.promise;
      });
    } finally {
      releaseFirstTransfer.resolve();
      releaseSecondRead.resolve();
    }
    expect(await screen.findByText("Upload concluído · 1019 de 1019 fotos", {}, { timeout: 10000 })).toBeTruthy();
    expect(firstRead).toHaveBeenCalledOnce();
    expect(transfers).toHaveBeenCalledTimes(1019);
    expect(registrations).toHaveLength(1019);
    expect(fetchMock.mock.calls.some(([path]) => path.includes("/upload-batches"))).toBe(false);
  }, 15000);

  it.each([false, true])("só envia fotos repetidas após confirmação explícita (%s)", async (allowed) => {
    const previous = new File(["conteudo existente"], "repetida-da-pasta.jpg", { type: "image/jpeg" });
    const fresh = new File(["conteudo novo"], "nova.jpg", { type: "image/jpeg" });
    const repeated = new File(["conteudo novo"], "repetida-da-selecao.jpg", { type: "image/jpeg" });
    const { transfers, registrations, select } = await setupPublicFolder([await sourceUpload.jpegFingerprint(previous)]);
    const confirm = vi.spyOn(window, "confirm").mockClear().mockImplementation((message) => {
      expect(message).toContain("2 arquivos repetidos");
      expect(message).toContain("2 crédito(s) adicional(is)");
      expect(registrations.map((photo) => photo.filename)).toEqual(["nova.jpg"]);
      expect(transfers).toHaveBeenCalledTimes(1);
      return allowed;
    });

    select([previous, fresh, repeated]);
    const count = allowed ? 3 : 1;
    expect(await screen.findByText(`Upload concluído · ${count} de ${count} fotos`)).toBeTruthy();
    expect(confirm).toHaveBeenCalledOnce();
    expect(registrations.map((photo) => [photo.filename, photo.allow_duplicate_content])).toEqual(allowed
      ? [["nova.jpg", false], ["repetida-da-pasta.jpg", true], ["repetida-da-selecao.jpg", true]]
      : [["nova.jpg", false]]);
    expect(transfers).toHaveBeenCalledTimes(count);
    if (allowed) {
      expect(registrations[0].storage_key).not.toBe(registrations[2].storage_key);
      expect(sourceUpload.jpegFingerprintFromStorageKey(registrations[0].storage_key))
        .toBe(sourceUpload.jpegFingerprintFromStorageKey(registrations[2].storage_key));
    } else {
      expect(screen.getByText(/2 repetida\(s\) ignorada\(s\)/)).toBeTruthy();
    }
  });

  it("continua o envio da pasta pública depois de uma falha de leitura", async () => {
    const unreadable = new File(["conteudo indisponível"], "falha.jpg", { type: "image/jpeg" });
    vi.spyOn(unreadable, "arrayBuffer").mockRejectedValue(new Error("Falha ao ler falha.jpg"));
    const { transfers, registrations, select } = await setupPublicFolder();
    select([unreadable, new File(["conteudo disponível"], "depois.jpg", { type: "image/jpeg" })]);

    expect(await screen.findByText("Envio encerrado com pendências · 1 de 2 fotos com envio confirmado")).toBeTruthy();
    expect(screen.getByText("Falha ao ler falha.jpg")).toBeTruthy();
    expect(registrations.map((photo) => photo.filename)).toEqual(["depois.jpg"]);
    expect(transfers).toHaveBeenCalledTimes(1);
  });

it("usa um painel único entre pasta pública e dez pastas privadas sem enfileirar pela seleção", async () => {
  const folders = Array.from({ length: 11 }, (_, position) => ({ id: `folder-${position}`,
    name: position ? `Privada ${position}` : "Pública", audience_scope: position ? "selected" : "all",
    status: "released", position, photo_count: 30, preview_url: null }));
  const fetcher = vi.fn((path: string, init?: RequestInit) => {
    if (init?.method) throw new Error("Seleção não pode enfileirar trabalho.");
    if (path.endsWith("/editor")) return response(editor);
    if (path.split("?")[0].endsWith("/folders")) return response({ folders });
    if (path.endsWith("/processing")) return response({
      revision: 1, preview_strength: path.includes("folder-0/") ? 50 : 60, preview_exposure_tenths: path.includes("folder-0/") ? 1 : 3,
      facial_mode: "on", effective_preview: { enabled: true }, facial_available: false, facial_allowed: true, total_photos: 30,
      preview_counts: { queued: 0, processing: 0, ready: 30, failed: 0, cancelled: 0 },
      facial_counts: { completed: 30, queued: 0, processing: 0, failed: 0 }, comparison_photo_id: null,
      facial_progress: { state: "completed", total: 30, waiting_previews: 0, unindexed: 0, detected_faces: 30 },
    });
    return response({ photos: [] });
  });
  vi.stubGlobal("fetch", fetcher);
  render(<GalleryEditor sourceId="source-1" step="imagens" />);
  fireEvent.click(await screen.findByRole("button", { name: "Abrir pasta Pública" }));
  await waitFor(() => expect(screen.getByLabelText("Intensidade do ajuste").getAttribute("value")).toBe("50"));
  fireEvent.click(screen.getByRole("button", { name: "Abrir pasta Privada 10" }));
  await waitFor(() => expect(screen.getByLabelText("Intensidade do ajuste").getAttribute("value")).toBe("60"));
  expect(screen.getByLabelText("Exposição do ajuste").getAttribute("value")).toBe("3");
  expect(screen.getAllByRole("region", { name: /^Processamento de/ })).toHaveLength(1);
  expect(screen.getAllByRole("slider")).toHaveLength(2);
  expect(screen.queryByText("Padrão da galeria")).toBeNull();
  expect(screen.getAllByRole("button", { name: /^Abrir pasta/ })).toHaveLength(11);
  expect(fetcher.mock.calls.some(([path]) => path.includes("include_restricted=true"))).toBe(true);
  expect(fetcher.mock.calls.every((call) => !call[1]?.method)).toBe(true);
});


it("consulta as páginas de pastas sem ocultar as restritas após o limite da primeira página", async () => {
  const fetcher = vi.fn((path: string) => {
    if (path.endsWith("/editor")) return response(editor);
    if (path.includes("include_restricted=true")) {
      const second = path.includes("offset=100");
      return response({ total: 101, folders: Array.from({ length: second ? 1 : 100 }, (_, index) => ({
        id: `folder-${second ? 100 : index}`, name: `Privada ${second ? 100 : index}`,
        audience_scope: "selected", photo_count: 0, status: "released", position: second ? 100 : index,
      })) });
    }
    return response({});
  });
  vi.stubGlobal("fetch", fetcher);
  render(<GalleryEditor sourceId="source-1" step="imagens" />);
  expect(await screen.findByRole("button", { name: "Abrir pasta Privada 100" })).toBeTruthy();
  expect(screen.getAllByRole("button", { name: /^Abrir pasta/ })).toHaveLength(101);
  expect(fetcher.mock.calls.some(([path]) => path.includes("offset=100"))).toBe(true);
});
