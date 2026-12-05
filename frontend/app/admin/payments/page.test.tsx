import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import AdminPaymentsPage from "./page";

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/admin/payments");
});

const communication = {
  id: "communication-1",
  status: "pending_review",
  order_id: "12345678-order",
  client_name: "Ana",
  gallery_name: "Formatura privada",
  gallery_removed: false,
  total_cents: 1200,
  created_at: "2026-08-29T10:00:00Z",
  decided_at: null,
  can_decide: true,
  photographer_notification: { id: "notice-1", status: "failed", attempts: 1, last_error: "Falha temporária de entrega.", can_retry: true },
  client_notification: null,
};

function dashboard(name = "Ana", nextCursor: string | null = null) {
  return {
    summary: {
      clients: 1,
      orders: 2,
      total_cents: 1200,
      selected_carts: 1,
      selected_cents: 700,
      selected_pricing_unavailable: 0,
      reported_orders: 1,
      reported_cents: 1200,
      confirmed_orders: 1,
      confirmed_cents: 800,
      financial_statuses: { reported: 1, confirmed: 1 },
    },
    facets: {
      parent_galleries: [{ id: "gallery-public-1", name: "Formatura", count: 1 }],
      financial_statuses: { reported: 1 },
      delivery_statuses: { failed: 1 },
    },
    groups: [{
      client: { id: `client-${name}`, name },
      financial_status: "reported",
      totals: { orders: 2, total_cents: 1200, reported_orders: 1, reported_cents: 1200, confirmed_orders: 1, confirmed_cents: 800 },
      orders: [{
        id: `${name.toLowerCase()}-order-12345678`,
        parent_gallery: { id: "gallery-public-1", name: "Formatura", removed: false },
        gallery: { id: "gallery-private-1", name: "Formatura privada", removed: false },
        total_cents: 1200,
        financial_status: "reported",
        created_at: "2026-08-29T10:00:00Z",
        communications: [communication],
        communication,
        delivery_statuses: ["failed"],
        folders: [],
        payment_message_snapshot: null,
      }],
    }],
    selections_without_order: [{
      client: { id: "client-cart", name: "Bia" },
      gallery: { id: "gallery-cart", name: "Formatura" },
      parent_gallery: { id: "gallery-public-1", name: "Formatura" },
      selected_count: 1,
      total_cents: 500,
      pricing_available: true,
      created_at: "2026-08-29T09:00:00Z",
      folders: [{ id: "folder-1", name: "Turma", items: [{ id: "photo-1", name: "Foto 1" }] }],
    }],
    page: { next_cursor: nextCursor, limit: 12 },
  };
}

const emptyDashboard = {
  summary: { clients: 0, orders: 0, total_cents: 0, selected_carts: 0, selected_cents: 0, selected_pricing_unavailable: 0, reported_orders: 0, reported_cents: 0, confirmed_orders: 0, confirmed_cents: 0, financial_statuses: {} },
  facets: { parent_galleries: [], financial_statuses: {}, delivery_statuses: {} },
  groups: [],
  page: { next_cursor: null, limit: 12 },
};

