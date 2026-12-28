"use client";

import { type FormEvent, useId, useRef, useState } from "react";
import { requestPhotographerEmailRecovery } from "../photographer-email-recovery";
import { MarkinaButton } from "../ui-kit";
import styles from "./portal-login.module.css";

export function PortalLogin() {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  const [recovery, setRecovery] = useState(false);
  const [address, setAddress] = useState("");
  const [email, setEmail] = useState("");
  const [pending, setPending] = useState(false);
  const [sent, setSent] = useState("");
  const [error, setError] = useState("");
  const prefix = address.trim().toLowerCase();
  const validPrefix = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(prefix);

  async function recover(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setError("");
    try {
      setSent(await requestPhotographerEmailRecovery(email.trim()));
    } catch {
      setError("Não foi possível iniciar a recuperação agora. Tente novamente mais tarde.");
    } finally {
      setPending(false);
    }
  }

  return <>
    <p><MarkinaButton type="button" variant="quiet" onClick={() => dialog.current?.showModal()}>Entrar</MarkinaButton></p>
    <dialog ref={dialog} className={styles.dialog} aria-labelledby={title}>
      <h2 id={title}>{recovery ? "Recuperar senha" : "Entrar no painel"}</h2>
      {recovery ? (
        <form className="photographer-signup-form" onSubmit={recover}>
          {sent ? <>
            <p role="status">{sent}</p>
            <MarkinaButton type="button" variant="quiet" onClick={() => setSent("")}>Solicitar outro link</MarkinaButton>
          </> : <>
            <label>E-mail da conta<input type="email" autoComplete="email" autoFocus required maxLength={320}
              value={email} onChange={(event) => setEmail(event.target.value)} /></label>
            {error && <p role="alert">{error}</p>}
            <MarkinaButton type="submit" disabled={pending}>{pending ? "Enviando…" : "Receber link por e-mail"}</MarkinaButton>
          </>}
          <MarkinaButton type="button" variant="quiet" onClick={() => setRecovery(false)}>Voltar ao login</MarkinaButton>
        </form>
      ) : (
        <div className="photographer-signup-form">
          <label>Endereço do fotógrafo<input autoCapitalize="none" spellCheck={false} maxLength={63}
            value={address} onChange={(event) => setAddress(event.target.value)} /></label>
          <span>.pickyourpic.com.br</span>
          {validPrefix && <a className="mk-button mk-button--primary" href={`https://${prefix}.pickyourpic.com.br/admin`}>Ir para o login</a>}
          <MarkinaButton type="button" variant="quiet" onClick={() => setRecovery(true)}>Esqueci minha senha</MarkinaButton>
        </div>
      )}
      <MarkinaButton type="button" variant="quiet" onClick={() => dialog.current?.close()}>Fechar</MarkinaButton>
    </dialog>
  </>;
}
