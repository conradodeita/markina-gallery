"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { AdminSessionToolbar } from "../admin-session-toolbar";
import { PRODUCT_NAME } from "../product-brand";
import { ThemeControl } from "../theme-control";
import { MarkinaLink } from "../ui-kit";
import { AdminNavigation } from "./admin-navigation";
import { OnboardingGateNotice } from "./onboarding-gate-notice";
import { OverviewIcon } from "./overview-icon";
import styles from "./overview.module.css";
import { TenantAddressNotice } from "./tenant-address-notice";

type ShellContext = "photographer" | "owner" | "credits" | "monitor";

export function OverviewShell({ children, context = "photographer" }: { children: ReactNode; context?: ShellContext }) {
  const [navigationOpen, setNavigationOpen] = useState(false);
  const owner = context === "owner";
  const monitor = context === "monitor";
  const photographer = context === "photographer";
  const subtitle = monitor ? "Monitor técnico" : owner ? "Central do proprietário" : photographer ? "Central do fotógrafo" : "Área administrativa";
  const accountLabel = monitor ? "Operador técnico" : owner ? "Proprietário" : photographer ? "Fotógrafo" : "Conta autenticada";

  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#overview-content">Ir para o conteúdo</a>
      <aside className={styles.sidebar}>
        <div className={styles.sidebarHeading}>
          <Link className={styles.brand} href={owner ? "/admin/platform" : "/admin"}>
            <span className={styles.brandMark}><OverviewIcon name="photo_camera" /></span>
            <span><strong>{PRODUCT_NAME}</strong><small>{subtitle}</small></span>
          </Link>
          <button type="button" className={styles.menuButton} aria-label="Menu administrativo" aria-expanded={navigationOpen} aria-controls="overview-navigation" onClick={() => setNavigationOpen(!navigationOpen)}>
            <OverviewIcon name="menu" />
          </button>
        </div>
        <div id="overview-navigation" className={styles.navigation} data-open={navigationOpen}>
          <AdminNavigation withOverviewIcons />
        </div>
        <div className={styles.sidebarFooter}>
          <div className={styles.sidebarAvatar}><OverviewIcon name="person" /></div>
          <div><strong>{accountLabel}</strong><small>Sessão ativa</small></div>
        </div>
      </aside>
      <div className={styles.workspace}>
        <header className={styles.topbar} data-photographer-topbar={photographer ? true : undefined}>
          {owner ? <Link className={styles.searchLink} href="#platform-directory">
            <OverviewIcon name="search" />Consultar fotógrafos
          </Link> : photographer ? <Link className={styles.searchLink} href="/admin/galleries#gallery-search">
            <OverviewIcon name="search" />Buscar galerias, eventos e clientes
          </Link> : monitor ? <span className={styles.searchLink}><OverviewIcon name="monitoring" />Monitor do sistema</span>
            : <span className={styles.searchLink}><OverviewIcon name="account_balance_wallet" />Créditos e carteiras</span>}
          <div className={styles.topbarActions}>
            <ThemeControl quickIcons={{ light: <OverviewIcon name="light_mode" />, dark: <OverviewIcon name="dark_mode" /> }} />
            {owner ? <MarkinaLink href="/admin/credits" className={styles.headerCreate}>
              <OverviewIcon name="account_balance_wallet" /> Administrar créditos
            </MarkinaLink> : photographer ? <MarkinaLink href="/admin/galleries/new" className={styles.headerCreate}>
              <OverviewIcon name="add" /> Nova galeria
            </MarkinaLink> : null}
            <details className={styles.account}>
              <summary aria-label="Opções da conta"><OverviewIcon name="person" /></summary>
              <div className={styles.accountContent}>
                <AdminSessionToolbar />
                <ThemeControl allowPalette={photographer} />
              </div>
            </details>
          </div>
        </header>
        <OnboardingGateNotice />
        <main id="overview-content" className={styles.content} tabIndex={-1}>
          <TenantAddressNotice />
          {children}
        </main>
      </div>
    </div>
  );
}
