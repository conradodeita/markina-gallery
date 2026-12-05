import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { SelectionReminder } from "./selection-reminder";
const preview = { client: "Ana", selected_count: 3, intent_id: "intent-1", fingerprint: "snapshot-1",
  channels: [{ channel: "whatsapp", available: true, title: "", body: "3 fotos. https://foto.example/library/cart" }] };
const reply = (value: unknown, status=200) => new Response(JSON.stringify(value), { status });
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });
it("prepara e confirma somente a seleção individual, sem disparar ao abrir", async () => {
  const fetch=vi.fn().mockResolvedValueOnce(reply(preview)).mockResolvedValueOnce(reply({ event_id:"event-1", deliveries:[{channel:"whatsapp",status:"queued"}] }));
  vi.stubGlobal("fetch",fetch);render(<SelectionReminder clientId="ana" galleryId="evento" />);
  expect(fetch).not.toHaveBeenCalled();fireEvent.click(screen.getByRole("button",{name:"Enviar lembrete"}));
  expect(await screen.findByRole("dialog")).toBeTruthy();
  expect(screen.getByText(/Ana · 3 foto/)).toBeTruthy();expect(fetch).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button",{name:"Confirmar envio"}));
  fireEvent.click(screen.getByRole("button",{name:/Registrando|Confirmar envio/}));
  await screen.findByText(/Solicitação registrada/);expect(fetch).toHaveBeenCalledTimes(2);
  expect(fetch.mock.calls[1][0]).toBe("/api/admin/clients/ana/selections/evento/reminder");
  expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({intent_id:"intent-1",fingerprint:"snapshot-1"});
  expect(screen.getByText(/Na fila/)).toBeTruthy();
});
it("cancelar não envia", async () => {
  const fetch=vi.fn().mockResolvedValue(reply(preview));vi.stubGlobal("fetch",fetch);
  render(<SelectionReminder clientId="ana" galleryId="evento" />);fireEvent.click(screen.getByRole("button",{name:"Enviar lembrete"}));
  await screen.findByRole("dialog");fireEvent.click(screen.getByRole("button",{name:"Cancelar"}));
  expect(fetch).toHaveBeenCalledTimes(1);expect(screen.queryByRole("dialog")).toBeNull();
});
it("ausência de canal orienta configuração e não habilita confirmação", async () => {
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue(reply({...preview,channels:[]})));
  render(<SelectionReminder clientId="ana" galleryId="evento" />);fireEvent.click(screen.getByRole("button",{name:"Enviar lembrete"}));
  expect(await screen.findByRole("link",{name:"Configurar lembrete em Notificações"})).toBeTruthy();
  expect(screen.queryByRole("button",{name:"Confirmar envio"})).toBeNull();
});
it("resposta perdida mantém a mesma intenção para nova confirmação", async () => {
  const fetch=vi.fn().mockResolvedValueOnce(reply(preview)).mockRejectedValueOnce(new Error("Resposta não confirmada"))
    .mockResolvedValueOnce(reply({event_id:"event-1",deliveries:[{channel:"whatsapp",status:"unknown"}]}));
  vi.stubGlobal("fetch",fetch);render(<SelectionReminder clientId="ana" galleryId="evento" />);
  fireEvent.click(screen.getByRole("button",{name:"Enviar lembrete"}));await screen.findByRole("dialog");
  fireEvent.click(screen.getByRole("button",{name:"Confirmar envio"}));await screen.findByRole("alert");
  await waitFor(()=>expect(screen.getByRole("button",{name:"Confirmar envio"})).toBeTruthy());
  fireEvent.click(screen.getByRole("button",{name:"Cancelar"}));
  expect(screen.queryByRole("dialog")).toBeNull();
  fireEvent.click(screen.getByRole("button",{name:"Retomar solicitação"}));
  await screen.findByRole("dialog");
  expect(fetch).toHaveBeenCalledTimes(2);
  fireEvent.click(screen.getByRole("button",{name:"Confirmar envio"}));await screen.findByText(/Resultado incerto/);
  expect(fetch.mock.calls[1][1].body).toBe(fetch.mock.calls[2][1].body);
});
