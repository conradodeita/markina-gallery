"use client";

import { type FormEvent, useEffect, useState } from "react";
import { MarkinaButton, SystemState } from "../../ui-kit";

type PhotoOptions = { facial_library_enabled: boolean; facial_camera_enabled: boolean };
const endpoint = "/api/admin/settings/facial-photo-options";

function parseOptions(value: PhotoOptions): PhotoOptions {
  if (typeof value?.facial_library_enabled !== "boolean" || typeof value?.facial_camera_enabled !== "boolean") {
    throw new Error("Preferências indisponíveis.");
  }
  return { facial_library_enabled: value.facial_library_enabled, facial_camera_enabled: value.facial_camera_enabled };
}

export function FeaturesPanel() {
  const [options, setOptions] = useState<PhotoOptions | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [loadError, setLoadError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [saveError, setSaveError] = useState(false);

  useEffect(() => {
    let active = true;
    fetch(endpoint, { credentials: "same-origin", cache: "no-store" }).then(async (response) => {
      if (!response.ok) throw new Error("Preferências indisponíveis.");
      const value = parseOptions(await response.json());
      if (active) setOptions(value);
    }).catch(() => { if (active) setLoadError(true); });
    return () => { active = false; };
  }, [attempt]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!options || busy) return;
    setBusy(true);
    setMessage("");
    setSaveError(false);
    try {
      const response = await fetch(endpoint, { method: "PUT", credentials: "same-origin",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(options) });
      if (!response.ok) throw new Error("Gravação indisponível.");
      setOptions(parseOptions(await response.json()));
      setMessage("Funcionalidades salvas.");
    } catch {
      setSaveError(true);
      setMessage("Não foi possível confirmar a gravação. Tente novamente.");
    } finally { setBusy(false); }
  }

  if (!options) return <div>
    <SystemState tone={loadError ? "error" : "loading"} title={loadError ? "Funcionalidades indisponíveis" : "Carregando funcionalidades"}
      detail={loadError ? "Não foi possível consultar suas preferências." : "Consultando as opções das suas galerias."} />
    {loadError ? <MarkinaButton type="button" onClick={() => { setLoadError(false); setAttempt((value) => value + 1); }}>Tentar novamente</MarkinaButton> : null}
  </div>;

  return <form className="gallery-settings-form" onSubmit={save}>
    <h3>Busca facial</h3>
    <p>Escolha como seus clientes podem enviar uma foto para procurar outras fotos nas suas galerias.</p>
    <label className="gallery-toggle"><input type="checkbox" role="switch" checked={options.facial_library_enabled} disabled={busy}
      onChange={(event) => { setOptions({ ...options, facial_library_enabled: event.target.checked }); setMessage(""); }} /> Escolher foto do dispositivo</label>
    <label className="gallery-toggle"><input type="checkbox" role="switch" checked={options.facial_camera_enabled} disabled={busy}
      onChange={(event) => { setOptions({ ...options, facial_camera_enabled: event.target.checked }); setMessage(""); }} /> Tirar foto com a câmera</label>
    <p>A busca ao clicar em um rosto continua disponível. Alterar estas opções preserva as buscas já iniciadas.</p>
    <MarkinaButton disabled={busy}>{busy ? "Salvando…" : "Salvar funcionalidades"}</MarkinaButton>
    {message ? <p role={saveError ? "alert" : "status"}>{message}</p> : null}
  </form>;
}
