"use client";

import { useEffect, useRef } from "react";
import styles from "./photographer-upload-terms-dialog.module.css";

export type PhotographerUploadTermsDocument = {
  version: string;
  text: string;
  test_only: boolean;
};

export type PhotographerUploadTermsDialogView =
  | { phase: "loading"; message: string }
  | { phase: "blocked"; message: string }
  | { phase: "terms"; document: PhotographerUploadTermsDocument; notice?: string }
  | { phase: "complete"; message: string };

type Props = {
  view: PhotographerUploadTermsDialogView;
  accepted: boolean;
  accepting: boolean;
  acceptanceConfirmed: boolean;
  acceptanceError: string;
  settingsHref: string;
  onAcceptedChange: (accepted: boolean) => void;
  onAccept: () => void;
  onReload: () => void;
  onClose: () => void;
};

export function PhotographerUploadTermsDialog({
  view,
  accepted,
  accepting,
  acceptanceConfirmed,
  acceptanceError,
  settingsHref,
  onAcceptedChange,
  onAccept,
  onReload,
  onClose,
}: Props) {
  const dialogRef = useRef<HTMLElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const handlersRef = useRef({ accepting, onClose });

  useEffect(() => {
    handlersRef.current = { accepting, onClose };
  }, [accepting, onClose]);

  useEffect(() => {
    closeRef.current?.focus();
    function keepFocusInside(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        if (!handlersRef.current.accepting) handlersRef.current.onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const root = dialogRef.current;
      if (!root) return;
      const focusable = Array.from(root.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])',
      ));
      if (!focusable.length) {
        event.preventDefault();
        root.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && (document.activeElement === first || document.activeElement === root)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", keepFocusInside);
    return () => document.removeEventListener("keydown", keepFocusInside);
  }, []);

  return <div className={styles.backdrop}>
    <section ref={dialogRef} className={styles.dialog} role="dialog" aria-modal="true"
      aria-labelledby="photographer-upload-terms-title" tabIndex={-1}>
      <header className={styles.header}>
        <h2 id="photographer-upload-terms-title">Termos de uso necessários para enviar fotos</h2>
        <button ref={closeRef} type="button" className={styles.close} onClick={onClose} disabled={accepting}>
          Fechar
        </button>
      </header>

      <div className={styles.body}>
        {view.phase === "loading" ? <p role="status">{view.message}</p> : null}
        {view.phase === "blocked" ? <p className={styles.error} role="alert">{view.message}</p> : null}
        {view.phase === "complete" ? <p className={styles.notice} role="status">{view.message}</p> : null}
        {view.phase === "terms" ? <>
          {view.document.test_only ? <p className={styles.synthetic} role="note">
            Documento sintético de teste local. Ele não tem validade para contratação e não libera uploads em produção.
          </p> : null}
          {view.notice ? <p className={styles.notice} role="status">{view.notice}</p> : null}
          <p><strong>Versão {view.document.version}</strong></p>
          <div className={styles.document} role="region" aria-label={`Texto integral dos Termos de uso, versão ${view.document.version}`} tabIndex={0}>
            {view.document.text}
          </div>
          {acceptanceConfirmed ? <p className={styles.notice} role="status">
            Aceite registrado para a versão exibida. Feche este diálogo e selecione as fotos novamente para iniciar o upload manualmente.
          </p> : <>
            <label className={styles.acceptance}>
              <input type="checkbox" checked={accepted} onChange={(event) => onAcceptedChange(event.target.checked)} disabled={accepting} />
              <span>{view.document.test_only
                ? "Li e aceito os Termos sintéticos para teste local"
                : `Li e aceito os Termos de uso, versão ${view.document.version}`}</span>
            </label>
            {acceptanceError ? <p className={styles.error} role="alert">{acceptanceError}</p> : null}
          </>}
        </> : null}
      </div>

      <div className={styles.actions}>
        {view.phase === "terms" && !acceptanceConfirmed ? <>
          {acceptanceError ? <a className={styles.settings} href={settingsHref}>Abrir Configurações</a> : null}
          <button type="button" className="mk-button mk-button--secondary" onClick={onReload} disabled={accepting}>
            Atualizar Termos
          </button>
          <button type="button" className="mk-button mk-button--primary" onClick={onAccept}
            disabled={!accepted || accepting}>
            {accepting ? "Registrando aceite…" : view.document.test_only ? "Aceitar para teste local" : "Aceitar Termos"}
          </button>
        </> : null}
        {view.phase === "blocked" || view.phase === "complete" ? <a className={styles.settings} href={settingsHref}>
          Abrir Configurações
        </a> : null}
        {acceptanceConfirmed || view.phase === "complete" ? <button type="button" className="mk-button mk-button--secondary" onClick={onClose}>
          Fechar e continuar manualmente
        </button> : null}
      </div>
    </section>
  </div>;
}