describe("controle operacional de pagamentos", () => {
  it.each([false, true])("exibe InfinitePay apenas com histórico próprio confirmado (%s)", async (hasHistory) => {
    const data = { ...emptyDashboard, facets: { ...emptyDashboard.facets, legacy_provider_history: hasHistory } };
    vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : data,
    ), { status: 200 }))));
    render(<AdminPaymentsPage />);
    await screen.findByText("Nenhuma pendência prioritária");
    expect(Boolean(screen.queryByText("InfinitePay (histórico)", { selector: "option" }))).toBe(hasHistory);
  });
  it("abre uma seleção pelo link do painel sem impor filtro financeiro e move o foco até o carrinho", async () => {
    window.history.replaceState(null, "", "/admin/payments?client_id=client-cart&parent_gallery_id=gallery-public-1#open-selection-gallery-cart-client-cart");
    const fetchMock = vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : dashboard(),
    ), { status: 200 })));
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);

    const cart = await screen.findByRole("heading", { name: "Bia" });
    const target = cart.closest("article");
    expect(target?.id).toBe("open-selection-gallery-cart-client-cart");
    await waitFor(() => expect(document.activeElement).toBe(target));
    expect((screen.getByLabelText("Cliente / telefone") as HTMLInputElement).value).toBe("Bia");
    const request = fetchMock.mock.calls.map(([path]) => String(path)).find((path) => path.startsWith("/api/admin/payment-communications?"));
    expect(request).toBeTruthy();
    const parameters = new URL(request!, "http://localhost").searchParams;
    expect(parameters.get("client_id")).toBe("client-cart");
    expect(parameters.get("parent_gallery_id")).toBe("gallery-public-1");
    expect(parameters.has("financial_status")).toBe(false);
  });

  it("foca o cartão financeiro do cliente se a seleção do link já não existir", async () => {
    window.history.replaceState(null, "", "/admin/payments?client_id=client-Ana&parent_gallery_id=gallery-public-1#open-selection-removed-client-Ana");
    vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : dashboard(),
    ), { status: 200 }))));
    render(<AdminPaymentsPage />);

    const client = await screen.findByRole("heading", { name: "Ana" });
    const target = client.closest(".payment-client-card");
    expect(target?.id).toBe("payment-client-client-Ana");
    await waitFor(() => expect(document.activeElement).toBe(target));
  });

  it("mantém o filtro limitado e mostra o estado vazio se não restarem seleção ou pedidos", async () => {
    window.history.replaceState(null, "", "/admin/payments?client_id=client-gone&parent_gallery_id=gallery-gone#open-selection-removed-client-gone");
    const fetchMock = vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : emptyDashboard,
    ), { status: 200 })));
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);

    expect(await screen.findByText("Nenhum pagamento neste filtro")).toBeTruthy();
    const request = fetchMock.mock.calls.map(([path]) => String(path)).find((path) => path.startsWith("/api/admin/payment-communications?"));
    const parameters = new URL(request!, "http://localhost").searchParams;
    expect(parameters.get("client_id")).toBe("client-gone");
    expect(parameters.get("parent_gallery_id")).toBe("gallery-gone");
    expect(parameters.has("financial_status")).toBe(false);
  });

  it("mantém o filtro prioritário na navegação normal sem parâmetros de cliente", async () => {
    const fetchMock = vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : dashboard(),
    ), { status: 200 })));
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);
    await screen.findByRole("heading", { name: "Ana" });
    const request = fetchMock.mock.calls.map(([path]) => String(path)).find((path) => path.startsWith("/api/admin/payment-communications?"));
    expect(new URL(request!, "http://localhost").searchParams.get("financial_status")).toBe("priority");
  });

  it.each([
    ["reopened", false, "Tentativa encerrada por reabertura"],
    ["exception", true, "Conferência após reabertura"],
  ] as const)("identifica tentativa reaberta (%s) e não oferece entrega", async (financialStatus, requiresReconciliation, label) => {
    const data = dashboard();
    const order = Object.assign(data.groups[0].orders[0], {
      financial_status: financialStatus,
      payment_method: "credit_card",
      provider_payment_state: "exception",
      provider_payment_id: "legacy-payment-1",
      provider_cart_recovery: { reopened_at: "2026-10-21T17:00:00Z", requires_reconciliation: requiresReconciliation },
      payment_status: "cancelled",
      communications: [],
      communication: null,
      delivery: { album_url: null, version: 0, can_send: true, can_resend: false },
    });
    data.groups[0].financial_status = financialStatus;
    data.groups[0].orders = [order];
    vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : data,
    ), { status: 200 }))));
    render(<AdminPaymentsPage />);

    const filter = await screen.findByLabelText("Situação financeira") as HTMLSelectElement;
    expect(Array.from(filter.options).some((option) => option.textContent === "Tentativa encerrada por reabertura")).toBe(true);
    const gallery = await screen.findByRole("heading", { name: "Formatura privada" });
    fireEvent.click(screen.getByText("Ver pedido e entrega"));
    const orderCard = gallery.closest(".payment-order");
    expect(orderCard?.textContent).toContain(label);
    expect(orderCard?.textContent).toContain("somente para conferência");
    expect(screen.queryByLabelText("Link externo do álbum")).toBeNull();
    expect(screen.queryByRole("button", { name: "Enviar" })).toBeNull();
  });

  it("mostra seleção sem cobrança como finalizada, fora de aguardando pagamento", async () => {
    const data = dashboard();
    Object.assign(data.summary, { clients: 1, orders: 1, total_cents: 0, selected_carts: 0, selected_cents: 0,
      selected_pricing_unavailable: 0, reported_orders: 0, reported_cents: 0, confirmed_orders: 0,
      confirmed_cents: 0, financial_statuses: { selection_finalized: 1 } });
    Object.assign(data.facets, { financial_statuses: { selection_finalized: 1 } });
    data.groups[0].financial_status = "selection_finalized";
    data.groups[0].totals = { orders: 1, total_cents: 0, reported_orders: 0, reported_cents: 0, confirmed_orders: 0, confirmed_cents: 0 };
    data.groups[0].orders = [Object.assign(data.groups[0].orders[0], { financial_status: "selection_finalized",
      payment_status: "not_required", total_cents: 0, communications: [], communication: null,
      delivery: { album_url: "https://photos.app.goo.gl/selection", version: 1, can_send: true, can_resend: true } })];
    vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : data,
    ), { status: 200 }))));
    render(<AdminPaymentsPage />);

    const gallery = await screen.findByRole("heading", { name: "Formatura privada" });
    const orderCard = gallery.closest(".payment-order");
    expect(orderCard?.textContent).toContain("Seleção finalizada sem cobrança");
    expect(orderCard?.textContent).not.toContain("R$ 0,00");
    expect(orderCard?.textContent).not.toContain("A cliente ainda não comunicou o pagamento.");
    fireEvent.click(screen.getByText("Ver pedido e entrega"));
    expect(await screen.findByText("Seleção finalizada sem cobrança.")).toBeTruthy();
    expect(screen.getByText("Fotos disponíveis")).toBeTruthy();
  });

  it("mostra o código da compra agrupada junto ao código preservado do pedido", async () => {
    const data = dashboard();
    Object.assign(data.groups[0].orders[0].communication, { payment_group: {
      id: "group-12345678", total_cents: 2100,
      galleries: [{ order_id: "12345678-order", name: "Formatura", total_cents: 1200 }],
    } });
    vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : data,
    ), { status: 200 }))));
    render(<AdminPaymentsPage />);
    const galleryHeading = await screen.findByRole("heading", { name: "Formatura privada" });
    expect(galleryHeading.closest(".payment-order")?.querySelector(".payment-order__heading")?.textContent)
      .toContain("Compra group-12 · Pedido ana-orde");
  });

  it("mantém o resultado do envio de entrega visível após atualizar a lista", async () => {
    const album = "https://photos.app.goo.gl/SyntheticAlbum";
    let sent = false;
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      const delivery = { album_url: sent ? album : null, version: sent ? 1 : 0, can_send: true, can_resend: sent };
      if (options?.method === "PUT") {
        sent = true;
        return Promise.resolve(new Response(JSON.stringify({ delivery: { ...delivery, album_url: album, version: 1, can_resend: true }, notification: { channels: ["whatsapp", "push"] } })));
      }
      if (path.endsWith("gallery-reopening-requests")) return Promise.resolve(new Response(JSON.stringify({ requests: [] })));
      const data = dashboard();
      const order = data.groups[0].orders[0];
      const result = { ...data, groups: [{ ...data.groups[0], orders: [{ ...order, financial_status: "confirmed", communication: null, communications: [], delivery }] }] };
      return Promise.resolve(new Response(JSON.stringify(result)));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);
    fireEvent.click(await screen.findByText("Ver pedido e entrega"));
    expect(await screen.findByText("Pagamento confirmado no histórico.")).toBeTruthy();
    expect(screen.queryByText("A cliente ainda não comunicou o pagamento.")).toBeNull();
    fireEvent.change(screen.getByLabelText("Link externo do álbum"), { target: { value: album } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));
    expect(await screen.findByText("Fotos disponíveis em Compras. Aviso agendado.")).toBeTruthy();
    await waitFor(() => expect(fetchMock.mock.calls.filter(([path]) => path.startsWith("/api/admin/payment-communications"))).toHaveLength(2));
    expect(screen.getByRole("status").textContent).toContain("Aviso agendado");
    expect(screen.getByRole("button", { name: "Reenviar aviso" })).toHaveProperty("disabled", false);
    expect(screen.getByText("Ver pedido e entrega").closest("details")).toHaveProperty("open", true);
  });

  it("agrupa por cliente, mostra resumo e preserva decisão e substitui histórico por entrega", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const fetchMock = vi.fn((_path: string, options?: RequestInit) => {
      if (options?.method === "POST") return Promise.resolve(new Response(JSON.stringify({ status: "confirmed" }), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify(dashboard()), { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);

    expect(await screen.findByRole("heading", { name: "Ana" })).toBeTruthy();
    expect(screen.getByText("Valor das fotos selecionadas")).toBeTruthy();
    expect(screen.getByText("Valor dos pedidos")).toBeTruthy();
    expect(screen.getByText("Receita confirmada")).toBeTruthy();
    expect(screen.queryByText("Falhas de mensagem")).toBeNull();
    expect(screen.getByText("1 carrinho(s) sem pagamento comunicado")).toBeTruthy();
    expect(screen.getByText("1 pagamento(s) comunicado(s)")).toBeTruthy();
    expect(screen.getByText("1 depósito(s) confirmado(s)")).toBeTruthy();
    expect(screen.getByText(/7,00/)).toBeTruthy();
    expect(screen.getAllByText(/8,00/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/12,00/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Pagamento comunicado").length).toBeGreaterThan(0);
    expect(screen.queryByText(/Aviso ao fotógrafo: falha de mensagem/i)).toBeNull();
    expect(screen.getByLabelText("Link externo do álbum")).toBeTruthy();
    expect(screen.queryByText(/copia e cola|api key/i)).toBeNull();
    const pix = screen.getByRole("region", { name: "Conferência manual de PIX" });
    expect(within(pix).getByText("Confira no extrato bancário")).toBeTruthy();
    expect(within(pix).getByText("Valor deste pedido")).toBeTruthy();

    fireEvent.click(within(pix).getByRole("button", { name: "Confirmar pagamento" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/payment-communications/communication-1/decision",
      expect.objectContaining({ method: "POST" }),
    ));
    expect(await screen.findByText(/Decisão registrada/i)).toBeTruthy();

    expect(screen.queryByRole("button", { name: "Tentar enviar novamente" })).toBeNull();
  });

  it.each(["confirmed", "confirmed_undelivered"])("mostra o download HTML em %s e o remove após corrigir a confirmação", async (financialStatus) => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    let current = dashboard();
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      if (path === "/api/admin/gallery-reopening-requests") return Promise.resolve(new Response(JSON.stringify({ requests: [] })));
      if (options?.method === "POST" && path.endsWith("/decision")) {
        const confirmed = { ...communication, status: "confirmed", can_decide: false, can_correct: true };
        current = dashboard();
        current.groups[0].orders[0] = { ...current.groups[0].orders[0], financial_status: financialStatus, communication: confirmed, communications: [confirmed] };
        return Promise.resolve(new Response(JSON.stringify({ status: "confirmed" })));
      }
      if (options?.method === "POST" && path.endsWith("/correction")) {
        const pending = { ...communication, status: "pending_review", can_decide: true, can_correct: false };
        current = dashboard();
        current.groups[0].orders[0] = { ...current.groups[0].orders[0], financial_status: "reported", communication: pending, communications: [pending] };
        return Promise.resolve(new Response(JSON.stringify({ status: "pending_review" })));
      }
      return Promise.resolve(new Response(JSON.stringify(current)));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Confirmar pagamento" }));
    const download = await screen.findByRole("link", { name: "Baixar fotos compradas" }) as HTMLAnchorElement;
    expect(download.getAttribute("href")).toBe("/api/admin/parent-galleries/gallery-public-1/clients/client-Ana/selection/export.html");
    const previousAccent = document.documentElement.style.getPropertyValue("--mk-brand");
    document.documentElement.style.setProperty("--mk-brand", "#123456");
    download.addEventListener("click", (event) => event.preventDefault(), { once: true });
    fireEvent.click(download);
    expect(new URL(download.href).searchParams.get("highlight")).toBe("#123456");
    if (previousAccent) document.documentElement.style.setProperty("--mk-brand", previousAccent);
    else document.documentElement.style.removeProperty("--mk-brand");

    fireEvent.click(await screen.findByRole("button", { name: "Corrigir confirmação" }));
    await waitFor(() => expect(screen.queryByRole("link", { name: "Baixar fotos compradas" })).toBeNull());
  });

  it("omite o cartão de mensagens globais e preserva filtros e estado vazio", async () => {
    const fetchMock = vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : emptyDashboard,
    ), { status: 200 })));
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);

    expect(await screen.findByText("Nenhuma pendência prioritária")).toBeTruthy();
    expect(screen.getByText(/Ajuste os filtros ou selecione Todos/)).toBeTruthy();
    expect(screen.getByText(/^Mais filtros/)).toBeTruthy();
    expect(screen.queryByText("Mensagem global após conferência")).toBeNull();
    expect(screen.queryByText("Ver prévias")).toBeNull();
    expect(screen.queryByRole("link", { name: "Editar em Notificações" })).toBeNull();
  });

  it("combina filtros, apresenta vazio específico e permite limpar", async () => {
    const fetchMock = vi.fn((path: string) => Promise.resolve(new Response(
      JSON.stringify(path.includes("query=Inexistente") ? emptyDashboard : dashboard()),
      { status: 200 },
    )));
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);
    await screen.findByRole("heading", { name: "Ana" });

    fireEvent.change(screen.getByLabelText("Cliente / telefone"), { target: { value: "Inexistente" } });
    fireEvent.change(screen.getByLabelText("Situação financeira"), { target: { value: "reported" } });
    fireEvent.click(screen.getByRole("button", { name: "Aplicar filtros" }));

    expect(await screen.findByText("Nenhum pagamento neste filtro")).toBeTruthy();
    expect(fetchMock.mock.calls.some(([path]) => String(path).includes("query=Inexistente") && String(path).includes("financial_status=reported") && !String(path).includes("delivery_status"))).toBe(true);
    expect(screen.queryByLabelText("Entrega de mensagem")).toBeNull();
    fireEvent.click(screen.getAllByRole("button", { name: "Limpar filtros" })[1]);
    expect(await screen.findByRole("heading", { name: "Ana" })).toBeTruthy();
  });

  it("aplica as cores financeiras e deixa No carrinho depois dos pedidos", async () => {
    vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(new Response(
      JSON.stringify(path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : dashboard()),
      { status: 200 },
    ))));
    render(<AdminPaymentsPage />);
    await screen.findByRole("heading", { name: "Ana" });

    const financialFilter = screen.getByLabelText("Situação financeira") as HTMLSelectElement;
    const undelivered = financialFilter.querySelector('option[value="confirmed_undelivered"]') as HTMLOptionElement;
    expect(undelivered.textContent).toBe("Pagamento confirmado - fotos não entregues");
    expect(undelivered.style.color).toBe("var(--payment-status-confirmed-undelivered)");
    expect(financialFilter.querySelector('option[value="overdue"]')).toBeNull();
    expect(financialFilter.querySelector('option[value="expired"]')?.textContent).toBe("Pagamento expirado");
    expect(screen.queryByLabelText("Entrega de mensagem")).toBeNull();

    const reportedCard = screen.getByRole("heading", { name: "Ana" }).closest(".payment-client-card");
    const cartBadge = screen.getByText("No carrinho");
    const cartCard = cartBadge.closest(".payment-order");
    expect(reportedCard?.className).toContain("payment-client-card--reported");
    expect(cartCard?.className).toContain("payment-order--cart");
    expect(reportedCard && cartCard && (reportedCard.compareDocumentPosition(cartCard) & Node.DOCUMENT_POSITION_FOLLOWING)).toBeTruthy();
  });

  it("carrega a próxima página sem substituir os grupos anteriores", async () => {
    const fetchMock = vi.fn((path: string) => Promise.resolve(new Response(
      JSON.stringify(path.includes("cursor=next-page") ? dashboard("Bia") : dashboard("Ana", "next-page")),
      { status: 200 },
    )));
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);
    await screen.findByRole("heading", { name: "Ana" });

    fireEvent.click(screen.getByRole("button", { name: "Carregar mais clientes" }));
    expect(await screen.findByRole("heading", { name: "Bia" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Ana" })).toBeTruthy();
  });

  it("corrige confirmação sem mensagem e decide reabertura na área unificada", async () => {
    const correctedDashboard = dashboard();
    const confirmed = { ...communication, status: "confirmed", can_decide: false, can_correct: true, corrections: [] };
    correctedDashboard.groups[0].orders[0] = { ...correctedDashboard.groups[0].orders[0], financial_status: "confirmed", communication: confirmed, communications: [confirmed], folders: [] };
    const reopening = { id: "reopening-1", gallery_id: "gallery-private-1", gallery_name: "Formatura privada", folder_id: "folder-1", folder_name: "Retratos", folder_access_scope: "client", requested_by_client_name: "Ana", status: "pending", created_at: "2026-09-09T10:00:00Z", approved_until: null, notification: { id: "reopening-notice-1", status: "failed", attempts: 1, can_retry: true } };
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      if (path === "/api/admin/gallery-reopening-requests") return Promise.resolve(new Response(JSON.stringify({ requests: [reopening] }), { status: 200 }));
      if (options?.method === "POST") return Promise.resolve(new Response(JSON.stringify({ status: "pending_review" }), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify(correctedDashboard), { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("confirm", vi.fn(() => true));
    vi.stubGlobal("prompt", vi.fn(() => "14"));
    render(<AdminPaymentsPage />);
    expect(await screen.findByRole("heading", { name: "Ana" })).toBeTruthy();
    expect(screen.getByText("Pasta privada · o novo prazo valerá somente para a cliente solicitante.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Corrigir confirmação" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/payment-communications/communication-1/correction",
      expect.objectContaining({ method: "POST" }),
    ));
    fireEvent.click(await screen.findByRole("button", { name: "Definir novo prazo" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/gallery-reopening-requests/reopening-1/decision",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ decision: "approved", access_duration_days: 14 }) }),
    ));
  });

  it("informa que uma reabertura pública alcança todas as clientes autorizadas", async () => {
    const reopening = { id: "reopening-public", gallery_id: "gallery-public-1", gallery_name: "Formatura", folder_id: "folder-public", folder_name: "Turma", folder_access_scope: "all", requested_by_client_name: "Ana", status: "pending", created_at: "2026-09-09T10:00:00Z", approved_until: null, notification: { id: null, status: "sent", attempts: 1, can_retry: false } };
    vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [reopening] } : dashboard(),
    ), { status: 200 }))));
    render(<AdminPaymentsPage />);

    expect(await screen.findByText("Pasta pública · o novo prazo valerá para todas as clientes autorizadas.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Definir novo prazo" })).toBeTruthy();
  });

  it("não oferece aprovação para uma solicitação antiga sem pasta e mantém a recusa", async () => {
    const reopening = { id: "reopening-legacy", gallery_id: "gallery-old", gallery_name: "Galeria antiga", folder_id: null, folder_name: null, folder_access_scope: "all", requested_by_client_name: "Ana", status: "pending", created_at: "2026-09-09T10:00:00Z", approved_until: null, notification: { id: "notice-legacy", status: "failed", attempts: 1, can_retry: true } };
    const fetchMock = vi.fn((path: string, options?: RequestInit) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [reopening] } : options?.method === "POST" ? { status: "refused" } : dashboard(),
    ), { status: 200 })));
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);

    const legacyNote = await screen.findByText("Esta solicitação antiga não identifica uma pasta. Para definir um novo prazo, peça à cliente uma nova solicitação pela pasta desejada.");
    const card = legacyNote.closest("article");
    expect(card).toBeTruthy();
    expect(within(card!).queryByRole("button", { name: "Definir novo prazo" })).toBeNull();
    expect(within(card!).getByRole("button", { name: "Recusar" })).toBeTruthy();
    expect(within(card!).getByRole("button", { name: "Tentar aviso novamente" })).toBeTruthy();

    fireEvent.click(within(card!).getByRole("button", { name: "Recusar" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/admin/gallery-reopening-requests/reopening-legacy/decision",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ decision: "refused" }) }),
    ));
  });

  it("não presume alcance público se uma pasta vier sem escopo reconhecido", async () => {
    const reopening = { id: "reopening-unknown", gallery_id: "gallery-old", gallery_name: "Galeria", folder_id: "folder-1", folder_name: "Pasta", folder_access_scope: null, requested_by_client_name: "Ana", status: "pending", created_at: "2026-09-09T10:00:00Z", approved_until: null, notification: { id: null, status: "sent", attempts: 1, can_retry: false } };
    vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(
      path === "/api/admin/gallery-reopening-requests" ? { requests: [reopening] } : dashboard(),
    ), { status: 200 }))));
    render(<AdminPaymentsPage />);

    expect(await screen.findByText("Não foi possível identificar o alcance desta solicitação. Atualize os dados antes de definir um novo prazo.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Definir novo prazo" })).toBeNull();
    expect(screen.getByRole("button", { name: "Recusar" })).toBeTruthy();
  });
});

