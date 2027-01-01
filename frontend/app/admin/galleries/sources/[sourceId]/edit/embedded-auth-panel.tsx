"use client";

import { type FormEvent, useEffect, useState } from "react";
import { MarkinaButton, StatusBadge } from "../../../../../ui-kit";
import styles from "./gallery-settings-step.module.css";

type EmbeddedAuthConfig = {
  origin: string | null;
  embed_url: string | null;
  direct_url: string | null;
  republish_required: boolean;
};

function escapeAttribute(value: string) {
  return value.replaceAll("&", "&amp;").replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function embedSnippet(config: EmbeddedAuthConfig) {
  if (!config.embed_url || !config.direct_url) return "";
  try {
    const embedded = new URL(config.embed_url);
    const direct = new URL(config.direct_url);
    if (
      !["https:", "http:"].includes(embedded.protocol) || embedded.origin !== direct.origin
      || embedded.username || embedded.password || direct.username || direct.password
    ) return "";
  } catch {
    return "";
  }
  return [
    `<iframe src="${escapeAttribute(config.embed_url)}" title="Entrar na galeria do Pick-your-Pic" width="360" height="440" style="width:100%;max-width:480px;border:0"></iframe>`,
    `<p><a href="${escapeAttribute(config.direct_url)}">Abrir galeria</a></p>`,
  ].join("\n");
}

export function EmbeddedAuthPanel({
  sourceId,
  request,
}: {
  sourceId: string;
  request: (path: string, init?: RequestInit) => Promise<EmbeddedAuthConfig>;
}) {
  const path = `/api/admin/parent-galleries/${sourceId}/embedded-auth`;
  const [config, setConfig] = useState<EmbeddedAuthConfig | null>(null);
  const [origin, setOrigin] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    const abort = new AbortController();
    request(path, { signal: abort.signal })
      .then((result) => {
        if (abort.signal.aborted) return;
        setConfig(result);
        setOrigin(result.origin ?? "");
      })
      .catch(() => {
        if (!abort.signal.aborted) setError("Não foi possível carregar a incorporação.");
      });
    return () => abort.abort();
  }, [path, request]);

  const snippet = config ? embedSnippet(config) : "";

  async function save(nextOrigin: string | null) {
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await request(path, {
        method: "PUT",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ origin: nextOrigin }),
      });
      setConfig(result);
      setOrigin(result.origin ?? "");
      setMessage(result.origin ? "Origem autorizada salva." : "Incorporação desativada.");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível salvar a incorporação.");
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (origin.trim()) void save(origin.trim());
  }

  async function copySnippet() {
    setError("");
    setMessage("");
    try {
      await navigator.clipboard.writeText(snippet);
      setMessage("Trecho copiado.");
    } catch {
      setError("Não foi possível copiar automaticamente. Selecione o trecho exibido.");
    }
  }

  return (
    <section className={`unlisted-link ${styles.linkPanel}`} aria-labelledby="embedded-auth-title">
      <div className={styles.linkHeader}>
        <h3 id="embedded-auth-title">Incorporar login no meu site</h3>
        {config ? <StatusBadge tone={config.origin ? "success" : "neutral"}>{config.origin ? "Ativo" : "Desativado"}</StatusBadge> : null}
      </div>
      {config ? (
        <>
          <form onSubmit={submit}>
            <label>
              Origem HTTPS autorizada
              <input type="url" value={origin} onChange={(event) => setOrigin(event.target.value)} placeholder="https://eventos.exemplo.com.br" required disabled={busy} />
            </label>
            <small>Use o endereço do site onde o modal será publicado, sem caminho.</small>
            <div className="gallery-access-actions">
              <MarkinaButton type="submit" disabled={busy || origin.trim() === (config.origin ?? "")}>{config.origin ? "Salvar origem" : "Ativar incorporação"}</MarkinaButton>
              {config.origin ? <MarkinaButton type="button" variant="secondary" disabled={busy} onClick={() => void save(null)}>Desativar incorporação</MarkinaButton> : null}
            </div>
          </form>
          {snippet ? (
            <>
              {config.republish_required ? (
                <p className="notice" role="status"><strong>Atualize o trecho no seu site.</strong> Copie o novo trecho e substitua o anterior na página do evento.</p>
              ) : null}
              <small>Cole o trecho na página do evento. Se o link da galeria for substituído em um incidente, o modal e o botão publicados deixarão de funcionar. Remova o trecho do site se quiser retirar o acesso incorporado.</small>
              <label>
                Trecho de incorporação
                <textarea readOnly rows={3} value={snippet} onFocus={(event) => event.currentTarget.select()} />
              </label>
              <div className="gallery-access-actions">
                <MarkinaButton type="button" variant="secondary" disabled={busy} onClick={() => void copySnippet()}>{config.republish_required ? "Copiar novo trecho" : "Copiar trecho"}</MarkinaButton>
              </div>
            </>
          ) : null}
        </>
      ) : error ? null : <p role="status">Carregando incorporação…</p>}
      {error ? <p role="alert">{error}</p> : null}
      {message ? <p role="status">{message}</p> : null}
    </section>
  );
}
