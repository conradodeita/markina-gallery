import { expect, it, vi } from "vitest";
import { appearancePaletteBootstrapScript, loadAppearancePaletteForServer } from "./appearance-bootstrap";

it("encaminha somente a sessão de entrada à API confiável e retorna uma paleta allowlisted", async () => {
  const fetcher = vi.fn(async (input: RequestInfo | URL, options?: RequestInit) => {
    void input;
    void options;
    return new Response(JSON.stringify({ appearance_palette: "green", private_setting: "omit" }), { status: 200 });
  });
  const palette = await loadAppearancePaletteForServer("markina_session=synthetic", fetcher, "https://api.example.test/");

  expect(palette).toBe("green");
  expect(fetcher).toHaveBeenCalledOnce();
  const [url, options] = fetcher.mock.calls[0];
  expect(String(url)).toBe("https://api.example.test/branding");
  expect(options?.headers).toEqual({ cookie: "markina_session=synthetic" });
  expect(options?.cache).toBe("no-store");
  expect(options?.signal).toBeInstanceOf(AbortSignal);
});

it("não chama a API sem cookie nem aceita paleta livre ou resposta indisponível", async () => {
  const fetcher = vi.fn(async (input: RequestInfo | URL, options?: RequestInit) => {
    void input;
    void options;
    return new Response(JSON.stringify({ appearance_palette: "url(javascript:alert(1))" }), { status: 200 });
  });
  expect(await loadAppearancePaletteForServer(null, fetcher, "https://api.example.test")).toBeNull();
  expect(fetcher).not.toHaveBeenCalled();
  expect(await loadAppearancePaletteForServer("session=synthetic", fetcher, "https://api.example.test")).toBeNull();

  fetcher.mockResolvedValueOnce(new Response(null, { status: 503 }));
  expect(await loadAppearancePaletteForServer("session=synthetic", fetcher, "https://api.example.test")).toBeNull();
});

it("gera bootstrap apenas com o identificador enum da paleta", () => {
  expect(appearancePaletteBootstrapScript("ruby")).toContain('root.dataset.appearancePalette="ruby"');
  expect(appearancePaletteBootstrapScript("ruby")).toContain('root.dataset.appearancePaletteBootstrap="server"');
});
