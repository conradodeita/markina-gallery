import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PhotographerUploadTermsDialog, type PhotographerUploadTermsDialogView } from "./photographer-upload-terms-dialog";

afterEach(() => vi.restoreAllMocks());

function renderDialog(overrides: Partial<Parameters<typeof PhotographerUploadTermsDialog>[0]> = {}) {
  const onClose = vi.fn();
  const onAccept = vi.fn();
  const onAcceptedChange = vi.fn();
  const props = {
    view: {
      phase: "terms",
      document: {
        version: "2026-11-v1",
        text: "Termos publicados\nTexto integral do documento.",
        test_only: false,
      },
    } as PhotographerUploadTermsDialogView,
    accepted: false,
    accepting: false,
    acceptanceConfirmed: false,
    acceptanceError: "",
    settingsHref: "/admin/settings#onboarding",
    onAcceptedChange,
    onAccept,
    onReload: vi.fn(),
    onClose,
    ...overrides,
  };
  render(<PhotographerUploadTermsDialog {...props} />);
  return { onClose, onAccept, onAcceptedChange };
}

describe("PhotographerUploadTermsDialog", () => {
  it("mostra a versão e o texto integral, começa sem aceite e exige ação afirmativa", () => {
    const { onAccept, onAcceptedChange } = renderDialog();

    const dialog = screen.getByRole("dialog", { name: "Termos de uso necessários para enviar fotos" });
    expect(dialog).toBeTruthy();
    expect(screen.getByText("Versão 2026-11-v1")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Texto integral dos Termos de uso, versão 2026-11-v1" }).textContent)
      .toContain("Texto integral do documento.");
    const checkbox = screen.getByRole("checkbox", { name: "Li e aceito os Termos de uso, versão 2026-11-v1" }) as HTMLInputElement;
    expect(checkbox.checked).toBe(false);
    expect((screen.getByRole("button", { name: "Aceitar Termos" }) as HTMLButtonElement).disabled).toBe(true);

    fireEvent.click(checkbox);
    expect(onAcceptedChange).toHaveBeenCalledWith(true);
    expect(onAccept).not.toHaveBeenCalled();
  });

  it("identifica o documento sintético e mantém o foco dentro do diálogo por teclado", () => {
    const { onClose } = renderDialog({
      accepted: true,
      view: {
        phase: "terms",
        document: { version: "local-test-v1", text: "Termos sintéticos.", test_only: true },
      },
    });
    const close = screen.getByRole("button", { name: "Fechar" });
    const accept = screen.getByRole("button", { name: "Aceitar para teste local" });
    expect(screen.getByText(/Documento sintético de teste local/)).toBeTruthy();
    expect(document.activeElement).toBe(close);

    accept.focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(document.activeElement).toBe(close);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("oferece Configurações e não mostra aceite quando há bloqueio de perfil ou API", () => {
    renderDialog({ view: { phase: "blocked", message: "Complete o perfil antes do upload." } });
    expect(screen.getByRole("alert").textContent).toContain("Complete o perfil");
    expect(screen.getByRole("link", { name: "Abrir Configurações" }).getAttribute("href"))
      .toBe("/admin/settings#onboarding");
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.queryByRole("button", { name: "Aceitar Termos" })).toBeNull();
  });
});
