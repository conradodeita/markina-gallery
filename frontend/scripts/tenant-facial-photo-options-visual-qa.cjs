// Ensaio local com APIs sintéticas; nenhum acesso a conta, mídia ou serviço real.
/* eslint-disable @typescript-eslint/no-require-imports */
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const origin = process.env.FACIAL_OPTIONS_QA_ORIGIN || 'http://127.0.0.1:3049';
assert.equal(new URL(origin).hostname, '127.0.0.1');
const output = path.resolve(process.env.FACIAL_OPTIONS_QA_OUTPUT || path.join(os.tmpdir(), 'pyp-tenant-facial-photo-options-qa'));
fs.mkdirSync(output, { recursive: true });
const guidance = 'Encontre a primeira foto, em seguida clique no rosto para encontrar as demais fotos';
const branding = { login_title: 'Galeria sintética', login_intro: 'Ensaio local', login_helper: 'Ensaio',
  logo_url: null, login_photo_url: null, app_icon_url: null, favicon_url: null,
  watermark_text: 'PRÉVIA', watermark_font: 'sans-serif', watermark_color: '#FFFFFF', watermark_size: 24,
  watermark_direction: 'diagonal', watermark_opacity: 42, watermark_position: 'middle-center',
  watermark_shadow: true, watermark_security_lines: false };

(async () => {
  const browser = await chromium.launch({ headless: true, channel: 'msedge' });
  const results = [];
  try {
    for (const width of [390, 1280]) {
      const context = await browser.newContext({ viewport: { width, height: 900 } });
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', (error) => errors.push(error.message));
      let options = { facial_library_enabled: true, facial_camera_enabled: true };
      await page.route('**/api/**', (route) => {
        const endpoint = new URL(route.request().url()).pathname;
        let status = 200, json = {};
        if (endpoint === '/api/admin/branding' || endpoint === '/api/branding') json = branding;
        else if (endpoint.endsWith('/facial-photo-options')) {
          if (route.request().method() === 'PUT') options = route.request().postDataJSON();
          json = options;
        } else if (endpoint === '/api/auth/destination') json = { destination: page.url().includes('/admin/') ? '/admin' : '/public-galleries/synthetic' };
        else if (endpoint === '/api/auth/identity') json = { role: 'admin', identity: 'Conta sintética' };
        else if (endpoint.endsWith('/onboarding')) json = { profile_complete: true, terms_accepted: true,
          terms_available: false, pix_configured: true, whatsapp_configured: true, credits_available: true, steps: [] };
        else if (endpoint.endsWith('/terms/acceptances')) json = { acceptances: [] };
        else if (endpoint.endsWith('/facial-search')) json = { state: 'consent_required', storage_context: 'd'.repeat(64),
          manual_selection_available: true, minor_search_available: true, consent_version: 'synthetic-v1', ...options };
        else if (endpoint.endsWith('/latest')) { status = 404; json = { detail: 'Sem consulta sintética' }; }
        else if (endpoint.endsWith('/photos')) json = { photos: [], cart: { quantity: 0, items: [] } };
        else if (endpoint.endsWith('/comments')) json = { comments: [] };
        else if (endpoint.endsWith('/reopening-requests')) json = { request: null };
        else if (endpoint === '/api/public-galleries/synthetic') json = { id: 'synthetic', name: 'Galeria sintética',
          favorites_enabled: false, comments_enabled: false, folder_display_mode: 'individual', payment_required: false };
        else { status = 403; json = { detail: 'Fora do ensaio sintético' }; }
        return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(json) });
      });
      await page.goto(`${origin}/admin/settings#settings-features`);
      const library = page.getByRole('switch', { name: 'Escolher foto do dispositivo' });
      try { await library.waitFor(); } catch (error) {
        await page.screenshot({ path: path.join(output, `failure-${width}.png`), fullPage: true });
        console.error(JSON.stringify({ url: page.url(), errors, text: (await page.locator('body').innerText()).slice(0, 3500) }));
        throw error;
      }
      assert.equal(await library.isChecked(), true);
      await library.focus();
      await page.keyboard.press('Space');
      assert.equal(await library.isChecked(), false);
      await page.getByRole('switch', { name: 'Tirar foto com a câmera' }).uncheck();
      await page.getByRole('button', { name: 'Salvar funcionalidades' }).click();
      await page.getByText('Funcionalidades salvas.', { exact: true }).waitFor();
      assert.deepEqual(options, { facial_library_enabled: false, facial_camera_enabled: false });
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      await page.locator('#settings-features').screenshot({ path: path.join(output, `settings-${width}.png`) });
      await page.reload();
      assert.equal(await page.getByRole('switch', { name: 'Escolher foto do dispositivo' }).isChecked(), false);
      await page.goto(`${origin}/public-galleries/synthetic`);
      await page.getByText(guidance, { exact: true }).waitFor();
      assert.equal(await page.getByRole('button', { name: 'Enviar foto para procurar' }).count(), 0);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      await page.screenshot({ path: path.join(output, `gallery-face-only-${width}.png`), fullPage: true });
      for (const [libraryEnabled, cameraEnabled] of [[true, true], [true, false], [false, true]]) {
        options = { facial_library_enabled: libraryEnabled, facial_camera_enabled: cameraEnabled };
        await page.reload();
        await page.getByRole('button', { name: 'Enviar foto para procurar' }).click();
        assert.equal(await page.getByRole('button', { name: 'Escolher foto do celular' }).count(), Number(libraryEnabled));
        assert.equal(await page.getByRole('button', { name: 'Usar câmera', exact: true }).count(), Number(cameraEnabled));
        assert.equal(await page.locator('input[type=file]').count(), Number(libraryEnabled));
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        await page.getByRole('dialog').screenshot({ path: path.join(output, `dialog-${width}-${Number(libraryEnabled)}${Number(cameraEnabled)}.png`) });
      }
      assert.deepEqual(errors, []);
      results.push({ width, settings: 'passed', keyboard: 'passed', persistence: 'passed', combinations: 4, overflow: false, pageErrors: errors });
      await context.close();
    }
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify(results, null, 2));
    console.log(JSON.stringify(results));
  } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exitCode = 1; });
