"use client";

import { useState } from "react";

import { APPEARANCE_PALETTES, isAppearancePalette, type AppearancePalette, type ThemeMode } from "../../theme";
import { CreditPackageCard, type CreditPackageOffer } from "./credit-package-card";
import styles from "./credits.module.css";

export function CreditPackagePreview({ offer, active }: { offer: CreditPackageOffer; active: boolean }) {
  const [palette, setPalette] = useState<AppearancePalette>("neutral");
  const [mode, setMode] = useState<ThemeMode>("light");

  return (
    <section className={styles.packagePreview} aria-labelledby="credit-package-preview-title">
      <h4 id="credit-package-preview-title">Prévia do pacote</h4>
      <div className={styles.formGrid}>
        <label>Paleta da prévia
          <select value={palette} onChange={(event) => {
            const value = event.target.value;
            if (isAppearancePalette(value)) setPalette(value);
          }}>
            {APPEARANCE_PALETTES.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
          </select>
        </label>
        <label>Modo da prévia
          <select value={mode} onChange={(event) => setMode(event.target.value === "dark" ? "dark" : "light")}>
            <option value="light">Claro</option>
            <option value="dark">Escuro</option>
          </select>
        </label>
      </div>
      {!active ? <p>Pacote inativo · oculto do catálogo</p> : null}
      <div className={styles.packagePreviewCanvas} data-appearance-preview data-appearance-palette={palette} data-theme={mode}>
        <CreditPackageCard offer={offer} />
      </div>
    </section>
  );
}