describe("filtro de cliente com sugestões", () => {
  it("mostra o resumo antes dos filtros e ajusta a faixa à altura real do cabeçalho", async () => {
    const header = document.createElement("header");
    header.setAttribute("data-photographer-topbar", "");
    header.style.position = "sticky";
    Object.defineProperty(header, "getBoundingClientRect", {
      value: () => ({ height: 146, width: 390, top: 0, left: 0, right: 390, bottom: 146, x: 0, y: 0, toJSON: () => ({}) }),
    });
    document.body.prepend(header);
    vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(new Response(
      JSON.stringify(path === "/api/admin/gallery-reopening-requests" ? { requests: [] } : dashboard()),
      { status: 200 },
    ))));
    render(<AdminPaymentsPage />);
    await screen.findByRole("heading", { name: "Ana" });

    const body = screen.getByLabelText("Cliente / telefone").closest(".payment-dashboard-body")!;
    const sticky = body.querySelector(".payment-filter-sticky")!;
    const summary = screen.getByRole("region", { name: "Resumo de pagamentos" });
    expect(summary.compareDocumentPosition(sticky) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await waitFor(() => expect(sticky.getAttribute("style")).toContain("top: 146px"));
    header.remove();
  });

  it("cancela a consulta anterior, seleciona identidade exata e limpa a identidade ao editar o texto", async () => {
    const fetchMock = vi.fn((path: string) => {
      if (path.startsWith("/api/admin/clients?")) {
        return Promise.resolve(new Response(JSON.stringify({ clients: [
          { id: "client-marta", name: "Marta Silva", phone: "+5511999999999" },
          { id: "client-maria", name: "Maria Souza", phone: "+5511888888888" },
        ] }), { status: 200 }));
      }
      if (path === "/api/admin/gallery-reopening-requests") return Promise.resolve(new Response(JSON.stringify({ requests: [] })));
      return Promise.resolve(new Response(JSON.stringify(dashboard()), { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);
    await screen.findByRole("heading", { name: "Ana" });

    const clientInput = screen.getByLabelText("Cliente / telefone");
    expect(screen.getAllByLabelText("Cliente / telefone")).toHaveLength(1);
    fireEvent.change(clientInput, { target: { value: "Ma" } });
    fireEvent.change(clientInput, { target: { value: "Mar" } });
    fireEvent.click(await screen.findByRole("option", { name: "Marta Silva" }));
    expect(screen.queryByText("+5511999999999")).toBeNull();
    const suggestionRequests = fetchMock.mock.calls.map(([path]) => String(path)).filter((path) => path.startsWith("/api/admin/clients?"));
    expect(suggestionRequests).toHaveLength(1);
    expect(new URL(suggestionRequests[0], "http://localhost").searchParams.get("query")).toBe("Mar");
    fireEvent.change(clientInput, { target: { value: "1199" } });
    fireEvent.click(await screen.findByRole("option", { name: "Marta Silva" }));
    const phoneSuggestionRequest = fetchMock.mock.calls.map(([path]) => String(path)).find((path) => path.startsWith("/api/admin/clients?") && new URL(path, "http://localhost").searchParams.get("query") === "1199");
    expect(phoneSuggestionRequest).toBeTruthy();

    fireEvent.click(screen.getByText(/^Mais filtros/));
    fireEvent.change(screen.getByLabelText("Situação financeira"), { target: { value: "reported" } });
    fireEvent.click(screen.getByRole("button", { name: "Aplicar" }));
    await waitFor(() => {
      const request = fetchMock.mock.calls.map(([path]) => String(path)).findLast((path) => String(path).startsWith("/api/admin/payment-communications?") && new URL(String(path), "http://localhost").searchParams.has("client_id"));
      expect(request).toBeTruthy();
      const params = new URL(request!, "http://localhost").searchParams;
      expect(params.get("query")).toBe("Marta Silva");
      expect(params.get("financial_status")).toBe("reported");
    });

    const refreshedInput = await screen.findByLabelText("Cliente / telefone");
    fireEvent.change(refreshedInput, { target: { value: "Marta nova" } });
    fireEvent.click(screen.getByRole("button", { name: "Aplicar" }));
    await waitFor(() => {
      const request = fetchMock.mock.calls.map(([path]) => String(path)).find((path) => path.startsWith("/api/admin/payment-communications?") && new URL(path, "http://localhost").searchParams.get("query") === "Marta nova");
      expect(request).toBeTruthy();
      expect(new URL(request!, "http://localhost").searchParams.has("client_id")).toBe(false);
    });
  });

  it("seleciona sugestões pelo teclado, fecha com Escape e informa vazio ou erro", async () => {
    let failSuggestions = false;
    const fetchMock = vi.fn((path: string) => {
      if (path.startsWith("/api/admin/clients?")) {
        if (failSuggestions) return Promise.resolve(new Response("{}", { status: 503 }));
        const query = new URL(path, "http://localhost").searchParams.get("query");
        return Promise.resolve(new Response(JSON.stringify({ clients: query === "Ma" ? [{ id: "client-marta", name: "Marta Silva" }] : [] }), { status: 200 }));
      }
      if (path === "/api/admin/gallery-reopening-requests") return Promise.resolve(new Response(JSON.stringify({ requests: [] })));
      return Promise.resolve(new Response(JSON.stringify(dashboard()), { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminPaymentsPage />);
    await screen.findByRole("heading", { name: "Ana" });
    const clientInput = screen.getByLabelText("Cliente / telefone");

    fireEvent.change(clientInput, { target: { value: "Ma" } });
    await screen.findByRole("option", { name: "Marta Silva" });
    fireEvent.keyDown(clientInput, { key: "ArrowDown" });
    fireEvent.keyDown(clientInput, { key: "Enter" });
    expect((clientInput as HTMLInputElement).value).toBe("Marta Silva");
    expect(screen.queryByRole("listbox")).toBeNull();

    fireEvent.change(clientInput, { target: { value: "Marta" } });
    expect((await screen.findAllByText("Nenhuma cliente encontrada.")).length).toBeGreaterThan(0);
    fireEvent.keyDown(clientInput, { key: "Escape" });
    expect(screen.queryByRole("listbox")).toBeNull();

    failSuggestions = true;
    fireEvent.change(clientInput, { target: { value: "Erro" } });
    expect((await screen.findAllByText("Não foi possível carregar sugestões de clientes.")).length).toBeGreaterThan(0);
  });
});


it("não carrega histórico por padrão e substitui páginas apenas na consulta explícita", async () => {
  const fetchMock = vi.fn((path: string) => {
    if (path.includes("removed-photo-movements")) {
      const params = new URL(path, "http://localhost").searchParams;
      const offset = Number(params.get("offset"));
      const filtered = params.get("query") === "Ana";
      return Promise.resolve(new Response(JSON.stringify({
        items: [{ id: String(offset), client_id: "client-1", parent_gallery_id: "removed-1", kind: "selected", client_name: "Ana", gallery_name: "Privada", parent_gallery_name: "Evento excluído", folder_name: "Pasta", filename: filtered ? "filtrada.jpg" : offset ? "segunda.jpg" : "primeira.jpg", occurred_at: "2026-09-01T12:00:00Z", removed_at: "2026-09-02T12:00:00Z" }],
        galleries: [{ id: "removed-1", name: "Evento excluído" }],
        page: { offset, limit: 25, has_more: offset === 0 },
      })));
    }
    return Promise.resolve(new Response(JSON.stringify(dashboard())));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<AdminPaymentsPage />);
  await screen.findByText("Receita confirmada");
  expect(fetchMock.mock.calls.some(([path]) => path.includes("removed-photo-movements"))).toBe(false);
  expect(screen.queryByRole("heading", { name: "Histórico de acervo removido" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Exibir"), { target: { value: "removed" } });
  const first = await screen.findByText("primeira.jpg");
  expect(first.closest("details")?.open).toBe(false);
  expect(screen.getByRole("option", { name: "Evento excluído" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Próxima página" }));
  await screen.findByText("segunda.jpg");
  expect(screen.queryByText("primeira.jpg")).toBeNull();
  fireEvent.change(screen.getByLabelText("Cliente"), { target: { value: "Ana" } });
  fireEvent.change(screen.getByLabelText("Galeria do histórico"), { target: { value: "removed-1" } });
  fireEvent.click(screen.getByRole("button", { name: "Consultar histórico" }));
  await screen.findByText("filtrada.jpg");
  const last = new URL(fetchMock.mock.calls.at(-1)![0], "http://localhost");
  expect(last.searchParams.get("offset")).toBe("0");
  expect(last.searchParams.get("parent_gallery_id")).toBe("removed-1");
  expect(screen.queryByText("segunda.jpg")).toBeNull();
  fireEvent.change(screen.getByLabelText("Exibir"), { target: { value: "payments" } });
  await screen.findByText("Receita confirmada");
  expect(screen.queryByText("filtrada.jpg")).toBeNull();
});
