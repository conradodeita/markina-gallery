import { get as getHttp, type IncomingMessage } from "node:http";
import { get as getHttps } from "node:https";

export const runtime = "nodejs";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const escapeHtml = (value: string) => value.replace(/[&<>"']/g, (character) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[character] ?? character);

function htmlResponse(body: string, origin: string | null, status = 200): Response {
  return new Response(`<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Acesse suas fotos · Pick-your-Pic</title>
  <link rel="stylesheet" href="/embedded-gallery-auth.css">
</head>
<body>${body}</body>
</html>`, {
    status,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Security-Policy": [
        "default-src 'none'", "script-src 'self'", "style-src 'self'",
        "connect-src 'self'", "form-action 'self'", "base-uri 'none'",
        `frame-ancestors ${origin ?? "'none'"}`,
      ].join("; "),
      "Referrer-Policy": "strict-origin",
      "X-Content-Type-Options": "nosniff",
      "X-Robots-Tag": "noindex, nofollow",
    },
  });
}

function unavailable(): Response {
  return htmlResponse("<main><h1>Login indisponível</h1><p>Use o link da galeria publicado na página do evento.</p></main>", null, 404);
}

async function loadMetadata(url: URL, host: string): Promise<{ origin: string; direct_url: string }> {
  const get = url.protocol === "https:" ? getHttps : getHttp;
  // A API resolve o tenant pelo Host público, que o fetch reescreve no encaminhamento interno.
  const response = await new Promise<IncomingMessage>((resolve, reject) => {
    get(url, {
      headers: { Host: host },
      signal: AbortSignal.timeout(3000),
    }, resolve).on("error", reject);
  });
  if (response.statusCode !== 200) {
    response.destroy();
    throw new Error("Configuração de incorporação indisponível");
  }

  let body = "";
  response.setEncoding("utf8");
  for await (const chunk of response) {
    body += chunk;
    if (body.length > 8192) throw new Error("Configuração de incorporação inválida");
  }
  const metadata = JSON.parse(body);
  if (typeof metadata?.origin !== "string" || typeof metadata.direct_url !== "string") {
    throw new Error("Configuração de incorporação inválida");
  }
  return metadata;
}

export async function GET(request: Request, { params }: { params: Promise<{ embedId: string }> }): Promise<Response> {
  const { embedId } = await params;
  const identifiers = embedId.split(".");
  if (identifiers.length !== 2 || !identifiers.every((identifier) => uuid.test(identifier))) {
    return unavailable();
  }
  const host = request.headers.get("host");
  if (!host) return unavailable();
  const apiOrigin = process.env.API_ORIGIN
    ?? (process.env.NODE_ENV === "production" ? "http://api:8000" : "http://127.0.0.1:8000");
  const apiPath = `/embed/gallery/${embedId}`;

  let origin: URL;
  let directUrl: URL;
  try {
    const metadata = await loadMetadata(new URL(`${apiPath}/metadata`, apiOrigin), host);
    origin = new URL(metadata.origin);
    directUrl = new URL(metadata.direct_url);
    if (origin.protocol !== "https:" || metadata.origin !== origin.origin
      || !["https:", "http:"].includes(directUrl.protocol)
      || directUrl.username || directUrl.password) return unavailable();
  } catch {
    return unavailable();
  }

  return htmlResponse(`
<main data-embed-auth data-api="/api${apiPath}">
  <header><p>Pick-your-Pic</p><h1>Acesse suas fotos</h1></header>
  <p id="embed-status" role="status" aria-live="polite"></p>
  <form id="embed-details" hidden>
    <label for="embed-name">Nome completo</label>
    <input id="embed-name" name="full_name" autocomplete="name" minlength="3" maxlength="200" required>
    <label for="embed-phone">Celular com DDD</label>
    <input id="embed-phone" name="phone" type="tel" autocomplete="tel" maxlength="24" placeholder="(11) 99999-9999" required>
    <button type="submit">Receber código no WhatsApp</button>
  </form>
  <form id="embed-code" hidden>
    <label for="embed-otp">Código do WhatsApp</label>
    <input id="embed-otp" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" aria-describedby="embed-otp-hint" required>
    <p id="embed-otp-hint">Após validar o código, você irá para a galeria no Pick-your-Pic.</p>
    <button id="embed-resend" type="button" class="secondary">Solicitar novo código</button>
  </form>
  <form id="embed-enter" action="/api${apiPath}/enter" method="post" target="_top" hidden>
    <input name="handoff" type="hidden" disabled>
    <button type="submit">Continuar para a galeria</button>
  </form>
  <button id="embed-restart" type="button" hidden>Solicitar novo código</button>
  <a href="${escapeHtml(directUrl.href)}" target="_top">Abrir galeria</a>
</main>
<script type="module" src="/embedded-gallery-auth.mjs"></script>`, origin.origin);
}
