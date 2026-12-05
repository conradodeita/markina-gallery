"use client";
import Link from "next/link";
import { useMonitorPermissions } from "./use-permissions";
import { OverviewIcon } from "../overview-icon";

export function MonitorLink({ withOverviewIcon = false }: { withOverviewIcon?: boolean }) {
  const { permissions } = useMonitorPermissions();
  if (!permissions || !Object.values(permissions).some(Boolean)) return null;
  return <Link href="/admin/system-monitor">{withOverviewIcon && <OverviewIcon name="monitoring" />}Monitor do sistema</Link>;
}
