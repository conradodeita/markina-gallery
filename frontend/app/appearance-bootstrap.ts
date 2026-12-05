import { isAppearancePalette, type AppearancePalette } from "./theme";

const DEFAULT_API_ORIGIN = "http://127.0.0.1:8000";
const PALETTE_BOOTSTRAP_TIMEOUT_MS = 800;

export async function loadAppearancePaletteForServer(
  cookieHeader: string | null,
  fetcher: typeof fetch = fetch,
  apiOrigin = process.env.API_ORIGIN ?? DEFAULT_API_ORIGIN,
): Promise<AppearancePalette | null> {
  if (!cookieHeader) return null;

  try {
    const base = apiOrigin.endsWith("/") ? apiOrigin : `${apiOrigin}/`;
    const response = await fetcher(new URL("branding", base), {
      headers: { cookie: cookieHeader },
      cache: "no-store",
      signal: AbortSignal.timeout(PALETTE_BOOTSTRAP_TIMEOUT_MS),
    });
    if (!response.ok) return null;
    const payload: unknown = await response.json();
    if (!payload || typeof payload !== "object" || !("appearance_palette" in payload)) return null;
    const palette = payload.appearance_palette;
    return isAppearancePalette(palette) ? palette : null;
  } catch {
    return null;
  }
}

export function appearancePaletteBootstrapScript(palette: AppearancePalette) {
  return `(function(){var root=document.documentElement;root.dataset.appearancePalette=${JSON.stringify(palette)};root.dataset.appearancePaletteBootstrap="server"})()`;
}
