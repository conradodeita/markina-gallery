"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { MarkinaButton, PageHeading, SurfaceCard } from "../ui-kit";
import { PortalLogin } from "./portal-login";
import { TurnstileWidget } from "./turnstile-widget";

type Setup = { photographer_name: string; email: string };
type Address = { base_domain: string; state: "unselected" | "reserved" | "ready"; hostname: string | null; suggested_prefix: string | null; public_url: string | null };
type SignupConfig = { turnstile_enabled: boolean; turnstile_site_key: string | null };

async function signupRequest(path: string, body?: unknown) {
  const response = await fetch(`/api/auth/photographer-signup${path}`, {
    method: body ? "POST" : "GET", credentials: "same-origin", cache: "no-store",
    ...(body ? { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) throw new Error(response.status === 404 || response.status === 503 ? "Cadastro em preparação. Tente novamente mais tarde." : response.status === 429 ? "Aguarde antes de tentar novamente." : "Não foi possível concluir esta etapa. Confira os dados ou reinicie o cadastro.");
  return response.json();
}

export default function PhotographerSignupPage() {
  const [step, setStep] = useState<"start" | "email" | "setup" | "active">("start");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [adultAttested, setAdultAttested] = useState(false);
  const [requestId, setRequestId] = useState("");
  const [otp, setOtp] = useState("");
  const [setup, setSetup] = useState<Setup | null>(null);
  const [address, setAddress] = useState<Address | null>(null);
  const [prefix, setPrefix] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [signupConfig, setSignupConfig] = useState<SignupConfig | null>(null);
  const [turnstileToken, setTurnstileToken] = useState("");
  const [turnstileReset, setTurnstileReset] = useState(0);

  useEffect(() => {
    let current = true;
    signupRequest("/config")
      .then((result: SignupConfig) => {
        if (current) setSignupConfig(result);
      })
      .catch(() => {
        if (current) setSignupConfig({ turnstile_enabled: false, turnstile_site_key: null });
      });
    return () => { current = false; };
  }, []);

  async function loadAddress() {
    const result: Address = await signupRequest("/address");
    setAddress(result);
    setPrefix(result.suggested_prefix ?? "");
    setStep("active");
  }

  async function updateAddress(reserve: boolean) {
    setBusy(true);
    setError("");
    try {
      if (reserve) {
        setAddress(await signupRequest("/address", { prefix }));
      } else {
        await loadAddress();
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível consultar seu endereço.");
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      if (step === "start") {
        if (signupConfig?.turnstile_enabled && !turnstileToken) {
          throw new Error("Conclua a verificação de segurança antes de continuar.");
        }
        const result = await signupRequest("", {
          photographer_name: name,
          email,
          adult_attested: adultAttested,
          anti_bot_proof: signupConfig?.turnstile_enabled ? turnstileToken : "",
        });
        setTurnstileToken("");
        setRequestId(result.request_id); setStep("email");
      } else if (step === "email") {
        await signupRequest("/verify-email", { request_id: requestId, code: otp });
        setOtp("");
        setSetup(await signupRequest("/setup")); setStep("setup");
      } else if (step === "setup") {
        await signupRequest("/complete", { password });
        setPassword(""); setSetup(null); setRequestId(""); setStep("active");
        await loadAddress();
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível continuar.");
      if (step === "start" && signupConfig?.turnstile_enabled) {
        setTurnstileToken("");
        setTurnstileReset((current) => current + 1);
      }
    }
    finally { setBusy(false); }
  }

  function restart() {
    setStep("start"); setOtp(""); setPassword(""); setSetup(null); setRequestId(""); setError("");
  }

  return <main className="admin-content" style={{ maxWidth: "38rem", margin: "0 auto" }}>
    <PageHeading eyebrow="Pick-your-Pic" title="Sua conta de fotógrafo" detail="Crie sua conta com nome, e-mail e senha. Você completa os dados operacionais quando decidir começar." />
    <SurfaceCard>
      {step === "active" ? <>
        <h2>Conta criada</h2>
        {address?.state === "ready" && address.public_url ? <Link href={address.public_url + "/admin"}>Entrar no painel</Link>
          : address?.state === "unselected" ? <form className="photographer-signup-form photographer-signup-address"
              onSubmit={(event) => { event.preventDefault(); void updateAddress(true); }}>
              <h3>Escolha o link do seu estúdio</h3>
              <label htmlFor="photographer-address-prefix">Nome para o link</label>
              <input id="photographer-address-prefix" required maxLength={63} value={prefix}
                pattern={"[A-Za-z0-9](?:[A-Za-z0-9\\-]{0,61}[A-Za-z0-9])?"}
                autoCapitalize="none" autoComplete="off" spellCheck={false}
                aria-describedby="photographer-address-help photographer-address-warning"
                onChange={(event) => setPrefix(event.target.value)} />
              <small id="photographer-address-help">Use letras sem acento, números e hífens. Comece e termine com uma letra ou número.</small>
              <div className="photographer-signup-address-preview">
                <span>Prévia do link</span>
                <strong>{prefix.trim().toLowerCase() || "seu-estudio"}.{address.base_domain}</strong>
              </div>
              <div className="photographer-signup-address-warning" id="photographer-address-warning">
                <strong>Este endereço é definitivo</strong>
                <p>Seus clientes usarão este endereço para acessar seu espaço. Depois de ativado, ele não poderá ser alterado.</p>
              </div>
              <MarkinaButton type="submit" disabled={busy}>{busy ? "Ativando…" : "Ativar meu endereço"}</MarkinaButton>
            </form>
          : <>
              {address?.state === "reserved" && <p>Endereço {address.hostname} reservado. Aguarde a liberação para acessar o painel.</p>}
              <MarkinaButton type="button" disabled={busy} onClick={() => void updateAddress(false)}>Atualizar endereço</MarkinaButton>
            </>}
        {error && <p role="alert">{error}</p>}
      </> : <form className="photographer-signup-form" onSubmit={submit}>
        {step === "start" ? <><label>Nome do fotógrafo<input autoComplete="name" required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} /></label>
          <label>E-mail<input type="email" autoComplete="email" required maxLength={320} value={email} onChange={(event) => setEmail(event.target.value)} /></label>
          <label className="photographer-signup-attestation"><input type="checkbox" required checked={adultAttested} onChange={(event) => setAdultAttested(event.target.checked)} />Declaro que sou maior de 18 anos e estou criando uma conta de fotógrafo.</label>
          {signupConfig?.turnstile_enabled && signupConfig.turnstile_site_key ? <TurnstileWidget
            key={signupConfig.turnstile_site_key}
            siteKey={signupConfig.turnstile_site_key}
            resetSignal={turnstileReset}
            onToken={setTurnstileToken}
          /> : null}</> : null}
        {step === "email" ? <><h2>Verifique seu e-mail</h2><p>Se o cadastro puder prosseguir, você receberá um código no endereço informado.</p>
          <p>Se você já tem uma conta, entre ou recupere sua senha.</p>
          <label>Código recebido por e-mail<input required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={otp} onChange={(event) => setOtp(event.target.value)} /></label></> : null}
        {step === "setup" && setup ? <><h2>Crie sua senha</h2><p>{setup.photographer_name} · {setup.email}</p>
          <p>Depois de verificar o e-mail e criar a senha, você poderá explorar o painel. O autenticador é opcional e pode ser ativado em Configurações.</p>
          <label>Senha<input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} /></label></> : null}
        {error ? <p role="alert">{error}</p> : null}
        <MarkinaButton disabled={busy || signupConfig === null || (step === "start" && signupConfig.turnstile_enabled && !turnstileToken)}>{busy ? "Aguarde…" : step === "start" ? "Receber código" : step === "email" ? "Verificar e-mail" : "Criar minha conta"}</MarkinaButton>
        {step !== "start" ? <MarkinaButton variant="quiet" type="button" disabled={busy} onClick={restart}>Reiniciar cadastro</MarkinaButton> : null}
      </form>}
      <p><MarkinaButton type="button" disabled={busy} onClick={() => void updateAddress(false)}>Continuar com uma conta criada</MarkinaButton></p>
      <PortalLogin />
    </SurfaceCard>
  </main>;
}
