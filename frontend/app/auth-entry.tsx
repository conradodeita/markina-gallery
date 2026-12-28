"use client";

import { BrandLogo } from "./brand-logo";
import { LoginPhoto } from "./login-photo";
import Link from "next/link";
import { safeAdminReturn, safeClientGalleryReturn, safeClientPurchaseReturn } from "./session-recovery";
import { type FormEvent, useEffect, useState } from "react";
import styles from "./auth-entry.module.css";

type Context = "client" | "admin";
type Step = "details" | "private-notice" | "code" | "recovery-email" | "recovery-code" | "recovery-sent";
const genericError =
  "Não foi possível concluir a autenticação. Confira os dados e tente novamente.";
const brazilPhoneError =
  "Informe DDD e celular com o nono dígito: (11) 99999-9999.";
const clientOtpGuidance =
  "O código será enviado somente se este telefone tiver acesso à galeria. Se não receber, confirme seu acesso com o fotógrafo.";
const defaultBranding = { login_title: "Sua galeria, do seu jeito.", login_intro: "Entre para acessar fotos, seleções e entregas — ou gerenciar sua operação.", login_helper: "Escolha seu tipo de acesso para continuar.", logo_url: null as string | null, app_icon_url: null as string | null, favicon_url: null as string | null, login_photo_url: null as string | null };
const recoverySteps = [
  { step: "recovery-email", label: "Informe o e-mail" },
  { step: "recovery-code", label: "Confirme pelo WhatsApp, quando aplicável" },
  { step: "recovery-sent", label: "Confira a caixa de entrada" },
] as const;

type AuthEntryProps = {
  navigate?: (destination: string) => void;
  initialInvitation?: { accessToken: string; returnTo: string };
  recoveryContext?: Context;
};

const defaultNavigate = (destination: string) => window.location.assign(destination);

export function brazilPhoneDigits(value: string) {
  const digits = value.replace(/\D/g, "");
  return (digits.startsWith("55") && digits.length > 11
    ? digits.slice(2)
    : digits
  ).slice(0, 11);
}

export function formatBrazilPhone(value: string) {
  const digits = brazilPhoneDigits(value);
  if (!digits) return "";
  if (digits.length <= 2) return `(${digits}`;
  const ddd = digits.slice(0, 2);
  const mobile = digits.slice(2);
  if (mobile.length <= 5) return `(${ddd}) ${mobile}`;
  return `(${ddd}) ${mobile.slice(0, 5)}-${mobile.slice(5)}`;
}

export function brazilMobileE164(value: string) {
  const digits = brazilPhoneDigits(value);
  return /^\d{2}9\d{8}$/.test(digits) ? `+55${digits}` : null;
}

