import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CreditUploadFeedback, useCreditUploadStatus } from "./credit-upload-status";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const photoId = "photo-asset-test-001";

function UploadStatusHarness() {
  const creditUpload = useCreditUploadStatus(false);
  const [readStatus, setReadStatus] = useState("pending");
  const photo = creditUpload.items.find((item) => item.photoId === photoId);

  return <>
    <button type="button" onClick={() => {
      void creditUpload.refreshPhoto(photoId, "photo.jpg").then(setReadStatus);
    }}>Refresh</button>
    <button type="button" onClick={() => creditUpload.startPhoto(photoId, "photo.jpg")}>Start</button>
    <span data-testid="photo-status">{photo?.status ?? "none"}</span>
    <span data-testid="read-status">{readStatus}</span>
  </>;
}

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("estado de créditos por foto", () => {
  it("mostra a carteira ilimitada uma vez sem repetir mensagens por arquivo", () => {
    render(<CreditUploadFeedback visible walletState="ready"
      wallet={{ mode: "unmetered", available_credits: null, reserved_credits: 0, pending_operations: 0 }}
      items={Array.from({ length: 100 }, (_, index) => ({
        photoId: `photo-${index}`, filename: `photo-${index}.jpg`, status: "unmetered" as const,
      }))} onVerifyPending={() => {}} />);
    expect(screen.getAllByText("Carteira ilimitada")).toHaveLength(1);
    expect(screen.queryByRole("list", { name: "Estado de créditos por arquivo" })).toBeNull();
    expect(screen.queryByText(/Envios ilimitados na conta/)).toBeNull();
    expect(screen.queryByText(/A conta do proprietário é ilimitada/)).toBeNull();
  });

  it("preserva pendências financeiras e sua verificação junto à carteira ilimitada", () => {
    render(<CreditUploadFeedback visible walletState="failed"
      wallet={{ mode: "unmetered", available_credits: null, reserved_credits: 0, pending_operations: 0 }}
      items={[
        { photoId: "confirmed", filename: "confirmed.jpg", status: "unmetered" },
        { photoId: "pending", filename: "pending.jpg", status: "confirmation_pending" },
      ]} onVerifyPending={() => {}} />);
    expect(screen.queryByText("confirmed.jpg")).toBeNull();
    expect(screen.getByText("pending.jpg")).toBeTruthy();
    expect(screen.getByText(/Não foi possível consultar o saldo/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Verificar estado dos créditos" })).toBeTruthy();
  });

  it("mostra o saldo finito e detalha somente operações que precisam de atenção", () => {
    render(<CreditUploadFeedback visible walletState="ready"
      wallet={{ mode: "finite", available_credits: 7, reserved_credits: 1, pending_operations: 1 }}
      items={[
        ...Array.from({ length: 100 }, (_, index) => ({
          photoId: `confirmed-${index}`, filename: `confirmed-${index}.jpg`, status: "consumed" as const,
        })),
        { photoId: "reserved", filename: "reserved.jpg", status: "reserved" },
        { photoId: "released", filename: "released.jpg", status: "released" },
      ]}
      onVerifyPending={() => {}} />);
    expect(screen.getByText("7")).toBeTruthy();
    expect(screen.getByText("reserved.jpg")).toBeTruthy();
    expect(screen.getByText("1 crédito reservado enquanto o arquivo é recebido.")).toBeTruthy();
    expect(screen.getByText("released.jpg")).toBeTruthy();
    expect(screen.getByText("Reserva liberada; o crédito voltou ao saldo disponível.")).toBeTruthy();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.queryByText(/crédito consumido, confirmado/)).toBeNull();
  });

  it("ignora a resposta da consulta anterior quando uma nova tentativa já começou", async () => {
    let resolveRead: ((response: Response) => void) | undefined;
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((resolve) => {
      resolveRead = resolve;
    })));
    render(<UploadStatusHarness />);

    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    expect(screen.getByTestId("photo-status").textContent).toBe("uploading");

    await act(async () => {
      resolveRead?.(jsonResponse({
        wallet: {
          mode: "finite",
          available_credits: 2,
          reserved_credits: 0,
          pending_operations: 0,
          as_of: "2026-11-14T12:00:00Z",
        },
        operation: { status: "released" },
      }));
    });

    await waitFor(() => expect(screen.getByTestId("read-status").textContent).toBe("confirmation_pending"));
    expect(screen.getByTestId("photo-status").textContent).toBe("uploading");
  });
});
