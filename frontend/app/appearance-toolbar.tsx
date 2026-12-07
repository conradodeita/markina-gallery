"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";
import { usesPhotographerShell } from "./admin/photographer-shell-routes";
import { AdminSessionToolbar } from "./admin-session-toolbar";
import { ThemeControl } from "./theme-control";
import { applyAppearancePalette, isAppearancePalette, THEME_EVENT } from "./theme";

export function AppearanceToolbar({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const previousPathname = useRef<string | null>(null);
  const ownerArea = pathname === "/admin/platform" || pathname.startsWith("/admin/platform/")
    || pathname === "/admin/credits" || pathname.startsWith("/admin/credits/");
  const monitorArea = pathname === "/admin/system-monitor";
  const clientArea = /^\/(library|gallery|public-galleries)(\/|$)/.test(pathname);
  const integrated = usesPhotographerShell(pathname) || ownerArea || monitorArea || clientArea;
  const photographerAdmin = (pathname === "/admin" || pathname.startsWith("/admin/")) && !ownerArea && !monitorArea;
  useEffect(() => {
    const controller = new AbortController();
    const previousPath = previousPathname.current;
    previousPathname.current = pathname;

    if (document.documentElement.dataset.appearancePaletteBootstrap === "server") {
      delete document.documentElement.dataset.appearancePaletteBootstrap;
      return () => controller.abort();
    }

    const sameAdminSession = previousPath !== null
      && previousPath.startsWith("/admin") && pathname.startsWith("/admin");
    const sameLibrarySession = previousPath !== null
      && (previousPath === "/library" || previousPath.startsWith("/library/"))
      && (pathname === "/library" || pathname.startsWith("/library/"));
    if (!sameAdminSession && !sameLibrarySession) applyAppearancePalette("neutral");
    const accessToken = new URLSearchParams(window.location.search).get("access_token");
    const endpoint = accessToken
      ? `/api/branding?access_token=${encodeURIComponent(accessToken)}`
      : "/api/branding";
    void fetch(endpoint, {
      credentials: "same-origin",
      cache: "no-store",
      signal: controller.signal,
    })
      .then((response) => response.ok ? response.json() : null)
      .then((branding) => {
        if (controller.signal.aborted) return;
        applyAppearancePalette(isAppearancePalette(branding?.appearance_palette) ? branding.appearance_palette : "neutral");
        window.dispatchEvent(new Event(THEME_EVENT));
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        applyAppearancePalette("neutral");
        window.dispatchEvent(new Event(THEME_EVENT));
      });
    return () => controller.abort();
  }, [pathname]);
  return (
    <div className={`appearance-toolbar${clientArea ? " appearance-toolbar--client" : integrated ? " appearance-toolbar--integrated" : ""}`}>
      {!integrated && <><ThemeControl allowPalette={photographerAdmin} /><AdminSessionToolbar /></>}
      {children}
    </div>
  );
}
