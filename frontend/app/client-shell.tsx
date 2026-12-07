import { ClientHeader } from "./client-header";
import { ClientNavigation } from "./client-navigation";

export function ClientShell({ children }: Readonly<{ children: React.ReactNode }>) {
  return <div className="client-frame"><ClientHeader /><ClientNavigation /><main className="client-content">{children}</main></div>;
}
