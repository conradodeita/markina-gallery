"use client";

import { BrandLogo } from "../brand-logo";
import { OnboardingGateNotice } from "./onboarding-gate-notice";
import { TenantAddressNotice } from "./tenant-address-notice";
import Link from "next/link";
import { AdminNavigation } from "./admin-navigation";
import { usePathname } from "next/navigation";
import { OverviewShell } from "./overview-shell";
import { usesPhotographerShell } from "./photographer-shell-routes";

export function AdminShell({ children }: Readonly<{ children: React.ReactNode }>) {
  const pathname = usePathname();
  if (pathname === "/admin/platform") return <OverviewShell context="owner">{children}</OverviewShell>;
  if (pathname === "/admin/credits") return <OverviewShell context="credits">{children}</OverviewShell>;
  if (pathname === "/admin/system-monitor") return <OverviewShell context="monitor">{children}</OverviewShell>;
  if (usesPhotographerShell(pathname)) return <OverviewShell>{children}</OverviewShell>;

  return <div className="admin-frame"><header className="admin-topbar"><Link className="admin-brand" href="/admin"><BrandLogo /><small>Central do fotógrafo</small></Link><AdminNavigation /></header><OnboardingGateNotice /><main className="admin-content"><TenantAddressNotice />{children}</main></div>;
}
