import { useId } from "react";

import { MarkinaButton } from "../../ui-kit";
import styles from "./credits.module.css";

const creditIcons = {
  check: { label: "Confirmação", path: "m5 12 4 4L19 6" },
  camera: { label: "Câmera", path: "M4 6h4l2-2h4l2 2h4a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Zm12 7a4 4 0 1 0-8 0 4 4 0 0 0 8 0Z" },
  gallery: { label: "Galeria", path: "M3 3h18v18H3zM3 17l5-5 3 3 4-4 6 6M9 8h.01" },
  album: { label: "Álbum", path: "M5 19V5a2 2 0 0 1 2-2h12v18H7a2 2 0 0 1 0-4h12M9 7h6" },
  clients: { label: "Clientes", path: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-4m-5-7a5 5 0 1 0-10 0 5 5 0 0 0 10 0Zm3-4a4 4 0 0 1 0 8" },
  download: { label: "Download", path: "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5" },
  shield: { label: "Escudo", path: "M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z" },
  star: { label: "Estrela", path: "m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9L12 3Z" },
  people: { label: "Grupo de pessoas", path: "M15 9a3 3 0 1 0-6 0 3 3 0 0 0 6 0Zm-8 12v-2a4 4 0 0 1 4-4h2a4 4 0 0 1 4 4v2M5 5a2.5 2.5 0 1 0 1 4.8M19 5a2.5 2.5 0 1 1-1 4.8M2 18v-2a3 3 0 0 1 3-3m17 5v-2a3 3 0 0 0-3-3" },
  cash: { label: "Dinheiro", path: "M2 6h20v12H2zM15 12a3 3 0 1 0-6 0 3 3 0 0 0 6 0ZM5.5 12h.01m13 0h.01" },
  credit_card: { label: "Cartão", path: "M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM2 10h20M6 15h4m4 0h3" },
  pix: { label: "Pix", path: "m3 11 7.6-7.6a2 2 0 0 1 2.8 0L21 11a1.4 1.4 0 0 1 0 2l-7.6 7.6a2 2 0 0 1-2.8 0L3 13a1.4 1.4 0 0 1 0-2Zm2-2h3l3.4 3.4a.85.85 0 0 0 1.2 0L16 9h3M5 15h3l2-2m4 0 2 2h3" },
  boleto: { label: "Boleto", path: "M4 4h16v16H4zM7 8v8m3-8v8m2-8v8m3-8v8m2-8v8" },
  lock: { label: "Galeria privada", path: "M6 10h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2Zm2 0V7a4 4 0 0 1 8 0v3m-4 5v2" },
  school: { label: "Escola", path: "M2 10 12 3l10 7M4 9v12h16V9M2 21h20M9 21v-6h6v6m-2-11a1 1 0 1 0-2 0 1 1 0 0 0 2 0Z" },
  running: { label: "Corrida", path: "M17 4a2 2 0 1 0-4 0 2 2 0 0 0 4 0ZM6 10l4-2 3 1 3 4 4-1m-7-3-3 6 5 2 1 4M4 20l4-1 2-4" },
  graduation: { label: "Formatura", path: "m2 9 10-5 10 5-10 5L2 9Zm4 2v5c3.3 3 8.7 3 12 0v-5m4-2v7" },
  face_search: { label: "Busca facial", path: "M3 8V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v3m0 8v3a2 2 0 0 1-2 2h-3m-8 0H5a2 2 0 0 1-2-2v-3m5-6h.01m8 0h.01M9 15c1.5 1.5 4.5 1.5 6 0" },
  whatsapp: { label: "WhatsApp", path: "M21 11.5A9 9 0 0 1 8 19.6l-4.6 1L4.5 16A9 9 0 1 1 21 11.5ZM9 7.5c-1.8 1.1-.8 3.9 1.2 5.9 2 2 4.8 3 5.9 1.2l.6-1-2.6-1.3-1.1 1.1c-1.3-.6-2.1-1.5-2.7-2.7l1.1-1.1L10 7l-1 .5Z" },
  trophy: { label: "Troféu", path: "M7 3h10v6a5 5 0 0 1-10 0V3Zm0 2H3v2a4 4 0 0 0 4 4m10-6h4v2a4 4 0 0 1-4 4m-5 3v6m-4 0h8" },
  calendar: { label: "Calendário", path: "M4 5h16a1 1 0 0 1 1 1v14H3V6a1 1 0 0 1 1-1Zm3-2v4m10-4v4M3 10h18m-13 4h.01m4 0h.01m4 0h.01m-8 3h.01m4 0h.01" },
  video: { label: "Vídeo", path: "M4 6h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Zm12 4 6-3v10l-6-3" },
  cloud: { label: "Nuvem", path: "M6.5 18a4.5 4.5 0 1 1 1-8.9 5.5 5.5 0 0 1 10.6 1.4 3.8 3.8 0 1 1 .1 7.5H6.5Z" },
  gift: { label: "Presente", path: "M3 8h18v4H3zM5 12v9h14v-9M12 8v13m0-13H8.5A2.5 2.5 0 1 1 11 5.5L12 8Zm0 0h3.5A2.5 2.5 0 1 0 13 5.5L12 8Z" },
} as const;

type BenefitIcon = keyof typeof creditIcons;
export type CreditPackageBenefit = { label: string; icon?: BenefitIcon | null };

const iconOptions: { value: BenefitIcon | null; label: string }[] = [
  { value: null, label: "Padrão" },
  ...(Object.keys(creditIcons) as BenefitIcon[]).map((value) => ({ value, label: creditIcons[value].label })),
];
const creditSparkle = "M12 2 14.6 9.4 22 12l-7.4 2.6L12 22l-2.6-7.4L2 12l7.4-2.6L12 2Z";

export function CreditPackageIcon({ icon }: { icon?: BenefitIcon | "credits" | null }) {
  const path = icon === "credits" ? creditSparkle : (creditIcons[icon ?? "check"] ?? creditIcons.check).path;
  return (
    <svg aria-hidden="true" focusable="false" width="18" height="18" viewBox="0 0 24 24"
      fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
      <path d={path} />
    </svg>
  );
}

function BenefitIconPicker({ label, icon, onSelect }: {
  label: string;
  icon: CreditPackageBenefit["icon"];
  onSelect: (icon: BenefitIcon | null) => void;
}) {
  const groupName = useId();
  const selected = iconOptions.find((option) => option.value === icon) ?? iconOptions[0];

  return (
    <details className={styles.benefitIconPicker}>
      <summary className={styles.benefitIconSummary}>
        <span>{label}</span>
        <span className={styles.benefitIconSelected}>
          <span className={styles.benefitIcon}><CreditPackageIcon icon={selected.value} /></span>
          {selected.label}
        </span>
      </summary>
      <div className={styles.benefitIconGrid} role="radiogroup" aria-label={label}>
        {iconOptions.map((option) => (
          <label className={styles.benefitIconOption} key={option.value ?? "default"}>
            <input type="radio" name={groupName} checked={option.value === selected.value}
              onChange={() => onSelect(option.value)} />
            <span className={styles.benefitIconTile}>
              <CreditPackageIcon icon={option.value} />
              <span>{option.label}</span>
            </span>
          </label>
        ))}
      </div>
    </details>
  );
}

export function CreditPackageBenefitFields({ benefits, onChange, disabled }: {
  benefits: CreditPackageBenefit[];
  onChange(benefits: CreditPackageBenefit[]): void;
  disabled: boolean;
}) {
  function update(index: number, benefit: CreditPackageBenefit) {
    onChange(benefits.map((current, position) => position === index ? benefit : current));
  }

  return (
    <fieldset className={styles.benefitFields} disabled={disabled}>
      <legend>Benefícios do pacote</legend>
      {benefits.map((benefit, index) => (
        <div className={styles.benefitEditorRow} key={index}>
          <label>Benefício {index + 1}
            <input maxLength={120} value={benefit.label}
              onChange={(event) => update(index, { ...benefit, label: event.target.value })} />
          </label>
          <MarkinaButton type="button" variant="quiet" aria-label={`Remover benefício ${index + 1}`}
            onClick={() => onChange(benefits.filter((_, position) => position !== index))}>Remover</MarkinaButton>
          <BenefitIconPicker label={`Ícone do benefício ${index + 1}`} icon={benefit.icon}
            onSelect={(icon) => update(index, { ...benefit, icon })} />
        </div>
      ))}
      {benefits.length < 6 ? <MarkinaButton type="button" variant="secondary"
        onClick={() => onChange([...benefits, { label: "", icon: null }])}>Adicionar benefício</MarkinaButton> : null}
    </fieldset>
  );
}
