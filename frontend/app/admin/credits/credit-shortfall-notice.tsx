import { MarkinaLink } from "../../ui-kit";

export function CreditShortfallNotice({ owner = false, generic = false }: { owner?: boolean; generic?: boolean }) {
  return <div className="mk-state mk-state--error" role="alert">
    <strong>Saldo insuficiente para novos uploads</strong>
    <p><MarkinaLink href={owner ? "/admin/credits#owner-credit-operations" : generic ? "/admin/credits" : "/admin/credits#credit-packages"} variant="quiet">
      {owner ? "Conceder créditos à sua carteira →" : generic ? "Ver opções de crédito →" : "Adquira um pacote →"}
    </MarkinaLink></p>
  </div>;
}
