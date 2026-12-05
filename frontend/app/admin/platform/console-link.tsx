"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useConsoleAccess } from "./use-console-access";
import { OverviewIcon } from "../overview-icon";

export function ConsoleLink({ withOverviewIcon = false }: { withOverviewIcon?: boolean }) {
  const { access, revalidating } = useConsoleAccess();
  const pathname = usePathname();
  return access === true && !revalidating ? <Link href="/admin/platform" aria-current={pathname.startsWith("/admin/platform") ? "page" : undefined}>{withOverviewIcon && <OverviewIcon name="dashboard" />}Plataforma</Link> : null;
}
