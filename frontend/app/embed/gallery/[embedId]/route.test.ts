import { once } from "node:events";
import { readFileSync } from "node:fs";
import { createServer, type Server } from "node:http";
import { URL as NodeUrl } from "node:url";
import { Script } from "node:vm";
import { fireEvent, screen, waitFor } from "@testing-library/dom";
import { afterEach, expect, it, vi } from "vitest";
import { GET } from "./route";

const embedId = "0ee1347c-1839-45a3-af17-23adf63a65d8.d9f2c314-fce8-4468-8f3f-ef52af4cb40b";
const embedPath = `/embed/gallery/${embedId}`;
const host = "galeria.example.test";
const directUrl = `https://${host}/?access_token=link-autorizado&return_to=%2Fgaleria`;
const origin = "https://eventos.example.test";
const clientScript = new Script(readFileSync(
  new NodeUrl("../../../../public/embedded-gallery-auth.mjs", import.meta.url), "utf8",
));
let server: Server | undefined;

async function mockMetadata(payload: object) {
  const requested = vi.fn();
  server = createServer((request, response) => {
    requested(request.url, request.headers.host);
    if (request.url !== `${embedPath}/metadata` || request.headers.host !== host) {
      response.writeHead(404, { Connection: "close" }).end();
      return;
    }
    response.writeHead(200, { "Content-Type": "application/json", Connection: "close" });
    response.end(JSON.stringify(payload));
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const address = server.address();
  if (!address || typeof address === "string") throw new Error("Mock API unavailable");
  vi.stubEnv("API_ORIGIN", `http://127.0.0.1:${address.port}`);
  return requested;
}

function requestModal(id = embedId) {
  const request = new Request(`https://${host}/embed/gallery/${id}`, { headers: { host } });
  return GET(request, { params: Promise.resolve({ embedId: id }) });
}

afterEach(async () => {
  document.body.replaceChildren();
  vi.unstubAllEnvs();
  if (server) {
    const value = server;
    server = undefined;
    await new Promise<void>((resolve, reject) => value.close((error) => error ? reject(error) : resolve()));
  }
});

it("delivers uncached, origin-scoped HTML and a direct fallback link", async () => {
  const backend = await mockMetadata({ origin, direct_url: directUrl });
  const response = await requestModal();

  expect(response.status).toBe(200);
  expect(response.headers.get("Content-Security-Policy")).toContain(`frame-ancestors ${origin}`);
  expect(response.headers.get("Cache-Control")).toBe("no-store");
  expect(backend).toHaveBeenCalledWith(`${embedPath}/metadata`, host);
  document.body.innerHTML = await response.text();
  expect(screen.getByRole("link", { name: "Abrir galeria" }).getAttribute("href")).toBe(directUrl);
});

it("rejects invalid ids and fails closed when the backend does not return one HTTPS origin", async () => {
  const backend = await mockMetadata({ origin: `${origin} https://outro.example.test`, direct_url: directUrl });
  expect((await requestModal("invalid")).status).toBe(404);
  expect(backend).not.toHaveBeenCalled();

  const unavailable = await requestModal();
  expect(unavailable.status).toBe(404);
  expect(unavailable.headers.get("Content-Security-Policy")).toContain("frame-ancestors 'none'");
  expect(await unavailable.text()).not.toContain(directUrl);
});

it("submits a complete OTP automatically, retains the manual handoff, and offers a fresh code on expiry", async () => {
  await mockMetadata({ origin, direct_url: directUrl });
  document.body.innerHTML = await (await requestModal()).text();

  const api = vi.fn()
    .mockResolvedValueOnce(Response.json({ challenge_id: "primeiro" }))
    .mockResolvedValueOnce(Response.json({ handoff: "autorizacao-opaca", expires_in: 120 }))
    .mockResolvedValueOnce(Response.json({ challenge_id: "novo" }));
  const schedule = vi.fn();
  const entry = document.querySelector<HTMLFormElement>("#embed-enter")!;
  const requestSubmit = vi.fn(() => { throw new Error("Navegação bloqueada pelo navegador"); });
  Object.defineProperty(entry, "requestSubmit", { value: requestSubmit });
  clientScript.runInNewContext({ document, fetch: api, window: { setTimeout: schedule } });

  fireEvent.input(screen.getByLabelText("Nome completo"), { target: { value: "Cliente Teste" } });
  fireEvent.input(screen.getByLabelText("Celular com DDD"), { target: { value: "(11) 99999-9999" } });
  fireEvent.submit(document.querySelector("#embed-details")!);
  const code = await screen.findByLabelText("Código do WhatsApp");
  await waitFor(() => expect((code as HTMLInputElement).disabled).toBe(false));
  fireEvent.input(code, { target: { value: "12345" } });
  expect(api).toHaveBeenCalledTimes(1);
  fireEvent.input(code, { target: { value: "123456" } });

  await waitFor(() => expect(requestSubmit).toHaveBeenCalledTimes(1));
  expect(api).toHaveBeenNthCalledWith(2, `/api${embedPath}/verify`, expect.objectContaining({
    body: JSON.stringify({ challenge_id: "primeiro", code: "123456" }),
  }));
  expect(entry.getAttribute("action")).toBe(`/api${embedPath}/enter`);
  expect(entry.method).toBe("post");
  expect(entry.target).toBe("_top");
  expect(new FormData(entry).get("handoff")).toBe("autorizacao-opaca");
  expect(screen.getByRole("button", { name: "Continuar para a galeria" })).toBeDefined();

  schedule.mock.calls[0][0]();
  expect(screen.queryByRole("button", { name: "Continuar para a galeria" })).toBeNull();
  expect(screen.getByRole("link", { name: "Abrir galeria" })).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Solicitar novo código" }));
  await waitFor(() => expect(api).toHaveBeenCalledTimes(3));
  expect(api).toHaveBeenNthCalledWith(3, `/api${embedPath}/challenge`, expect.anything());
});

it("keeps verification open with resend available when the OTP is rejected", async () => {
  await mockMetadata({ origin, direct_url: directUrl });
  document.body.innerHTML = await (await requestModal()).text();
  const api = vi.fn()
    .mockResolvedValueOnce(Response.json({ challenge_id: "tentativa" }))
    .mockResolvedValueOnce(Response.json({ detail: "Declined" }, { status: 401 }))
    .mockResolvedValueOnce(Response.json({ message: "Accepted" }, { status: 202 }));
  const schedule = vi.fn();
  clientScript.runInNewContext({ document, fetch: api, window: { setTimeout: schedule } });

  fireEvent.input(screen.getByLabelText("Nome completo"), { target: { value: "Cliente Teste" } });
  fireEvent.input(screen.getByLabelText("Celular com DDD"), { target: { value: "+55 11 99999-9999" } });
  fireEvent.submit(document.querySelector("#embed-details")!);
  const code = await screen.findByLabelText("Código do WhatsApp");
  await waitFor(() => expect((code as HTMLInputElement).disabled).toBe(false));
  fireEvent.input(code, { target: { value: "000000" } });

  await screen.findByText("O código expirou ou não pôde ser validado. Confira o código ou solicite outro.");
  expect(screen.queryByRole("button", { name: "Continuar para a galeria" })).toBeNull();
  expect(schedule).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Solicitar novo código" }));
  await waitFor(() => expect(api).toHaveBeenCalledTimes(3));
  expect(api).toHaveBeenNthCalledWith(3, `/api${embedPath}/resend`, expect.objectContaining({
    body: JSON.stringify({ challenge_id: "tentativa" }),
  }));
});