export function AuthEntry({
  navigate = defaultNavigate,
  initialInvitation,
  recoveryContext,
}: AuthEntryProps = {}) {
  const [context, setContext] = useState<Context>(recoveryContext ?? "client");
  const [step, setStep] = useState<Step>("details");
  const [challengeId, setChallengeId] = useState("");
  const [clientPhone, setClientPhone] = useState("");
  const [recoveryEmail, setRecoveryEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [branding, setBranding] = useState(defaultBranding);
  const [invitation] = useState(() => {
    if (initialInvitation) return initialInvitation;
    if (typeof window === "undefined") return { accessToken: "", returnTo: "" };
    const params = new URLSearchParams(window.location.search);
    return {
      accessToken: params.get("access_token") ?? "",
      returnTo: params.get("return_to") ?? "",
    };
  });
  const contextualClientReauthentication = recoveryContext === "client"
    && (safeClientGalleryReturn(invitation.returnTo) !== null
      || safeClientPurchaseReturn(invitation.returnTo) !== null);
  useEffect(() => {
    const controller = new AbortController();
    const brandingUrl = invitation.accessToken
      ? `/api/branding?access_token=${encodeURIComponent(invitation.accessToken)}`
      : "/api/branding";
    fetch(brandingUrl, { signal: controller.signal, cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const result = await response.json();
        if (controller.signal.aborted) return;
        setBranding({ ...defaultBranding, ...result, login_title: result.login_title || defaultBranding.login_title, login_intro: result.login_intro || defaultBranding.login_intro, login_helper: result.login_helper || defaultBranding.login_helper });
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [invitation.accessToken]);
  useEffect(() => {
    if (!branding.favicon_url) {
      document.querySelector<HTMLLinkElement>('link[rel="icon"]')?.remove();
      return;
    }
    let icon = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
    if (!icon) { icon = document.createElement("link"); icon.rel = "icon"; document.head.appendChild(icon); }
    icon.href = `/api${branding.favicon_url}`;
    return () => icon.remove();
  }, [branding.favicon_url]);
  useEffect(() => {
    if (!branding.app_icon_url) {
      document.querySelector<HTMLLinkElement>('link[rel="apple-touch-icon"]')?.remove();
      return;
    }
    let icon = document.querySelector<HTMLLinkElement>('link[rel="apple-touch-icon"]');
    if (!icon) { icon = document.createElement("link"); icon.rel = "apple-touch-icon"; document.head.appendChild(icon); }
    icon.href = `/api${branding.app_icon_url}${branding.app_icon_url.includes("?") ? "&" : "?"}size=180`;
    return () => icon.remove();
  }, [branding.app_icon_url]);
  useEffect(() => {
    let active = true;
    if (recoveryContext === "admin" && !invitation.accessToken) return;
    const clientPurchaseReturn = recoveryContext === "client"
      ? safeClientPurchaseReturn(invitation.returnTo)
      : null;
    const destinationUrl = clientPurchaseReturn
      ? `/api/auth/destination?return_to=${encodeURIComponent(clientPurchaseReturn.path)}`
      : "/api/auth/destination";
    fetch(destinationUrl, { credentials: "same-origin" })
      .then(async (sessionResponse) => {
        if (!active || !sessionResponse.ok) return;
        if (!invitation.accessToken) {
          const session = await sessionResponse.json();
          if (active && typeof session.destination === "string" && session.destination !== "/admin") {
            const clientReturn = recoveryContext === "client"
              ? safeClientGalleryReturn(invitation.returnTo)
              : null;
            navigate(clientPurchaseReturn ? session.destination : clientReturn?.path ?? session.destination);
          }
          return;
        }
        const accessResponse = await fetch("/api/public-gallery/access", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            access_token: invitation.accessToken,
            ...(invitation.returnTo ? { return_to: invitation.returnTo } : {}),
          }),
        });
        if (!accessResponse.ok) return;
        const result = await accessResponse.json();
        if (active && typeof result.destination === "string") navigate(result.destination);
      })
      .catch(() => undefined);
    return () => { active = false; };
  }, [invitation, navigate, recoveryContext]);
  async function requestCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const clientPhoneE164 = brazilMobileE164(clientPhone);
    if (context === "client" && !clientPhoneE164) {
      setMessage(brazilPhoneError);
      return;
    }
    setLoading(true);
    setMessage("");
    try {
      const clientGalleryReturn = context === "client"
        ? safeClientGalleryReturn(invitation.returnTo)
        : null;
      const clientPurchaseReturn = context === "client"
        ? safeClientPurchaseReturn(invitation.returnTo)
        : null;
      const response = await fetch(
        context === "client"
          ? "/api/auth/client/challenge"
          : "/api/auth/admin/password",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(
            context === "client"
              ? {
                  ...(data.get("fullName") ? { full_name: data.get("fullName") } : {}),
                  phone: clientPhoneE164,
                  ...(invitation.accessToken ? { access_token: invitation.accessToken } : {}),
                  ...(clientPurchaseReturn ? { return_to: clientPurchaseReturn.path }
                    : invitation.returnTo ? { return_to: invitation.returnTo } : {}),
                  ...(clientGalleryReturn ? { parent_gallery_id: clientGalleryReturn.galleryId } : {}),
                }
              : { email: data.get("email"), password: data.get("password") },
          ),
        },
      );
      const result = await response.json();
      if (!response.ok) throw new Error();
      if (context === "admin" && result.destination === "/admin") {
        navigate(recoveryContext === "admin" ? safeAdminReturn(invitation.returnTo) : "/admin");
        return;
      }
      setChallengeId(result.challenge_id);
      if (context === "client" && result.show_private_gallery_notice === true) {
        setMessage("");
        setStep("private-notice");
      } else {
        setMessage(context === "client" ? clientOtpGuidance : result.message);
        setStep("code");
      }
    } catch {
      setMessage(genericError);
    } finally {
      setLoading(false);
    }
  }
  async function verifyCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get("code");
    setLoading(true);
    setMessage("");
    try {
      const clientGalleryReturn = context === "client"
        ? safeClientGalleryReturn(invitation.returnTo)
        : null;
      const response = await fetch(
        context === "client"
          ? "/api/auth/client/verify"
          : "/api/auth/admin/totp",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ challenge_id: challengeId, code,
            ...(context === "client" && invitation.accessToken ? { access_token: invitation.accessToken } : {}),
            ...(clientGalleryReturn ? { parent_gallery_id: clientGalleryReturn.galleryId } : {}),
          }),
        },
      );
      const result = await response.json();
      if (!response.ok) {
        if (
          context === "client" &&
          response.status === 403 &&
          typeof result.detail === "string"
        ) {
          setMessage(result.detail);
          return;
        }
        throw new Error();
      }
      navigate(context === "admin" && result.destination === "/admin" && recoveryContext === "admin"
        ? safeAdminReturn(invitation.returnTo) : result.destination);
    } catch {
      setMessage(
        context === "client"
          ? "O código expirou ou não pôde ser validado. Solicite outro e tente novamente."
          : genericError,
      );
    } finally {
      setLoading(false);
    }
  }
  async function resendCode() {
    setLoading(true);
    setMessage("");
    try {
      const clientGalleryReturn = context === "client"
        ? safeClientGalleryReturn(invitation.returnTo)
        : null;
      const response = await fetch("/api/auth/client/resend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ challenge_id: challengeId,
          ...(invitation.accessToken ? { access_token: invitation.accessToken } : {}),
          ...(clientGalleryReturn ? { parent_gallery_id: clientGalleryReturn.galleryId } : {}),
        }),
      });
      await response.json();
      if (!response.ok) throw new Error();
      setMessage(clientOtpGuidance);
    } catch {
      setMessage(
        "Não foi possível reenviar o código agora. Tente novamente mais tarde.",
      );
    } finally {
      setLoading(false);
    }
  }
  async function requestRecovery(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const email = String(new FormData(event.currentTarget).get("recoveryEmail") ?? "");
    setLoading(true);
    setMessage("");
    try {
      const response = await fetch("/api/auth/admin/recovery/challenge", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error();
      setRecoveryEmail(email);
      setChallengeId(result.challenge_id);
      setMessage(result.message);
      setStep("recovery-code");
    } catch {
      setMessage("Não foi possível iniciar a recuperação agora. Tente novamente mais tarde.");
    } finally {
      setLoading(false);
    }
  }
  async function requestEmailRecovery() {
    if (!recoveryEmail) return;
    setLoading(true);
    setMessage("");
    try {
      const response = await fetch("/api/auth/photographer-signup/recovery/email-link", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: recoveryEmail }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error();
      setMessage(result.message);
      setStep("recovery-sent");
    } catch {
      setMessage("Não foi possível iniciar a recuperação agora. Tente novamente mais tarde.");
    } finally {
      setLoading(false);
    }
  }
  async function verifyRecovery(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get("code");
    setLoading(true);
    setMessage("");
    try {
      const response = await fetch("/api/auth/admin/recovery/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ challenge_id: challengeId, code }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error();
      setMessage(result.message);
      setStep("recovery-sent");
    } catch {
      setMessage("O código expirou ou não pôde ser validado. Solicite outro e tente novamente.");
    } finally {
      setLoading(false);
    }
  }
  async function resendRecovery() {
    setLoading(true);
    setMessage("");
    try {
      const response = await fetch("/api/auth/admin/recovery/resend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ challenge_id: challengeId }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error();
      setMessage(result.message);
    } catch {
      setMessage("Não foi possível reenviar o código agora. Tente novamente mais tarde.");
    } finally {
      setLoading(false);
    }
  }
  function choose(next: Context) {
    setContext(next);
    setStep("details");
    setMessage("");
    setChallengeId("");
    setClientPhone("");
    setRecoveryEmail("");
  }
  const confirmingClient = context === "client" && step === "code";
  const recoveringAdmin = context === "admin" && recoverySteps.some((item) => item.step === step);
  return (
    <main className={styles.shell}>
      <header className={styles.brand}>
        <BrandLogo src={branding.logo_url} className="product-logo--entry" />
      </header>
      <div className={confirmingClient ? styles.centered : recoveringAdmin ? styles.recoveryLayout : styles.layout}>
      {recoveringAdmin ? <aside className={styles.recoverySteps} aria-labelledby="recovery-steps-title">
        <h2 id="recovery-steps-title">Etapas da recuperação</h2>
        <ol>{recoverySteps.map((item) => <li key={item.step} aria-current={item.step === step ? "step" : undefined}>{item.label}</li>)}</ol>
      </aside> : confirmingClient ? null : <LoginPhoto url={branding.login_photo_url} />}
      <section className={`${styles.card} ${confirmingClient ? styles.confirmation : ""}`} aria-labelledby="entry-title">
        <div className={styles.heading}>
          <h1 id="entry-title">{confirmingClient ? "Confirme seu acesso" : recoveringAdmin ? "Recuperação de acesso do fotógrafo" : branding.login_title}</h1>
          {confirmingClient
            ? <p>Digite o código de seis dígitos do WhatsApp.</p>
            : recoveringAdmin ? null : <><p>{branding.login_intro}</p><p>{branding.login_helper}</p></>}
        </div>
        {recoveryContext ? <p role="status">Sua sessão terminou ou não está disponível. Entre novamente para continuar.{recoveryContext === "client" && !invitation.accessToken && !contextualClientReauthentication ? " Reabra o link enviado pelo seu fotógrafo." : ""}</p> : null}
        <div
          className={`context-tabs ${styles.tabs}`}
          role="tablist"
          aria-label="Tipo de acesso"
        >
          <button
            role="tab"
            aria-selected={context === "client"}
            className={context === "client" ? "selected" : ""}
            onClick={() => choose("client")}
          >
            Cliente
          </button>
          <button
            role="tab"
            aria-selected={context === "admin"}
            className={context === "admin" ? "selected" : ""}
            onClick={() => choose("admin")}
          >
            Fotógrafo
          </button>
        </div>
        {step === "details" && context === "client" && !invitation.accessToken && !contextualClientReauthentication ? (
          <section className="auth-form" aria-labelledby="client-link-title">
            <h2 id="client-link-title">Abra o link do seu fotógrafo</h2>
            <p>Para acessar suas fotos, use o link enviado pelo fotógrafo. Cada fotógrafo tem seu cadastro e acesso próprios.</p>
          </section>
        ) : step === "details" ? (
          <form onSubmit={requestCode} className="auth-form">
            {context === "client" ? (
              <>
                {!safeClientPurchaseReturn(invitation.returnTo) ? <label>
                  Nome completo
                  <input name="fullName" autoComplete="name" required />
                </label> : null}
                <div className="auth-phone-field">
                  <label htmlFor="client-phone">WhatsApp</label>
                  <div className="auth-phone-control">
                    <span aria-hidden="true">+55</span>
                  <input
                    id="client-phone"
                    name="phone"
                    inputMode="tel"
                    autoComplete="tel"
                    placeholder="(11) 99999-9999"
                    value={clientPhone}
                    onChange={(event) =>
                      setClientPhone(formatBrazilPhone(event.target.value))
                    }
                    pattern="\(\d{2}\) 9\d{4}-\d{4}"
                    maxLength={15}
                    aria-describedby="client-phone-help"
                    required
                  />
                  </div>
                  <small id="client-phone-help">
                    Código do Brasil (+55). Digite o DDD e o celular com o 9.
                  </small>
                </div>
              </>
            ) : (
              <>
                <label>
                  E-mail
                  <input
                    name="email"
                    type="email"
                    autoComplete="email"
                    required
                  />
                </label>
                <label>
                  Senha
                  <input
                    name="password"
                    type="password"
                    autoComplete="current-password"
                    required
                  />
                </label>
              </>
            )}
            {context === "client" ? (
              <p className="auth-helper">Use este acesso somente para suas fotos. Dúvidas ou problemas de privacidade? Contate o fotógrafo pelo canal em que recebeu o convite.</p>
            ) : null}
            <button className="primary" disabled={loading}>
              {loading
                ? "Aguarde…"
                : context === "client"
                  ? "Receber código"
                  : "Continuar"}
            </button>
            {context === "admin" ? (
              <div className={styles.secondaryActions}>
                <button
                  type="button"
                  className="link-button"
                  onClick={() => { setStep("recovery-email"); setMessage(""); }}
                >
                  Esqueci minha senha
                </button>
                <Link className="link-button" href="/photographer-signup">Criar conta de fotógrafo</Link>
              </div>
            ) : null}
          </form>
        ) : step === "private-notice" && context === "client" ? (
          <section className="auth-form" aria-labelledby="private-gallery-title">
            <div>
              <h2 id="private-gallery-title">Galeria privada</h2>
              <p>Esta galeria é privada. Para acessar, peça ao fotógrafo um convite individual.</p>
              <p>Se você já recebeu um convite, continue para informar o código.</p>
            </div>
            <button
              type="button"
              className="primary"
              disabled={loading}
              onClick={() => {
                setMessage(clientOtpGuidance);
                setStep("code");
              }}
            >
              Já tenho um convite
            </button>
            <button
              type="button"
              className="secondary"
              disabled={loading}
              onClick={() => {
                setMessage("");
                setStep("details");
              }}
            >
              Voltar
            </button>
          </section>
        ) : step === "code" ? (
          <form onSubmit={verifyCode} className={`auth-form ${confirmingClient ? styles.otpForm : ""}`}>
            <label>
              {context === "client"
                ? "Código de acesso"
                : "Código do autenticador ou de recuperação"}
              <input
                name="code"
                className={confirmingClient ? styles.otpInput : undefined}
                inputMode={context === "client" ? "numeric" : "text"}
                autoComplete="one-time-code"
                pattern={context === "client" ? "[0-9]{6}" : "[0-9]{6}|[A-Za-z0-9_-]{24}"}
                maxLength={context === "client" ? 6 : 24}
                required
                autoFocus
              />
            </label>
            <button className="primary" disabled={loading}>
              {loading ? "Validando…" : "Entrar"}
            </button>
            {context === "client" && (
              <button
                type="button"
                className="link-button"
                disabled={loading}
                onClick={resendCode}
              >
                Reenviar código
              </button>
            )}
            <button
              type="button"
              className="secondary"
              onClick={() => setStep("details")}
            >
              Voltar
            </button>
          </form>
        ) : step === "recovery-email" ? (
          <form key="recovery-email" onSubmit={requestRecovery} className="auth-form" aria-labelledby="recovery-title">
            <div>
              <h2 id="recovery-title">Recuperar acesso</h2>
              <p className="auth-helper">Informe o e-mail administrativo. No endereço do seu tenant, você pode pedir um link para o e-mail verificado da conta. Se o autenticador estiver ativo, tenha o código em mãos. Contas com WhatsApp próprio também podem receber um código nesse canal.</p>
            </div>
            <label>
              E-mail administrativo
              <input name="recoveryEmail" type="email" autoComplete="email" value={recoveryEmail} onChange={(event) => setRecoveryEmail(event.target.value)} required autoFocus />
            </label>
            <button className="primary" disabled={loading}>{loading ? "Aguarde…" : "Receber código"}</button>
            <button type="button" className="secondary" disabled={loading || !recoveryEmail} onClick={requestEmailRecovery}>Receber link por e-mail</button>
            <button type="button" className="secondary" onClick={() => { setStep("details"); setMessage(""); }}>Voltar ao login</button>
          </form>
        ) : step === "recovery-code" ? (
          <form key="recovery-code" onSubmit={verifyRecovery} className={`auth-form ${styles.otpForm}`} aria-labelledby="recovery-code-title">
            <div>
              <h2 id="recovery-code-title">Confirme pelo WhatsApp</h2>
              <p className="auth-helper">Digite o código de seis dígitos. Por segurança, a resposta não confirma se o e-mail está cadastrado.</p>
            </div>
            <label>
              Código de recuperação
              <input className={styles.otpInput} name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required autoFocus />
            </label>
            <button className="primary" disabled={loading}>{loading ? "Validando…" : "Validar código"}</button>
            <button type="button" className="link-button" disabled={loading} onClick={resendRecovery}>Reenviar código</button>
            <button type="button" className="secondary" onClick={() => { setStep("recovery-email"); setMessage(""); }}>Corrigir e-mail</button>
          </form>
        ) : (
          <section className="auth-form" aria-labelledby="recovery-sent-title">
            <div>
              <h2 id="recovery-sent-title">Confira seu e-mail</h2>
              <p className="auth-helper">Se a conta estiver apta, enviamos um link de uso único para criar uma nova senha. O link expira e não realiza login automático.</p>
            </div>
            <button type="button" className="secondary" onClick={() => choose("admin")}>Voltar ao login</button>
          </section>
        )}
        {message && (
          <p className="form-message" role="status">
            {message}
          </p>
        )}
      </section>
      </div>
    </main>
  );
}
