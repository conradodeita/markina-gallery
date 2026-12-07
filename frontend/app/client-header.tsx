import Link from "next/link";
import { AuthenticatedIdentity } from "./authenticated-identity";
import { BrandLogo } from "./brand-logo";
import { ClientIcon } from "./client-icon";
import { LogoutButton, PushControl } from "./push-control";
import { ThemeControl } from "./theme-control";
import styles from "./client-header.module.css";

export function ClientHeader() {
  return <header className={`client-topbar ${styles.header}`}>
    <Link href="/library" prefetch aria-label="Minhas galerias" className={`client-brand ${styles.brand}`}><BrandLogo /></Link>
    <div className={styles.actions}>
      <ThemeControl quickIcons={{ light: <ClientIcon name="light" />, dark: <ClientIcon name="dark" /> }} />
      <details className={styles.profile}>
        <summary className={styles.profileButton} aria-label="Perfil" title="Perfil"><ClientIcon name="profile" /></summary>
        <div className={styles.profilePanel}><AuthenticatedIdentity fallback="Identificação indisponível." /></div>
      </details>
      <PushControl iconOnly />
      <LogoutButton iconOnly />
    </div>
  </header>;
}
