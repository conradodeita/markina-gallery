import { MarkinaButton } from "../../ui-kit";
import { CreditPackageIcon, type CreditPackageBenefit } from "./credit-package-presentation";
import styles from "./credits.module.css";

export type CreditPackageOffer = {
  name: string;
  description: string | null;
  benefits?: CreditPackageBenefit[];
  badge_label?: string | null;
  purchase_button_label?: string | null;
  credit_quantity: number;
  price_cents: number | null;
  currency_code: string | null;
};

export function formatPackagePrice(priceCents: number | null, currencyCode: string | null): string {
  if (priceCents === null || !currencyCode) return "Preço não configurado";
  try {
    return new Intl.NumberFormat("pt-BR", {
      style: "currency",
      currency: currencyCode,
    }).format(priceCents / 100);
  } catch {
    return `${priceCents} centavos · ${currencyCode}`;
  }
}

type CreditPackageCardProps = {
  offer: CreditPackageOffer;
  onPurchase?: (trigger: HTMLButtonElement) => void;
  accountBlocked?: boolean;
  preparing?: boolean;
  purchasePending?: boolean;
  selected?: boolean;
};

export function CreditPackageCard({
  offer, onPurchase, accountBlocked = false, preparing = false, purchasePending = false, selected = false,
}: CreditPackageCardProps) {
  const preview = !onPurchase;
  const unavailable = !preview && (accountBlocked || offer.currency_code !== "BRL" || offer.price_cents === null);
  const actionLabel = unavailable
    ? offer.currency_code !== "BRL" ? "Moeda indisponível para compra" : "Compra indisponível"
    : offer.purchase_button_label || "Comprar pacote";

  return (
    <article className={styles.catalogPackage} data-featured={Boolean(offer.badge_label)}
      data-unavailable={unavailable} data-selected={selected} data-preview={preview}>
      {offer.badge_label ? <span className={styles.catalogBadge}>{offer.badge_label}</span> : null}
      <h3>{preview ? offer.name.trim() || "Nome do pacote" : offer.name}</h3>
      <strong className={styles.catalogPrice}>{formatPackagePrice(offer.price_cents, offer.currency_code)}</strong>
      <div className={styles.catalogQuantity}>
        <CreditPackageIcon icon="credits" />
        {preview && (!Number.isSafeInteger(offer.credit_quantity) || offer.credit_quantity < 1)
          ? <span>Quantidade de créditos</span>
          : <span><strong>{new Intl.NumberFormat("pt-BR").format(offer.credit_quantity)}</strong> créditos</span>}
      </div>
      {offer.description ? <p className={styles.catalogDescription}>{offer.description}</p> : null}
      {offer.benefits?.length ? (
        <ul className={styles.catalogBenefits}>
          {offer.benefits.map((benefit, index) => (
            <li key={index}>
              <span className={styles.benefitIcon}><CreditPackageIcon icon={benefit.icon} /></span>
              <span>{benefit.label}</span>
            </li>
          ))}
        </ul>
      ) : null}
      <MarkinaButton type="button" variant={offer.badge_label ? "primary" : "secondary"}
        className={styles.catalogAction} aria-haspopup={preview ? undefined : "dialog"}
        aria-disabled={preview || undefined} tabIndex={preview ? -1 : undefined}
        disabled={purchasePending || unavailable}
        onClick={onPurchase ? (event) => onPurchase(event.currentTarget) : undefined}>
        {preparing ? "Preparando checkout…" : actionLabel}
      </MarkinaButton>
    </article>
  );
}
