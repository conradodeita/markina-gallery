"use client";

import { useEffect, useRef, useState, useSyncExternalStore, type CSSProperties, type ReactNode } from "react";
import {
  APPEARANCE_PALETTES,
  THEME_EVENT,
  THEME_KEY,
  applyAppearancePalette,
  applyTheme,
  isAppearancePalette,
  readAppearancePalette,
  readTheme,
  readThemePreference,
  type AppearancePalette,
  type ThemeMode,
} from "./theme";

function subscribe(onChange: () => void) {
  const update = () => { applyTheme(readThemePreference()); onChange(); };
  const storage = (event: StorageEvent) => {
    if (event.key !== THEME_KEY && event.key !== null) return;
    if (event.key === THEME_KEY || event.key === null) delete document.documentElement.dataset.themePreference;
    update();
  };
  update();
  window.addEventListener(THEME_EVENT, update);
  window.addEventListener("storage", storage);
  return () => {
    window.removeEventListener(THEME_EVENT, update);
    window.removeEventListener("storage", storage);
  };
}

function subscribePalette(onChange: () => void) {
  window.addEventListener(THEME_EVENT, onChange);
  return () => window.removeEventListener(THEME_EVENT, onChange);
}

export function ThemeControl({
  quickIcons,
  allowPalette = false,
}: {
  quickIcons?: { light: ReactNode; dark: ReactNode };
  allowPalette?: boolean;
}) {
  const mode = useSyncExternalStore(subscribe, readTheme, () => "light");
  const currentPalette = useSyncExternalStore<AppearancePalette>(subscribePalette, readAppearancePalette, () => "neutral");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [selectedPalette, setSelectedPalette] = useState<AppearancePalette>(currentPalette);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (dialogOpen && !dialog.open) dialog.showModal();
    else if (!dialogOpen && dialog.open) dialog.close();
  }, [dialogOpen]);

  useEffect(() => {
    if (!dialogOpen || !allowPalette) return;
    const controller = new AbortController();
    void fetch("/api/admin/branding", {
      credentials: "same-origin",
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Não foi possível carregar a paleta atual.");
        return response.json();
      })
      .then((branding) => {
        if (controller.signal.aborted) return;
        const palette = isAppearancePalette(branding?.appearance_palette) ? branding.appearance_palette : "neutral";
        setSelectedPalette(palette);
        applyAppearancePalette(palette);
        window.dispatchEvent(new Event(THEME_EVENT));
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Não foi possível carregar a paleta atual. Tente novamente.");
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [dialogOpen, allowPalette]);

  function chooseMode(value: ThemeMode) {
    applyTheme(value);
    try { localStorage.setItem(THEME_KEY, value); } catch { /* O modo continua aplicado nesta página. */ }
    window.dispatchEvent(new Event(THEME_EVENT));
  }

  function openPalettePicker() {
    setSelectedPalette(currentPalette);
    setLoading(true);
    setError(null);
    setDialogOpen(true);
  }

  function closePalettePicker() {
    setSelectedPalette(currentPalette);
    setLoading(false);
    setError(null);
    setDialogOpen(false);
  }

  async function savePalette() {
    setSaving(true);
    setError(null);
    try {
      const response = await fetch("/api/admin/branding/appearance", {
        method: "PATCH",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ appearance_palette: selectedPalette }),
      });
      if (!response.ok) throw new Error("A paleta não foi salva.");
      const result = await response.json();
      if (!isAppearancePalette(result?.appearance_palette)) throw new Error("A resposta do servidor não confirmou uma paleta válida.");
      applyAppearancePalette(result.appearance_palette);
      window.dispatchEvent(new Event(THEME_EVENT));
      setDialogOpen(false);
    } catch {
      setError("Não foi possível salvar. Sua paleta atual continua ativa; tente novamente.");
    } finally {
      setSaving(false);
    }
  }

  const modeButtons = (
    <div className={`theme-quick-control${quickIcons ? "" : " theme-quick-control--toolbar"}`} role="group" aria-label="Modo de aparência">
      <button type="button" aria-label="Claro" aria-pressed={mode === "light"} onClick={() => chooseMode("light")}>
        {quickIcons?.light ?? <span aria-hidden="true">☼</span>}<span className={quickIcons ? "sr-only" : "theme-mode-label"}>Claro</span>
      </button>
      <button type="button" aria-label="Escuro" aria-pressed={mode === "dark"} onClick={() => chooseMode("dark")}>
        {quickIcons?.dark ?? <span aria-hidden="true">◐</span>}<span className={quickIcons ? "sr-only" : "theme-mode-label"}>Escuro</span>
      </button>
    </div>
  );

  return (
    <div className="theme-control">
      {allowPalette && !quickIcons ? (
        <button className="theme-palette-trigger" type="button" onClick={openPalettePicker}>
          <span aria-hidden="true">◐</span><span>Aparência</span>
        </button>
      ) : modeButtons}
      {allowPalette && !quickIcons ? (
        <dialog
          ref={dialogRef}
          className="palette-picker-dialog"
          aria-labelledby="palette-picker-title"
          aria-describedby="palette-picker-description"
          aria-modal="true"
          onCancel={() => setDialogOpen(false)}
          onClose={() => setDialogOpen(false)}
          onClick={(event) => { if (event.target === dialogRef.current) setDialogOpen(false); }}
        >
          <div className="palette-picker">
            <header className="palette-picker__header">
              <div>
                <p className="palette-picker__eyebrow">Identidade da sua marca</p>
                <h2 id="palette-picker-title">Escolha uma paleta</h2>
                <p id="palette-picker-description" className="palette-picker__description">A paleta será usada no seu painel e nas galerias. Seus clientes poderão alternar entre claro e escuro dentro desta identidade.</p>
              </div>
              <button type="button" className="palette-picker__close" aria-label="Fechar" onClick={closePalettePicker}>×</button>
            </header>
            <div className="palette-picker__grid" role="radiogroup" aria-label="Paletas de cores">
              {APPEARANCE_PALETTES.map((palette) => (
                <button
                  key={palette.id}
                  type="button"
                  role="radio"
                  aria-checked={selectedPalette === palette.id}
                  className="palette-card"
                  style={{
                    "--palette-swatch-1": palette.swatches[0],
                    "--palette-swatch-2": palette.swatches[1],
                    "--palette-swatch-3": palette.swatches[2],
                    "--palette-swatch-4": palette.swatches[3],
                    "--palette-swatch-5": palette.swatches[4],
                    "--palette-preview-action": palette.action,
                  } as CSSProperties}
                  disabled={loading || saving}
                  tabIndex={selectedPalette === palette.id ? 0 : -1}
                  onClick={() => setSelectedPalette(palette.id)}
                  onKeyDown={(event) => {
                    if (!["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp", "Home", "End"].includes(event.key)) return;
                    event.preventDefault();
                    const buttons = Array.from(event.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>("[role='radio']:not(:disabled)") ?? []);
                    const currentIndex = buttons.indexOf(event.currentTarget);
                    const nextIndex = event.key === "Home" ? 0
                      : event.key === "End" ? buttons.length - 1
                      : (currentIndex + (["ArrowRight", "ArrowDown"].includes(event.key) ? 1 : -1) + buttons.length) % buttons.length;
                    buttons[nextIndex]?.focus();
                    const nextPalette = APPEARANCE_PALETTES[nextIndex];
                    if (nextPalette) setSelectedPalette(nextPalette.id);
                  }}
                >
                  <span className="palette-card__sample" aria-hidden="true">
                    <span className="palette-card__sample-sidebar" />
                    <span className="palette-card__sample-content">
                      <span className="palette-card__sample-line" />
                      <span className="palette-card__sample-line palette-card__sample-line--short" />
                      <span className="palette-card__sample-button" />
                    </span>
                  </span>
                  <span className="palette-card__swatches" aria-hidden="true">
                    {palette.swatches.map((color) => <span key={color} style={{ backgroundColor: color }} />)}
                  </span>
                  <span className="palette-card__details">
                    <span className="palette-card__name">{palette.label}</span>
                    <span className="palette-card__description">{palette.description}</span>
                  </span>
                  {selectedPalette === palette.id
                    ? <span className="palette-card__selected">✓ Selecionada</span>
                    : <span className="palette-card__select-hint">Selecionar</span>}
                </button>
              ))}
            </div>
            {loading ? <p className="palette-picker__status" role="status">Carregando sua paleta atual…</p> : null}
            {error ? <p className="palette-picker__error" role="alert">{error}</p> : null}
            <footer className="palette-picker__footer">
              <p>Texto, botões e indicadores mantêm contraste reforçado em qualquer paleta.</p>
              <div>
                <button type="button" className="palette-picker__cancel" onClick={closePalettePicker} disabled={saving}>Cancelar</button>
                <button type="button" className="palette-picker__save" onClick={() => void savePalette()} disabled={loading || saving}>
                  {saving ? "Salvando…" : "Salvar paleta"}
                </button>
              </div>
            </footer>
          </div>
        </dialog>
      ) : null}
    </div>
  );
}
