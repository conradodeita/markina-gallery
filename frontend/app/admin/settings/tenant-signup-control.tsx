"use client";

import { type FormEvent, useEffect, useState } from "react";

import { MarkinaButton, SystemState } from "../../ui-kit";
import { useConsoleAccess } from "../platform/use-console-access";

const endpoint = "/api/admin/platform/console/tenant-signup";
const blockers = {
  release: "A abertura ainda depende da liberação operacional.",
  canonical_host: "O endereço público do cadastro precisa ser configurado.",
  turnstile: "A proteção contra cadastros automatizados precisa ser configurada.",
  email_delivery: "O envio de códigos por e-mail precisa ser configurado.",
  retention: "A limpeza periódica dos cadastros pendentes precisa ser ativada.",
  recovery: "A recuperação de senha por e-mail precisa ser configurada.",
  owner_hostname: "Vincule e valide o endereço público da conta do proprietário antes de abrir o cadastro.",
} as const;

type SignupSetting = {
  enabled: boolean;
  accepting_signups: boolean;
  blocker: keyof typeof blockers | null;
};

async function readSetting(response: Response): Promise<SignupSetting> {
  if (!response.ok) throw new Error("Configuração indisponível.");
  const value = await response.json() as SignupSetting;
  if (typeof value?.enabled !== "boolean" || typeof value.accepting_signups !== "boolean"
    || (value.blocker !== null && (typeof value.blocker !== "string" || !Object.hasOwn(blockers, value.blocker)))
    || value.accepting_signups !== (value.enabled && value.blocker === null)) {
    throw new Error("Resposta inválida.");
  }
  return value;
}

export function TenantSignupControl() {
  const { access, revalidating } = useConsoleAccess();
  return access === true ? <TenantSignupForm revalidating={revalidating} /> : null;
}

function TenantSignupForm({ revalidating }: { revalidating: boolean }) {
  const [setting, setSetting] = useState<SignupSetting | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [loadError, setLoadError] = useState(false);
  const [denied, setDenied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ message: string; error: boolean } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void fetch(endpoint, {
      credentials: "same-origin", cache: "no-store", signal: controller.signal,
    }).then(async (response) => {
      if (response.status === 401 || response.status === 403) {
        if (!controller.signal.aborted) setDenied(true);
        return;
      }
      const saved = await readSetting(response);
      if (!controller.signal.aborted) {
        setSetting(saved);
        setEnabled(saved.enabled);
      }
    }).catch(() => {
      if (!controller.signal.aborted) setLoadError(true);
    });
    return () => controller.abort();
  }, [attempt]);

  const dirty = setting !== null && enabled !== setting.enabled;
  const maySave = dirty && !busy && !revalidating && (!enabled || setting?.blocker === null);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!maySave || !password || !/^[0-9]{6}$/.test(code)) return;

    const body = JSON.stringify({ enabled, current_password: password, totp_code: code });
    setPassword("");
    setCode("");
    setBusy(true);
    setResult(null);
    try {
      const response = await fetch(endpoint, {
        method: "PUT", credentials: "same-origin", cache: "no-store",
        headers: { "Content-Type": "application/json" }, body,
      });
      if (response.status === 403) {
        setResult({ error: true, message: "Confira sua senha e use um código novo do autenticador." });
        return;
      }
      if (response.status === 409) {
        setResult({ error: true, message: "A preparação do cadastro público ainda está incompleta." });
        return;
      }
      const saved = await readSetting(response);
      if (saved.enabled !== enabled) throw new Error("O estado salvo é diferente do solicitado.");
      setSetting(saved);
      setEnabled(saved.enabled);
      setResult({ error: false, message: "Configuração de cadastro salva." });
    } catch {
      setResult({ error: true, message: "Não foi possível confirmar a gravação. Reabra a página para consultar o estado atual." });
    } finally {
      setBusy(false);
    }
  }

  if (denied) return null;
  if (!setting) {
    return <div className="gallery-folder-workspace">
      <SystemState
        tone={loadError ? "error" : "loading"}
        title={loadError ? "Cadastro de tenants indisponível" : "Consultando cadastro de tenants"}
        detail={loadError ? "Não foi possível consultar a configuração da plataforma." : "Consultando a configuração da plataforma."}
      />
      {loadError ? <MarkinaButton type="button" onClick={() => {
        setLoadError(false);
        setAttempt((value) => value + 1);
      }}>Tentar novamente</MarkinaButton> : null}
    </div>;
  }

  return <form className="gallery-settings-form gallery-folder-workspace" onSubmit={save}>
    <h3>Cadastro de tenants</h3>
    <label className="gallery-toggle">
      <input
        type="checkbox"
        checked={enabled}
        disabled={busy || revalidating || (!setting.enabled && setting.blocker !== null)}
        onChange={(event) => {
          setEnabled(event.target.checked);
          setPassword("");
          setCode("");
          setResult(null);
        }}
      />
      Permitir cadastro de novos tenants
    </label>
    <div aria-live="polite">
      <p>{setting.accepting_signups ? "Cadastro público aberto." : "Cadastro público fechado."}</p>
      {setting.blocker ? <p>{blockers[setting.blocker]}</p> : null}
    </div>
    {dirty ? <>
      <label>Senha atual
        <input type="password" autoComplete="current-password" required maxLength={128}
          value={password} disabled={busy} onChange={(event) => setPassword(event.target.value)} />
      </label>
      <label>Código do autenticador
        <input inputMode="numeric" autoComplete="one-time-code" required pattern="[0-9]{6}" maxLength={6}
          value={code} disabled={busy} onChange={(event) => setCode(event.target.value)} />
      </label>
      <MarkinaButton disabled={!maySave}>{busy ? "Salvando…" : "Salvar cadastro de tenants"}</MarkinaButton>
    </> : null}
    {result ? <p role={result.error ? "alert" : "status"}>{result.message}</p> : null}
  </form>;
}
