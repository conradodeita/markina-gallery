import { render, screen, cleanup } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const route = vi.hoisted(() => ({ pathname: "/admin/platform" }));

vi.mock("next/navigation", () => ({ usePathname: () => route.pathname }));
vi.mock("./overview-shell", () => ({
  OverviewShell: ({ context = "photographer", children }: { context?: string; children: React.ReactNode }) =>
    <div data-testid="stitch-shell" data-context={context}>{children}</div>,
}));
vi.mock("./admin-navigation", () => ({ AdminNavigation: () => null }));
vi.mock("./onboarding-gate-notice", () => ({ OnboardingGateNotice: () => null }));
vi.mock("./tenant-address-notice", () => ({ TenantAddressNotice: () => null }));
vi.mock("../brand-logo", () => ({ BrandLogo: () => null }));

import AdminLayout from "./layout";

afterEach(cleanup);

describe("shell administrativo Stitch", () => {
  it.each([
    ["/admin/platform", "owner"],
    ["/admin/credits", "credits"],
    ["/admin/galleries", "photographer"],
  ])("usa o contexto %s sem alterar o conteúdo", (pathname, context) => {
    route.pathname = pathname;
    render(<AdminLayout><p>Área protegida</p></AdminLayout>);
    expect(screen.getByTestId("stitch-shell").getAttribute("data-context")).toBe(context);
    expect(screen.getByText("Área protegida")).toBeTruthy();
  });

  it("integra o monitor ao shell Stitch preservando contexto técnico", () => {
    route.pathname = "/admin/system-monitor";
    render(<AdminLayout><p>Monitor</p></AdminLayout>);
    expect(screen.getByTestId("stitch-shell").getAttribute("data-context")).toBe("monitor");
    expect(screen.getByText("Monitor")).toBeTruthy();
  });
});
