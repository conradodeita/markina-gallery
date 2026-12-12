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
} as const;

type BenefitIcon = keyof typeof creditIcons;
export type CreditPackageBenefit = { label: string; icon?: BenefitIcon | null };

const iconOptions = Object.keys(creditIcons) as BenefitIcon[];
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
          <label>Ícone do benefício {index + 1}
            <span className={styles.benefitIconPicker}>
              <span className={styles.benefitIcon}><CreditPackageIcon icon={benefit.icon} /></span>
              <select value={benefit.icon ?? ""}
                onChange={(event) => update(index, { ...benefit, icon: (event.target.value || null) as BenefitIcon | null })}>
                <option value="">Padrão</option>
                {iconOptions.map((icon) => <option key={icon} value={icon}>{creditIcons[icon].label}</option>)}
              </select>
            </span>
          </label>
          <MarkinaButton type="button" variant="quiet" aria-label={`Remover benefício ${index + 1}`}
            onClick={() => onChange(benefits.filter((_, position) => position !== index))}>Remover</MarkinaButton>
        </div>
      ))}
      {benefits.length < 6 ? <MarkinaButton type="button" variant="secondary"
        onClick={() => onChange([...benefits, { label: "", icon: null }])}>Adicionar benefício</MarkinaButton> : null}
    </fieldset>
  );
}
